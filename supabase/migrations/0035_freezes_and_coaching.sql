-- Task 20, findings 2, 5, 6, 10, 13, 31, 38 and 39: freezes, days without a membership, working hours that touch,
-- owners and staff who coach, members of a coach who left, and withdrawing a training request.

-- ---------- Days a member cannot train ----------

-- A cancelled membership takes its freezes with it.
create or replace function app.is_frozen(p_gym uuid, p_member uuid, p_day date) returns boolean
language sql stable security definer set search_path = '' as $$
  select exists (select 1 from public.freezes f
    join public.memberships ms on ms.gym_id = f.gym_id and ms.id = f.membership_id
    where f.gym_id = p_gym and ms.member_id = p_member and f.cancelled_at is null and ms.cancelled_at is null
      and p_day between f.starts_on and f.ends_on)
$$;

-- Why this member cannot train on this day, or nothing. For our own functions only.
create function app.day_problem(p_gym uuid, p_member uuid, p_day date) returns text
language sql stable security definer set search_path = '' as $$
  select case
    when app.is_frozen(p_gym, p_member, p_day) then 'The membership is frozen on this day'
    when not exists (select 1 from public.memberships ms join public.gym_settings g on g.gym_id = ms.gym_id
      where ms.gym_id = p_gym and ms.member_id = p_member and ms.cancelled_at is null
        and p_day between ms.starts_on and ms.expires_on + g.grace_days) then 'There is no membership on this day'
  end
$$;

-- The same for several days, for someone who may book this member.
create function app.member_day_problems(p_member uuid, p_days date[]) returns table (day date, problem text)
language sql stable security definer set search_path = '' as $$
  select d.day, p.problem from unnest(p_days) as d (day)
  cross join lateral (select app.day_problem(app.gym_id(), p_member, d.day) as problem) p
  where p.problem is not null and app.booking_state(p_member) is not null
$$;

-- The last word when a session is saved. The lock makes it wait for a freeze that is being saved, and the day is
-- read after that.
create function app.check_member_day(p_member uuid, p_day date) returns void
language plpgsql volatile security definer set search_path = '' as $$
declare
  problem text;
begin
  perform 1 from public.members where gym_id = app.gym_id() and id = p_member for share;
  problem := app.day_problem(app.gym_id(), p_member, p_day);
  if problem is not null then
    raise exception '%', problem using errcode = 'restrict_violation';
  end if;
end $$;
revoke execute on function app.day_problem(uuid, uuid, date), app.member_day_problems(uuid, date[]),
  app.check_member_day(uuid, date) from public;
grant execute on function app.member_day_problems(uuid, date[]), app.check_member_day(uuid, date) to repdesk_api;

create or replace function app.guard_session() returns trigger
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
    if new.status = 'booked' and new.starts_at is distinct from old.starts_at and new.starts_at > now() then
      perform app.check_member_day(new.member_id, day);
    end if;
    return new;
  end if;

  if new.assignment_id is null or new.rescheduled_from is not null then -- app.fill_assignments checks its own days
    if new.starts_at > now() then
      perform app.check_member_day(new.member_id, day);
    end if;
  end if;
  new.conducted_at := null;
  new.missed_at := null;
  new.replacement := null;
  new.replacement_until := null;
  if new.rescheduled_from is not null then
    if current_user = 'repdesk_api' then
      raise exception 'replacement sessions are added by the system' using errcode = 'insufficient_privilege';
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

create or replace function app.check_new_time(s sessions, p_starts_at timestamp with time zone) returns void
language plpgsql stable security definer set search_path = '' as $$
declare
  days record;
  day date := app.local_day(p_starts_at);
  problem text := app.day_problem(s.gym_id, s.member_id, day);
begin
  if p_starts_at is null or p_starts_at <= now() then
    raise exception 'choose a time that has not passed' using errcode = 'restrict_violation';
  end if;
  if s.status = 'booked' and p_starts_at = s.starts_at then
    raise exception 'choose a different time' using errcode = 'restrict_violation';
  end if;
  select * into days from app.session_days(s);
  if days.last_day is null or day > days.last_day then
    raise exception 'this session can only be rescheduled until %', coalesce(to_char(days.last_day, 'DD Mon YYYY'), 'the membership ends')
      using errcode = 'restrict_violation';
  end if;
  if day < days.first_day then
    raise exception 'this session can only be rescheduled from %', to_char(days.first_day, 'DD Mon YYYY') using errcode = 'restrict_violation';
  end if;
  if problem is not null then
    raise exception '%', problem using errcode = 'restrict_violation';
  end if;
  -- A booked session stays booked if its payment is voided, but no new one is added.
  if s.status <> 'booked' and s.training_request_id is not null and not app.training_paid(s.gym_id, s.training_request_id) then
    raise exception 'the training fee is not fully paid. Please ask at the desk' using errcode = 'restrict_violation';
  end if;
end $$;

create or replace function app.tidy_sessions() returns integer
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
        or app.is_frozen(s.gym_id, s.member_id, app.local_day(s.starts_at)));
  get diagnostics released = row_count;
  return finished + released;
end $$;

-- Hours that touch, such as 9 to 12 and 12 to 3, count as one.
create or replace function app.fill_assignments(p_assignment uuid DEFAULT NULL::uuid) returns integer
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
    and (select range_agg(numrange(extract(epoch from w.start_time), extract(epoch from w.end_time)))
      from public.coach_availability w where w.gym_id = a.gym_id and w.coach_id = a.coach_id and w.weekday = extract(isodow from d.day))
      @> numrange(extract(epoch from a.start_time), extract(epoch from a.start_time) + a.session_minutes * 60)
    and not exists (select 1 from public.coach_time_off o where o.gym_id = a.gym_id and o.coach_id = a.coach_id
      and o.starts_at < t.starts + a.session_minutes * interval '1 minute' and o.ends_at > t.starts)
    and app.day_problem(a.gym_id, a.member_id, d.day::date) is null
    and not exists (select 1 from public.sessions x where x.gym_id = a.gym_id and x.assignment_id = a.id
      and coalesce(x.slot_on, app.local_day(x.starts_at)) = d.day::date
      and (x.status <> 'cancelled' or x.cancel_reason is distinct from 'released'))
  on conflict do nothing;
  get diagnostics added = row_count;
  return added;
end $$;

create or replace function app.free_slots(s sessions, p_coach uuid) returns integer
language sql stable security definer set search_path = '' as $$
  with days as (select * from app.session_days(s)),
  hours as (
    select tstzrange(greatest((d.day::date + w.start_time) at time zone 'Asia/Karachi', date_trunc('minute', now()) + interval '1 minute'),
      (d.day::date + w.end_time) at time zone 'Asia/Karachi') as span
    from days cross join lateral generate_series(days.first_day, days.last_day, interval '1 day') as d (day)
    join public.coaches c on c.gym_id = s.gym_id and c.id = p_coach and c.is_active
    join public.coach_availability w on w.gym_id = c.gym_id and w.coach_id = c.id and w.weekday = extract(isodow from d.day)
    where (d.day::date + w.end_time) at time zone 'Asia/Karachi' > date_trunc('minute', now()) + interval '1 minute'
      and app.day_problem(s.gym_id, s.member_id, d.day::date) is null
  ),
  taken as (
    select coalesce(range_agg(t.span), '{}'::tstzmultirange) as spans from (
      select tstzrange(x.starts_at, x.ends_at) as span from public.sessions x
        where x.gym_id = s.gym_id and x.status <> 'cancelled' and x.ends_at > now()
          and (x.coach_id = p_coach or x.member_id = s.member_id)
      union all
      select tstzrange(o.starts_at, o.ends_at) from public.coach_time_off o
        where o.gym_id = s.gym_id and o.coach_id = p_coach and o.ends_at > now()) t
  )
  select greatest(0, coalesce((
      select sum(floor(extract(epoch from upper(free) - lower(free)) / extract(epoch from s.ends_at - s.starts_at)))
      from (select range_agg(span) as spans from hours) worked, taken, lateral unnest(worked.spans - taken.spans) as free), 0)
    - (select count(*) from public.sessions o where o.gym_id = s.gym_id and o.member_id = s.member_id
        and o.replacement_until >= app.today()
        and not exists (select 1 from public.sessions n where n.gym_id = o.gym_id and n.rescheduled_from = o.id)))::integer
$$;

-- How many coming sessions a freeze would cancel, shown before it is saved.
create function app.sessions_between(p_member uuid, p_from date, p_to date) returns integer
language sql stable security definer set search_path = '' as $$
  select count(*)::integer from public.sessions
  where gym_id = app.gym_for('owner', 'staff') and member_id = p_member and status = 'booked' and starts_at > now()
    and app.local_day(starts_at) between p_from and p_to
$$;
revoke execute on function app.sessions_between(uuid, date, date) from public;
grant execute on function app.sessions_between(uuid, date, date) to repdesk_api;

-- ---------- An owner or staff member who coaches finishes their own sessions ----------

create or replace function app.mark_conducted(p_session uuid) returns boolean
language plpgsql volatile security definer set search_path = '' as $$
begin
  update public.sessions set status = 'completed', conducted_at = now()
    where id = p_session and gym_id = app.gym_for('owner', 'staff', 'coach') and coach_id = app.own_coach_profile()
      and status <> 'cancelled' and ends_at <= now() and conducted_at is null and missed_at is null;
  return found;
end $$;

create or replace function app.mark_missed(p_session uuid) returns boolean
language plpgsql volatile security definer set search_path = '' as $$
begin
  update public.sessions set status = 'completed', missed_at = now()
    where id = p_session and gym_id = app.gym_for('owner', 'staff', 'coach') and coach_id = app.own_coach_profile()
      and status <> 'cancelled' and ends_at <= now() and conducted_at is null and missed_at is null;
  return found;
end $$;

create or replace function app.can_answer(c session_changes, s sessions) returns boolean
language sql stable security definer set search_path = '' as $$
  select coalesce(app.my_session(s) and case c.requested_role
    when 'coach' then s.member_id = app.member_id() or (app.gym_role() in ('owner', 'staff')
      and not app.can_sign_in(s.gym_id, (select user_id from public.members where gym_id = s.gym_id and id = s.member_id)))
    when 'member' then s.coach_id = app.own_coach_profile() or (app.gym_role() in ('owner', 'staff')
      and not app.can_sign_in(s.gym_id, (select user_id from public.coaches where gym_id = s.gym_id and id = s.coach_id and is_active)))
  end, false)
$$;

-- ---------- Members of a coach who no longer works: the desk may move them too ----------

create or replace function app.change_coach(p_member uuid, p_from uuid, p_to uuid, p_cancel uuid[]) returns jsonb
language plpgsql volatile security definer set search_path = '' as $$
declare
  gym uuid := app.gym_for('owner', 'staff');
  target public.coaches;
  coming uuid[];
  open_ones uuid[];
  dropped uuid[];
  months integer;
  bookings integer;
  slots integer;
begin
  if gym is null or (app.gym_role() = 'staff'
      and exists (select 1 from public.coaches where gym_id = gym and id = p_from and is_active)) then
    raise exception 'only the owner can change a coach who is working' using errcode = 'insufficient_privilege';
  end if;
  select * into target from public.coaches where gym_id = gym and id = p_to and is_active;
  if not found or p_to = p_from then
    raise exception 'choose another coach who is working' using errcode = 'restrict_violation';
  end if;
  perform 1 from public.members where gym_id = gym and id = p_member for no key update;
  perform 1 from public.sessions where gym_id = gym and member_id = p_member and coach_id = p_from order by id for update;

  update public.training_requests set coach_id = p_to
    where gym_id = gym and member_id = p_member and coach_id = p_from and status = 'approved' and ends_on >= app.today();
  get diagnostics months = row_count;
  update public.booking_series set coach_id = p_to
    where gym_id = gym and member_id = p_member and coach_id = p_from and status = 'active' and ends_on >= app.today();
  get diagnostics bookings = row_count;
  update public.trainer_assignments set coach_id = p_to
    where gym_id = gym and member_id = p_member and coach_id = p_from and (ends_on is null or ends_on >= app.today());
  get diagnostics slots = row_count;
  select array_agg(id) into coming from public.sessions
    where gym_id = gym and member_id = p_member and coach_id = p_from and status = 'booked' and starts_at > now();
  if months + bookings + slots = 0 and coming is null then
    raise exception 'this member has no training with this coach' using errcode = 'restrict_violation';
  end if;
  if (months + bookings > 0 and target.coach_type = 'general') or (slots > 0 and target.coach_type = 'personal') then
    raise exception 'the new coach does not do this type of training' using errcode = 'restrict_violation';
  end if;

  dropped := array(select unnest(coming) intersect select unnest(p_cancel));
  -- Replacements still owed, and missed sessions that can still be rescheduled. A missed one stays with the old
  -- coach if the new coach had another session at that time.
  select array_agg(s.id) into open_ones from public.sessions s
    where s.gym_id = gym and s.member_id = p_member and s.coach_id = p_from
      and app.can_reschedule(s.id) is not null and (s.replacement_until is not null or (s.missed_at is not null and not exists (select 1 from public.sessions x
        where x.gym_id = gym and x.coach_id = p_to and x.status <> 'cancelled' and x.starts_at < s.ends_at and x.ends_at > s.starts_at)));
  insert into public.session_changes (gym_id, session_id, kind, status, old_starts_at, old_coach_id, new_coach_id, requested_by, requested_role)
    select gym, s.id, 'coach', 'applied', s.starts_at, p_from, p_to, app.user_id(), app.gym_role()
    from public.sessions s where s.id = any (coming || open_ones);
  update public.sessions set coach_id = p_to where id = any (coming || open_ones) and not id = any (dropped);
  return jsonb_build_object('sessions', coalesce(cardinality(coming), 0) - cardinality(dropped), 'cancelled', cardinality(dropped),
    'owed', app.cancel_these(dropped, p_to, null));
end $$;

create or replace function app.replacements_with(p_coach uuid, p_sessions uuid[]) returns integer
language sql stable security definer set search_path = '' as $$
  select least(cardinality(p_sessions), coalesce(max(app.free_slots(s, p_coach)), 0))::integer
  from public.sessions s where s.gym_id = app.gym_for('owner', 'staff') and s.id = any (p_sessions)
$$;

-- ---------- A member withdraws a request nobody has paid towards ----------

alter table public.training_requests drop constraint training_requests_status_check,
  add constraint training_requests_status_check check (status in ('requested', 'approved', 'rejected', 'withdrawn'));

create function app.withdraw_training(p_request uuid) returns void
language plpgsql volatile security definer set search_path = '' as $$
declare
  gym uuid := app.gym_for('member');
begin
  -- The lock makes it wait for a payment that is being saved.
  perform 1 from public.members where gym_id = gym and id = app.member_id() for no key update;
  perform 1 from public.training_requests where gym_id = gym and id = p_request and member_id = app.member_id() for update;
  if not found then
    raise exception 'you cannot withdraw this request' using errcode = 'insufficient_privilege';
  end if;
  if exists (select 1 from public.charges c where c.gym_id = gym and c.training_request_id = p_request
      and app.charge_paid(c.gym_id, c.id) > 0) then
    raise exception 'part of the fee is already paid. Please ask at the desk' using errcode = 'restrict_violation';
  end if;
  update public.training_requests set status = 'withdrawn', decided_by = app.user_id(), decided_at = now()
    where id = p_request and status = 'requested';
  if not found then
    raise exception 'only an open request can be withdrawn' using errcode = 'restrict_violation';
  end if;
  update public.charges set voided_at = now(), voided_by = app.user_id(), void_reason = 'Training request withdrawn'
    where gym_id = gym and training_request_id = p_request and voided_at is null;
end $$;
revoke execute on function app.withdraw_training(uuid) from public;
grant execute on function app.withdraw_training(uuid) to repdesk_api;

create or replace function app.training_list() returns TABLE(id uuid, member_id uuid, member_name text, coach_id uuid, coach_name text, status text, fee_paid boolean, fee integer, paid integer, starts_on date, ends_on date, reject_reason text, requested_at timestamp with time zone, decided_at timestamp with time zone)
language sql stable security definer set search_path = '' as $$
  select r.id, r.member_id, m.full_name, r.coach_id, co.display_name,
    case when r.status in ('rejected', 'withdrawn') then r.status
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

create or replace function app.approve_training(p_request uuid) returns void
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
  if request.status = 'withdrawn' then
    raise exception 'the member has withdrawn this request' using errcode = 'restrict_violation';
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
