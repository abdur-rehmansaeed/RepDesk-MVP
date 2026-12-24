-- Stages 10 and 11: trainer slots, bookings and personal training fees.

-- slot_on is the day an assigned slot stands for, kept when staff move the session.
-- Reason 'released' means the system let the slot go (expired, frozen, archived), so it may be filled again.
alter table public.sessions add column slot_on date, add column cancel_reason text;
grant update (cancel_reason) on public.sessions to repdesk_api;
create index sessions_assignment_day on public.sessions (gym_id, assignment_id, slot_on);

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
      if new.discount_amount > 0 then
        if app.gym_role() is distinct from 'owner' then
          raise exception 'only the owner can give a discount' using errcode = 'insufficient_privilege';
        end if;
        new.discounted_by := app.user_id();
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

-- What decides whether a member may book. Only for the desk, their coach and themselves.
create function app.booking_state(p_member uuid) returns jsonb
language sql stable security definer set search_path = '' as $$
  select jsonb_build_object('id', m.id, 'full_name', m.full_name, 'status', m.status, 'starts_on', m.starts_on,
    'expires_on', m.expires_on, 'last_day', m.expires_on + s.grace_days, 'includes_pt', coalesce(m.includes_pt, false),
    'overdue', m.overdue > 0 and s.block_booking_when_overdue)
  from public.member_overview m join public.gym_settings s on s.gym_id = m.gym_id
  where m.gym_id = app.gym_id() and m.id = p_member
    and (app.gym_role() in ('owner', 'staff') or m.id = app.member_id()
      or (app.gym_role() = 'coach' and m.id in (select app.client_ids())))
$$;

-- Times already taken, without saying by whom. The member's own times only for someone who may book them.
create function app.busy_times(p_coach uuid, p_member uuid, p_from timestamptz, p_to timestamptz, p_except uuid default null)
returns table (who text, starts_at timestamptz, ends_at timestamptz)
language sql stable security definer set search_path = '' as $$
  select case when s.coach_id = p_coach then 'coach' else 'member' end, s.starts_at, s.ends_at
  from public.sessions s
  where s.gym_id = app.gym_for('owner', 'staff', 'coach', 'member') and s.status <> 'cancelled'
    and s.id is distinct from p_except and s.starts_at < p_to and s.ends_at > p_from
    and (s.coach_id = p_coach or (s.member_id = p_member and app.booking_state(p_member) is not null))
$$;

-- Adds the charge for a personal training booking made by this user. Members and coaches cannot add charges
-- themselves. The fee comes from the coach's profile.
create function app.add_pt_charge(p_series uuid) returns void
language sql volatile security definer set search_path = '' as $$
  insert into public.charges (gym_id, member_id, booking_series_id, kind, description, amount, due_on)
  select b.gym_id, b.member_id, b.id, 'personal_training', c.display_name, c.monthly_pt_fee, b.starts_on
  from public.booking_series b
  join public.coaches c on c.gym_id = b.gym_id and c.id = b.coach_id
  where b.id = p_series and b.gym_id = app.gym_for('owner', 'staff', 'coach', 'member')
    and b.booked_by = app.user_id() and b.fee_mode = 'separate' and c.monthly_pt_fee > 0
    and not exists (select 1 from public.charges x where x.gym_id = b.gym_id and x.booking_series_id = b.id)
$$;

-- After a booking is cancelled: its fee goes too, if nothing was paid and no session took place.
create function app.cancel_pt_charge(p_series uuid) returns boolean
language plpgsql volatile security definer set search_path = '' as $$
begin
  update public.charges c set voided_at = now(), voided_by = app.user_id(), void_reason = 'Booking cancelled'
    from public.booking_series b
    where b.id = p_series and b.gym_id = app.gym_for('owner', 'staff', 'coach', 'member') and b.status = 'cancelled'
      and (app.gym_role() in ('owner', 'staff') or b.member_id = app.member_id() or b.coach_id = app.coach_id())
      and c.gym_id = b.gym_id and c.booking_series_id = b.id and c.voided_at is null
      and app.charge_paid(c.gym_id, c.id) = 0
      and not exists (select 1 from public.sessions s where s.gym_id = b.gym_id and s.series_id = b.id
        and s.status <> 'cancelled' and s.starts_at <= now());
  return found;
end $$;

-- Puts assigned trainers' daily slots in the calendar for the next 30 days: only when the coach works, not
-- past the member's expiry plus grace, not while frozen, and never over another session.
create function app.fill_assignments(p_assignment uuid default null) returns integer
language plpgsql volatile security definer set search_path = '' as $$
declare
  gym uuid := app.gym_for('owner', 'staff');
  added integer;
begin
  if app.is_api() and gym is null then
    raise exception 'staff only' using errcode = 'insufficient_privilege';
  end if;
  insert into public.sessions (gym_id, branch_id, coach_id, member_id, assignment_id, slot_on, starts_at, ends_at)
  select a.gym_id, a.branch_id, a.coach_id, a.member_id, a.id, d.day::date, t.starts, t.starts + a.session_minutes * interval '1 minute'
  from public.trainer_assignments a
  join public.gyms g on g.id = a.gym_id and g.status = 'active'
  join public.coaches c on c.gym_id = a.gym_id and c.id = a.coach_id and c.is_active
  join public.gym_settings s on s.gym_id = a.gym_id
  join public.member_overview m on m.gym_id = a.gym_id and m.id = a.member_id and m.archived_at is null
  cross join lateral generate_series(greatest(a.starts_on, app.today()),
    least(app.today() + 30, a.ends_on, m.expires_on + s.grace_days), interval '1 day') as d (day)
  cross join lateral (select (d.day::date + a.start_time) at time zone 'Asia/Karachi' as starts) t
  where (gym is null or a.gym_id = gym) and (p_assignment is null or a.id = p_assignment)
    and (a.ends_on is null or a.ends_on >= app.today()) and m.expires_on is not null
    and t.starts > now()
    and exists (select 1 from public.coach_availability w where w.gym_id = a.gym_id and w.coach_id = a.coach_id
      and w.weekday = extract(isodow from d.day) and w.start_time <= a.start_time
      and extract(epoch from w.end_time - a.start_time) >= a.session_minutes * 60)
    and not exists (select 1 from public.coach_time_off o where o.gym_id = a.gym_id and o.coach_id = a.coach_id
      and o.starts_at < t.starts + a.session_minutes * interval '1 minute' and o.ends_at > t.starts)
    and not exists (select 1 from public.freezes f join public.memberships ms on ms.gym_id = f.gym_id and ms.id = f.membership_id
      where f.gym_id = a.gym_id and ms.member_id = a.member_id and f.cancelled_at is null
        and d.day::date between f.starts_on and f.ends_on)
    and not exists (select 1 from public.sessions x where x.gym_id = a.gym_id and x.assignment_id = a.id
      and coalesce(x.slot_on, app.local_day(x.starts_at)) = d.day::date
      and (x.status <> 'cancelled' or x.cancel_reason is distinct from 'released'))
  on conflict do nothing;
  get diagnostics added = row_count;
  return added;
end $$;

-- The worker's part: finished sessions become completed, and nobody holds a slot they cannot use.
create function app.tidy_sessions() returns integer
language plpgsql volatile security definer set search_path = '' as $$
declare
  finished integer;
  released integer;
begin
  update public.sessions set status = 'completed' where status = 'booked' and ends_at < now();
  get diagnostics finished = row_count;
  update public.sessions s set status = 'cancelled', cancelled_at = now(), cancel_reason = 'released'
    from public.member_overview m join public.gym_settings g on g.gym_id = m.gym_id
    where m.gym_id = s.gym_id and m.id = s.member_id and s.status = 'booked' and s.starts_at > now()
      and (m.archived_at is not null or m.expires_on is null
        or app.local_day(s.starts_at) > m.expires_on + g.grace_days
        or exists (select 1 from public.freezes f join public.memberships ms on ms.gym_id = f.gym_id and ms.id = f.membership_id
          where f.gym_id = s.gym_id and ms.member_id = s.member_id and f.cancelled_at is null
            and app.local_day(s.starts_at) between f.starts_on and f.ends_on));
  get diagnostics released = row_count;
  return finished + released;
end $$;

revoke execute on function app.booking_state(uuid), app.busy_times(uuid, uuid, timestamptz, timestamptz, uuid),
  app.add_pt_charge(uuid), app.cancel_pt_charge(uuid), app.fill_assignments(uuid), app.tidy_sessions() from public;
grant execute on function app.booking_state(uuid), app.busy_times(uuid, uuid, timestamptz, timestamptz, uuid),
  app.add_pt_charge(uuid), app.cancel_pt_charge(uuid), app.fill_assignments(uuid) to repdesk_api;
grant execute on function app.fill_assignments(uuid), app.tidy_sessions() to repdesk_worker;
