-- Stages 5 and 6: member status and dues in one place, freezes that can be ended, and privacy requests.

-- A freeze can be cancelled before it starts.
alter table public.freezes add column cancelled_at timestamptz;
alter table public.freezes drop constraint freezes_no_overlap;
alter table public.freezes add constraint freezes_no_overlap exclude using gist (
  gym_id with =, membership_id with =, daterange(starts_on, ends_on, '[]') with &&
) where (cancelled_at is null);
grant update (cancelled_at) on public.freezes to repdesk_api;

-- What is still owed on each charge that counts.
create view public.open_charges with (security_invoker = on) as
select c.gym_id, c.id, c.member_id, c.membership_id, c.booking_series_id, c.kind, c.description, c.due_on,
  c.created_at, c.amount - c.discount_amount as net, coalesce(p.paid, 0)::integer as paid,
  (c.amount - c.discount_amount - coalesce(p.paid, 0))::integer as owed
from public.charges c
left join lateral (
  select sum(a.amount) as paid
  from public.payment_allocations a
  join public.payments pay on pay.gym_id = a.gym_id and pay.id = a.payment_id
  where a.gym_id = c.gym_id and a.charge_id = c.id and pay.voided_at is null
) p on true
where c.voided_at is null;

-- One row per member with their status and dues today. Every list and number uses this view, so they
-- always agree. Access follows the rules of the tables below it.
create view public.member_overview with (security_invoker = on) as
select m.gym_id, m.id, m.user_id, m.full_name, m.phone, m.joined_on, m.archived_at, m.import_batch_id,
  m.whatsapp_consent_at, m.whatsapp_opted_out_at,
  latest.id as membership_id, latest.plan_id, plan.name as plan_name, plan.includes_pt,
  running.id as current_membership_id, latest.starts_on, latest.expires_on,
  frozen.ends_on as frozen_until,
  coalesce(dues.balance, 0)::integer as balance,
  coalesce(dues.overdue, 0)::integer as overdue,
  case
    when m.archived_at is not null then 'archived'
    when latest.id is null then 'none'
    when frozen.id is not null then 'frozen'
    when running.id is not null and latest.id <> running.id then 'active' -- already renewed
    when running.id is not null and latest.expires_on - app.today() <= 7 then 'expiring'
    when running.id is not null then 'active'
    when latest.starts_on > app.today() then 'upcoming'
    when latest.expires_on + s.grace_days >= app.today() then 'grace'
    else 'expired'
  end as status
from public.members m
join public.gym_settings s on s.gym_id = m.gym_id
left join lateral (
  select ms.id, ms.plan_id, ms.starts_on, ms.expires_on from public.memberships ms
  where ms.gym_id = m.gym_id and ms.member_id = m.id and ms.cancelled_at is null
  order by ms.expires_on desc limit 1
) latest on true
left join lateral (
  select ms.id from public.memberships ms
  where ms.gym_id = m.gym_id and ms.member_id = m.id and ms.cancelled_at is null
    and app.today() between ms.starts_on and ms.expires_on
) running on true
left join lateral (
  select f.id, f.ends_on from public.freezes f
  where f.gym_id = m.gym_id and f.membership_id = running.id and f.cancelled_at is null
    and app.today() between f.starts_on and f.ends_on
) frozen on true
left join public.plans plan on plan.gym_id = m.gym_id and plan.id = latest.plan_id
left join lateral (
  select sum(o.owed) as balance, sum(o.owed) filter (where o.due_on < app.today()) as overdue
  from public.open_charges o where o.gym_id = m.gym_id and o.member_id = m.id
) dues on true;

grant select on public.open_charges, public.member_overview to repdesk_api;

-- With support access the superadmin sees members and fees, and so also freezes.
create policy support_read on public.freezes for select to repdesk_api
  using (gym_id = (select app.support_gym()));

-- Changes a member's phone. Their sign-in uses the same number, so it changes too.
-- Returns the sign-in id if they have one.
create function app.change_member_phone(p_member uuid, p_phone text) returns uuid
language plpgsql volatile security definer set search_path = '' as $$
declare
  login uuid;
  result uuid;
begin
  update public.members set phone = p_phone
    where id = p_member and gym_id = app.gym_for('owner', 'staff') returning user_id into login;
  if not found then
    raise exception 'you cannot change this member' using errcode = 'insufficient_privilege';
  end if;
  update public.users set phone = p_phone where id = login returning auth_user_id into result;
  return result;
end $$;

-- Privacy request: removes who a member is and keeps the money records.
-- Returns the sign-in id, which the API then deletes.
alter table public.members alter column phone drop not null;
alter table public.signup_requests alter column phone drop not null;
alter table public.outbox alter column to_phone drop not null;

create function app.erase_member(p_member uuid) returns uuid
language plpgsql volatile security definer set search_path = '' as $$
declare
  gym uuid := app.gym_for('owner');
  login uuid;
  result uuid;
  old_phone text;
begin
  select user_id, phone into login, old_phone from public.members
    where id = p_member and gym_id = gym for update;
  if not found then
    raise exception 'you cannot delete this member' using errcode = 'insufficient_privilege';
  end if;
  select auth_user_id into result from public.users where id = login;
  update public.members set full_name = 'Deleted member', phone = null, whatsapp_consent_at = null,
    archived_at = coalesce(archived_at, now()) where id = p_member;
  update public.users set full_name = 'Deleted member', phone = null, auth_user_id = null,
    email = 'deleted-' || id || '@deleted.invalid' where id = login;
  update public.gym_users set is_active = false where gym_id = gym and user_id = login;
  update public.import_rows set raw = '{}', errors = null where gym_id = gym and member_id = p_member;
  update public.signup_requests set full_name = 'Deleted member', phone = null
    where gym_id = gym and (member_id = p_member
      or (phone = old_phone and not exists (
        select 1 from public.members where gym_id = gym and phone = old_phone)));
  update public.outbox set to_phone = null, params = '{}',
    status = case when status in ('queued', 'held') then 'cancelled' else status end
    where gym_id = gym and member_id = p_member;
  update public.inbound_messages set from_phone = '', body = null
    where gym_id = gym and member_id = p_member;
  update public.chat_messages set content = '' where gym_id = gym and thread_id in (
    select id from public.chat_threads where gym_id = gym and user_id = login);
  update public.chat_threads set title = null where gym_id = gym and user_id = login;
  update public.booking_series set status = 'cancelled' where gym_id = gym and member_id = p_member;
  update public.trainer_assignments set ends_on = greatest(starts_on, app.today())
    where gym_id = gym and member_id = p_member and (ends_on is null or ends_on > app.today());
  update public.sessions set status = 'cancelled', cancelled_at = now()
    where gym_id = gym and member_id = p_member and status = 'booked' and starts_at > now();
  return result;
end $$;

revoke execute on function app.change_member_phone(uuid, text), app.erase_member(uuid) from public;
grant execute on function app.change_member_phone(uuid, text), app.erase_member(uuid) to repdesk_api;
