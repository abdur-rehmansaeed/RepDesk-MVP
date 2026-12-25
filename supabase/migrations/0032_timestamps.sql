-- Task 12: times that the app can show. No existing record is changed.

-- When a discount was given or last changed. Discounts from before this migration stay without a time.
alter table public.charges add column discounted_at timestamptz;

-- As in 0019, and it also sets discounted_at.
create or replace function app.guard_charge() returns trigger
language plpgsql set search_path = '' as $$
declare
  paid bigint;
begin
  if tg_op = 'INSERT' then
    if new.voided_at is not null then
      raise exception 'a new charge cannot be voided' using errcode = 'restrict_violation';
    end if;
    if app.is_api() then
      new.discounted_by := null;
      new.discounted_at := null;
      if new.discount_amount > 0 then
        if app.gym_role() is distinct from 'owner' then
          raise exception 'only the owner can give a discount' using errcode = 'insufficient_privilege';
        end if;
        new.discounted_by := app.user_id();
        new.discounted_at := now();
      end if;
    end if;
    return new;
  end if;

  if (new.id, new.gym_id, new.member_id, new.amount)
     is distinct from (old.id, old.gym_id, old.member_id, old.amount) then
    raise exception 'a charge amount and member cannot be changed' using errcode = 'restrict_violation';
  end if;
  if old.voided_at is not null then
    raise exception 'a voided charge cannot be changed' using errcode = 'restrict_violation';
  end if;

  paid := app.charge_paid(old.gym_id, old.id);

  if (new.discount_amount, new.discount_reason) is distinct from (old.discount_amount, old.discount_reason) then
    if app.is_api() then
      if app.gym_role() is distinct from 'owner' then
        raise exception 'only the owner can give a discount' using errcode = 'insufficient_privilege';
      end if;
      new.discounted_by := app.user_id();
      new.discounted_at := case when new.discount_amount > 0 then now() end;
    end if;
    if new.amount - new.discount_amount < paid then
      raise exception 'a discount cannot go below what is already paid' using errcode = 'restrict_violation';
    end if;
  end if;

  if new.voided_at is not null then
    -- Our own functions run as another role: they set these columns after their own checks.
    if app.is_api() and current_user = 'repdesk_api' then
      if app.gym_role() is distinct from 'owner' and app.support_gym() is distinct from new.gym_id then
        raise exception 'only the owner can void a charge' using errcode = 'insufficient_privilege';
      end if;
      new.voided_at := now();
      new.voided_by := app.user_id();
    end if;
    if paid > 0 then
      raise exception 'a charge with a valid payment cannot be voided' using errcode = 'restrict_violation';
    end if;
  end if;
  return new;
end $$;

-- As in 0026, and it also returns when a request was approved or rejected. A request that nobody made (the older booking
-- approved by 0029) has no times, because they would be the time of that migration.
drop function app.training_list();
create function app.training_list() returns table (id uuid, member_id uuid, member_name text, coach_id uuid,
  coach_name text, status text, fee_paid boolean, fee integer, paid integer, starts_on date, ends_on date,
  reject_reason text, requested_at timestamptz, decided_at timestamptz)
language sql stable security definer set search_path = '' as $$
  select r.id, r.member_id, m.full_name, r.coach_id, co.display_name,
    case when r.status = 'rejected' then 'rejected'
      when not p.fee_paid then 'waiting_payment'
      when r.status = 'requested' then 'waiting_approval'
      else 'approved' end,
    p.fee_paid,
    case when app.gym_role() <> 'coach' then coalesce(c.amount - c.discount_amount, 0) end,
    case when app.gym_role() <> 'coach' then coalesce(app.charge_paid(c.gym_id, c.id), 0)::integer end,
    r.starts_on, r.ends_on, r.reject_reason,
    case when r.requested_by is not null then r.created_at end, case when r.requested_by is not null then r.decided_at end
  from public.training_requests r
  join public.members m on m.gym_id = r.gym_id and m.id = r.member_id
  join public.coaches co on co.gym_id = r.gym_id and co.id = r.coach_id
  left join public.charges c on c.gym_id = r.gym_id and c.training_request_id = r.id
  cross join lateral (select app.training_paid(r.gym_id, r.id) as fee_paid) p
  where r.gym_id = app.gym_for('owner', 'staff', 'coach', 'member')
    and (app.gym_role() in ('owner', 'staff') or r.coach_id = app.coach_id() or r.member_id = app.member_id())
$$;
revoke execute on function app.training_list() from public;
grant execute on function app.training_list() to repdesk_api;

-- As in 0028, and it also returns when a request for a new time was answered.
drop function app.session_history(uuid[]);
create function app.session_history(p_sessions uuid[]) returns table (id uuid, session_id uuid, kind text, status text,
  old_starts_at timestamptz, new_starts_at timestamptz, old_coach text, new_coach text, note text, by_name text, by_role text,
  decided_name text, decided_role text, decided_at timestamptz, expires_at timestamptz, created_at timestamptz, can_answer boolean, can_withdraw boolean)
language sql stable security definer set search_path = '' as $$
  select c.id, c.session_id, c.kind, x.status, c.old_starts_at, c.new_starts_at, o.display_name, n.display_name, c.note,
    u.full_name, c.requested_role, d.full_name, c.decided_role, c.decided_at, c.expires_at, c.created_at,
    x.status = 'waiting' and app.can_answer(c, s), x.status = 'waiting' and c.requested_by = app.user_id()
  from public.session_changes c
  join public.sessions s on s.gym_id = c.gym_id and s.id = c.session_id
  join public.users u on u.id = c.requested_by
  join public.coaches o on o.gym_id = c.gym_id and o.id = c.old_coach_id
  left join public.coaches n on n.gym_id = c.gym_id and n.id = c.new_coach_id
  left join public.users d on d.id = c.decided_by
  cross join lateral (select case when c.status = 'waiting' and c.expires_at <= now() then 'expired' else c.status end as status) x
  where c.gym_id = app.gym_id() and c.session_id = any (p_sessions) and app.my_session(s)
  order by c.created_at, c.id
$$;
revoke execute on function app.session_history(uuid[]) from public;
grant execute on function app.session_history(uuid[]) to repdesk_api;
