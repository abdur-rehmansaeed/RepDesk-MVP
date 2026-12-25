-- Task 06: in gyms with a separate training fee, a member asks for a coach, pays, and the owner approves one
-- month with that coach. Only then can sessions be booked. Existing bookings and sessions are not changed.

create table public.training_requests (
  id uuid primary key default gen_random_uuid(),
  gym_id uuid not null references public.gyms (id),
  member_id uuid not null,
  coach_id uuid not null,
  status text not null default 'requested' check (status in ('requested', 'approved', 'rejected')),
  starts_on date, -- the approved month
  ends_on date,
  requested_by uuid references public.users (id),
  decided_by uuid references public.users (id),
  decided_at timestamptz,
  reject_reason text check (btrim(reject_reason) <> ''),
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now(),
  unique (gym_id, id),
  foreign key (gym_id, member_id) references public.members (gym_id, id),
  foreign key (gym_id, coach_id) references public.coaches (gym_id, id),
  check ((status = 'approved') = (starts_on is not null)),
  check ((starts_on is null) = (ends_on is null) and ends_on >= starts_on),
  check (status <> 'rejected' or reject_reason is not null),
  check ((status = 'requested') = (decided_at is null))
);
create unique index training_requests_one_open on public.training_requests (gym_id, member_id, coach_id)
  where status = 'requested';
create index on public.training_requests (gym_id, member_id);
create index on public.training_requests (gym_id, coach_id);
create index on public.training_requests (requested_by);
create index on public.training_requests (decided_by);
create trigger touch before update on public.training_requests for each row execute function app.touch_updated_at();
-- No policies and no rights on the table: the API reads and changes it only through the functions below.
alter table public.training_requests enable row level security;

alter table public.charges add column training_request_id uuid,
  add foreign key (gym_id, training_request_id) references public.training_requests (gym_id, id);
create unique index charges_one_per_training_request on public.charges (gym_id, training_request_id)
  where training_request_id is not null;

-- The approval a booking uses. Empty for bookings made before this change, and where training is included.
alter table public.booking_series add column training_request_id uuid,
  add foreign key (gym_id, training_request_id) references public.training_requests (gym_id, id);
create index on public.booking_series (gym_id, training_request_id);
alter table public.sessions add column training_request_id uuid,
  add foreign key (gym_id, training_request_id) references public.training_requests (gym_id, id);
create index on public.sessions (gym_id, training_request_id);

-- Fully paid after any discount. A coach without a fee has no charge, so there is nothing to pay.
-- For our own functions only.
create function app.training_paid(p_gym uuid, p_request uuid) returns boolean
language sql stable security definer set search_path = '' as $$
  select coalesce((
    select c.voided_at is null and app.charge_paid(c.gym_id, c.id) >= c.amount - c.discount_amount
    from public.charges c where c.gym_id = p_gym and c.training_request_id = p_request), true)
$$;

-- The paid approval that covers all these days with this coach, or nothing.
create function app.training_approval(p_member uuid, p_coach uuid, p_from date, p_to date) returns uuid
language sql stable security definer set search_path = '' as $$
  select r.id from public.training_requests r
  where r.gym_id = app.gym_for('owner', 'staff', 'coach', 'member') and r.member_id = p_member and r.coach_id = p_coach
    and r.status = 'approved' and r.starts_on <= p_from and r.ends_on >= p_to and app.training_paid(r.gym_id, r.id)
  order by r.starts_on limit 1
$$;

-- What each person may see: the desk all, a coach and a member their own. Coaches do not see amounts.
create function app.training_list() returns table (id uuid, member_id uuid, member_name text, coach_id uuid,
  coach_name text, status text, fee_paid boolean, fee integer, paid integer, starts_on date, ends_on date,
  reject_reason text, requested_at timestamptz)
language sql stable security definer set search_path = '' as $$
  select r.id, r.member_id, m.full_name, r.coach_id, co.display_name,
    case when r.status = 'rejected' then 'rejected'
      when not p.fee_paid then 'waiting_payment'
      when r.status = 'requested' then 'waiting_approval'
      else 'approved' end,
    p.fee_paid,
    case when app.gym_role() <> 'coach' then coalesce(c.amount - c.discount_amount, 0) end,
    case when app.gym_role() <> 'coach' then coalesce(app.charge_paid(c.gym_id, c.id), 0)::integer end,
    r.starts_on, r.ends_on, r.reject_reason, r.created_at
  from public.training_requests r
  join public.members m on m.gym_id = r.gym_id and m.id = r.member_id
  join public.coaches co on co.gym_id = r.gym_id and co.id = r.coach_id
  left join public.charges c on c.gym_id = r.gym_id and c.training_request_id = r.id
  cross join lateral (select app.training_paid(r.gym_id, r.id) as fee_paid) p
  where r.gym_id = app.gym_for('owner', 'staff', 'coach', 'member')
    and (app.gym_role() in ('owner', 'staff') or r.coach_id = app.coach_id() or r.member_id = app.member_id())
$$;

-- A member asks for themselves, or the desk for a member. The coach's fee is added to the dues at today's price.
create function app.request_training(p_member uuid, p_coach uuid) returns uuid
language plpgsql volatile security definer set search_path = '' as $$
declare
  gym uuid := app.gym_for('owner', 'staff', 'member');
  coach public.coaches;
  made uuid;
begin
  if gym is null or (app.gym_role() = 'member' and p_member is distinct from app.member_id()) then
    raise exception 'you cannot request training for this member' using errcode = 'insufficient_privilege';
  end if;
  perform 1 from public.members where gym_id = gym and id = p_member and archived_at is null for no key update;
  if not found then
    raise exception 'this member was not found' using errcode = 'restrict_violation';
  end if;
  if (select pt_fee_mode from public.gym_settings where gym_id = gym) <> 'separate' then
    raise exception 'training is part of the plan in this gym, so there is nothing to request' using errcode = 'restrict_violation';
  end if;
  select * into coach from public.coaches
    where gym_id = gym and id = p_coach and is_active and coach_type <> 'general';
  if not found then
    raise exception 'this coach does not take personal training bookings' using errcode = 'restrict_violation';
  end if;
  if exists (select 1 from public.training_requests
      where gym_id = gym and member_id = p_member and coach_id = p_coach and status = 'requested') then
    raise exception 'there is already an open request for this coach' using errcode = 'restrict_violation';
  end if;
  -- Otherwise the member would be charged twice while the owner still holds the first payment.
  if exists (select 1 from public.training_requests r
      join public.charges c on c.gym_id = r.gym_id and c.training_request_id = r.id
      where r.gym_id = gym and r.member_id = p_member and r.coach_id = p_coach and r.status = 'rejected'
        and app.charge_paid(c.gym_id, c.id) > 0) then
    raise exception 'an earlier request for this coach was rejected after a payment. The owner can still approve it'
      using errcode = 'restrict_violation';
  end if;
  insert into public.training_requests (gym_id, member_id, coach_id, requested_by)
    values (gym, p_member, p_coach, app.user_id()) returning id into made;
  if coach.monthly_pt_fee > 0 then
    insert into public.charges (gym_id, member_id, training_request_id, kind, description, amount, due_on)
      values (gym, p_member, made, 'personal_training', coach.display_name, coach.monthly_pt_fee, app.today());
  end if;
  return made;
end $$;

-- Only the owner, and only once the fee is fully paid. The month starts today, or the day after the month
-- already approved with this coach. As with plans, one month from 10 January ends on 9 February.
create function app.approve_training(p_request uuid) returns void
language plpgsql volatile security definer set search_path = '' as $$
declare
  gym uuid := app.gym_for('owner');
  request public.training_requests;
  first_day date;
  next_month date;
begin
  if gym is null then
    raise exception 'only the owner can approve training' using errcode = 'insufficient_privilege';
  end if;
  select * into request from public.training_requests where gym_id = gym and id = p_request for update;
  if not found then
    raise exception 'this request was not found' using errcode = 'restrict_violation';
  end if;
  if request.status = 'approved' then
    raise exception 'this request is already approved' using errcode = 'restrict_violation';
  end if;
  if not app.training_paid(gym, p_request) then
    raise exception 'the training fee is not fully paid yet' using errcode = 'restrict_violation';
  end if;
  select greatest(app.today(), max(ends_on) + 1) into first_day from public.training_requests
    where gym_id = gym and member_id = request.member_id and coach_id = request.coach_id and status = 'approved';
  next_month := (first_day + interval '1 month')::date;
  update public.training_requests set status = 'approved', starts_on = first_day,
    ends_on = case when extract(day from next_month) < extract(day from first_day) then next_month else next_month - 1 end,
    decided_by = app.user_id(), decided_at = now(), reject_reason = null
    where id = p_request;
end $$;

-- Money already received stays recorded against the fee. If nothing was paid, the fee is removed.
create function app.reject_training(p_request uuid, p_reason text) returns void
language plpgsql volatile security definer set search_path = '' as $$
declare
  gym uuid := app.gym_for('owner');
begin
  if gym is null then
    raise exception 'only the owner can reject training' using errcode = 'insufficient_privilege';
  end if;
  update public.training_requests set status = 'rejected', decided_by = app.user_id(), decided_at = now(),
    reject_reason = p_reason
    where gym_id = gym and id = p_request and status = 'requested';
  if not found then
    raise exception 'only an open request can be rejected' using errcode = 'restrict_violation';
  end if;
  update public.charges c set voided_at = now(), voided_by = app.user_id(), void_reason = 'Training request rejected'
    where c.gym_id = gym and c.training_request_id = p_request and c.voided_at is null
      and app.charge_paid(c.gym_id, c.id) = 0;
end $$;

-- New bookings need a paid approval for every day. The fee mode and approval always come from the database,
-- never from the request. Seeds, migrations and the worker are not the API and are left alone.
create function app.guard_booking() returns trigger
language plpgsql set search_path = '' as $$
begin
  if not app.is_api() then
    return new;
  end if;
  if new.gym_id is distinct from app.gym_id() then
    raise exception 'wrong gym' using errcode = 'insufficient_privilege';
  end if;
  new.training_request_id := null;
  select pt_fee_mode into new.fee_mode from public.gym_settings where gym_id = new.gym_id;
  if new.fee_mode = 'separate' then
    new.training_request_id := app.training_approval(new.member_id, new.coach_id, new.starts_on, new.ends_on);
    if new.training_request_id is null then
      raise exception 'the owner has not approved training with this coach for these days' using errcode = 'restrict_violation';
    end if;
  end if;
  return new;
end $$;
create trigger guard before insert on public.booking_series for each row execute function app.guard_booking();

create function app.guard_session() returns trigger
language plpgsql set search_path = '' as $$
declare
  day date := app.local_day(new.starts_at);
  separate boolean;
begin
  if not app.is_api() then
    return new;
  end if;
  if new.gym_id is distinct from app.gym_id() then
    raise exception 'wrong gym' using errcode = 'insufficient_privilege';
  end if;

  if tg_op = 'UPDATE' then
    if old.status = 'cancelled' and new.status <> 'cancelled' then
      raise exception 'a cancelled session cannot be booked again' using errcode = 'restrict_violation';
    end if;
    -- Moving: only within the approved month and with the same coach. Older sessions move as before.
    if old.training_request_id is not null and new.status <> 'cancelled'
      and (new.coach_id, new.starts_at) is distinct from (old.coach_id, old.starts_at)
      and not app.training_covers(old.training_request_id, new.coach_id, day) then
      raise exception 'this session can only move within the approved month, with the same coach' using errcode = 'restrict_violation';
    end if;
    return new;
  end if;

  if new.assignment_id is not null then
    -- Only app.fill_assignments adds these, and it runs as another role.
    if current_user = 'repdesk_api' then
      raise exception 'daily slots are added by the system' using errcode = 'insufficient_privilege';
    end if;
    return new;
  end if;
  new.training_request_id := null;
  select pt_fee_mode = 'separate' into separate from public.gym_settings where gym_id = new.gym_id;
  if separate then
    new.training_request_id := app.training_approval(new.member_id, new.coach_id, day, day);
    if new.training_request_id is null then
      raise exception 'the owner has not approved training with this coach for these days' using errcode = 'restrict_violation';
    end if;
  end if;
  return new;
end $$;
create trigger guard before insert or update on public.sessions for each row execute function app.guard_session();

create function app.training_covers(p_request uuid, p_coach uuid, p_day date) returns boolean
language sql stable security definer set search_path = '' as $$
  select exists (select 1 from public.training_requests
    where gym_id = app.gym_id() and id = p_request and coach_id = p_coach and p_day between starts_on and ends_on)
$$;

-- An approved member is a client, so the coach can make the first booking.
create or replace function app.client_ids() returns setof uuid
language sql stable security definer set search_path = '' as $$
  select member_id from public.sessions where gym_id = app.gym_id() and coach_id = app.coach_id()
  union
  select member_id from public.trainer_assignments where gym_id = app.gym_id() and coach_id = app.coach_id()
  union
  select member_id from public.booking_series where gym_id = app.gym_id() and coach_id = app.coach_id()
  union
  select member_id from public.training_requests
    where gym_id = app.gym_id() and coach_id = app.coach_id() and status = 'approved'
$$;

-- As before, but the fee of a request that is not approved does not count as overdue here.
create or replace function app.booking_state(p_member uuid) returns jsonb
language sql stable security definer set search_path = '' as $$
  select jsonb_build_object('id', m.id, 'full_name', m.full_name, 'status', m.status,
    'starts_on', coalesce(running.starts_on, m.starts_on),
    'expires_on', m.expires_on, 'last_day', m.expires_on + s.grace_days,
    'includes_pt', coalesce(running.includes_pt, m.includes_pt, false),
    'overdue', s.block_booking_when_overdue and m.overdue > coalesce((
      select sum(o.owed) from public.training_requests r
      join public.charges c on c.gym_id = r.gym_id and c.training_request_id = r.id
      join public.open_charges o on o.gym_id = c.gym_id and o.id = c.id
      where r.gym_id = m.gym_id and r.member_id = m.id and r.status <> 'approved' and o.due_on < app.today()), 0))
  from public.member_overview m join public.gym_settings s on s.gym_id = m.gym_id
  left join lateral (
    select ms.starts_on, p.includes_pt from public.memberships ms
    join public.plans p on p.gym_id = ms.gym_id and p.id = ms.plan_id
    where ms.gym_id = m.gym_id and ms.id = m.current_membership_id
  ) running on true
  where m.gym_id = app.gym_id() and m.id = p_member
    and (app.gym_role() in ('owner', 'staff') or m.id = app.member_id()
      or (app.gym_role() = 'coach' and m.id in (select app.client_ids())))
$$;

revoke execute on function app.training_paid(uuid, uuid), app.training_approval(uuid, uuid, date, date),
  app.training_list(), app.request_training(uuid, uuid), app.approve_training(uuid),
  app.reject_training(uuid, text), app.training_covers(uuid, uuid, date), app.guard_booking(), app.guard_session()
  from public;
grant execute on function app.training_approval(uuid, uuid, date, date), app.training_list(),
  app.request_training(uuid, uuid), app.approve_training(uuid), app.reject_training(uuid, text),
  app.training_covers(uuid, uuid, date) to repdesk_api;
