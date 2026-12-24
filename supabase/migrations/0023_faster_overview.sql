-- With 2,000 members the member list took over a minute: dues and plans were looked up member by member, and
-- the access rules ran again each time. The same columns are now worked out for all members together.

create or replace view public.open_charges with (security_invoker = on) as
select c.gym_id, c.id, c.member_id, c.membership_id, c.booking_series_id, c.kind, c.description, c.due_on,
  c.created_at, c.amount - c.discount_amount as net,
  coalesce(sum(a.amount) filter (where p.voided_at is null and p.id is not null), 0)::integer as paid,
  (c.amount - c.discount_amount
    - coalesce(sum(a.amount) filter (where p.voided_at is null and p.id is not null), 0))::integer as owed
from public.charges c
left join public.payment_allocations a on a.gym_id = c.gym_id and a.charge_id = c.id
left join public.payments p on p.gym_id = a.gym_id and p.id = a.payment_id
where c.voided_at is null
-- The gym and member are listed so that a search for one member only reads that member.
group by c.gym_id, c.member_id, c.id;

create or replace view public.member_overview with (security_invoker = on) as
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
  end as status,
  m.archived_at is null and m.phone is not null and m.whatsapp_opted_out_at is null
    and (m.whatsapp_consent_at is not null or coalesce(batch.members_agreed, false)) as can_message
from public.members m
join public.gym_settings s on s.gym_id = m.gym_id
left join public.import_batches batch on batch.gym_id = m.gym_id and batch.id = m.import_batch_id
  and batch.status = 'confirmed'
left join (
  select distinct on (ms.gym_id, ms.member_id) ms.gym_id, ms.member_id, ms.id, ms.plan_id, ms.starts_on, ms.expires_on
  from public.memberships ms where ms.cancelled_at is null
  order by ms.gym_id, ms.member_id, ms.expires_on desc
) latest on latest.gym_id = m.gym_id and latest.member_id = m.id
-- Memberships of one member never overlap, and neither do freezes, so there is at most one of each.
left join public.memberships running on running.gym_id = m.gym_id and running.member_id = m.id
  and running.cancelled_at is null and app.today() between running.starts_on and running.expires_on
left join public.freezes frozen on frozen.gym_id = m.gym_id and frozen.membership_id = running.id
  and frozen.cancelled_at is null and app.today() between frozen.starts_on and frozen.ends_on
left join public.plans plan on plan.gym_id = m.gym_id and plan.id = latest.plan_id
left join (
  select o.gym_id, o.member_id, sum(o.owed) as balance, sum(o.owed) filter (where o.due_on < app.today()) as overdue
  from public.open_charges o group by o.gym_id, o.member_id
) dues on dues.gym_id = m.gym_id and dues.member_id = m.id;
