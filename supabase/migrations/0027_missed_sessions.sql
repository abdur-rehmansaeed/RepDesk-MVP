-- Task 07: a coach can mark an ended session as missed. The coach or the member can then reschedule it once.
-- The missed session stays as it is, and a new one is added that points back to it.

alter table public.sessions add column missed_at timestamptz,
  add column rescheduled_from uuid,
  add constraint sessions_missed_or_conducted check (missed_at is null or (conducted_at is null and status <> 'cancelled')),
  add foreign key (gym_id, rescheduled_from) references public.sessions (gym_id, id);
create unique index sessions_rescheduled_once on public.sessions (gym_id, rescheduled_from)
  where rescheduled_from is not null;

-- As before, but a session already marked as missed stays missed.
create or replace function app.mark_conducted(p_session uuid) returns boolean
language plpgsql volatile security definer set search_path = '' as $$
begin
  update public.sessions set status = 'completed', conducted_at = now()
    where id = p_session and gym_id = app.gym_for('coach') and coach_id = app.coach_id()
      and status <> 'cancelled' and ends_at <= now() and conducted_at is null and missed_at is null;
  return found;
end $$;

-- The same rules: only the session's own coach, once it has ended.
create function app.mark_missed(p_session uuid) returns boolean
language plpgsql volatile security definer set search_path = '' as $$
begin
  update public.sessions set status = 'completed', missed_at = now()
    where id = p_session and gym_id = app.gym_for('coach') and coach_id = app.coach_id()
      and status <> 'cancelled' and ends_at <= now() and conducted_at is null and missed_at is null;
  return found;
end $$;

-- The last day a missed session can move to: the end of its approved month, or of its booking if it has no
-- approval, or 30 days later for a daily slot. Never past the membership plus grace. For our own functions only.
create function app.reschedule_until(p_session public.sessions) returns date
language sql stable security definer set search_path = '' as $$
  select least(
    coalesce(
      (select r.ends_on from public.training_requests r where r.gym_id = p_session.gym_id and r.id = p_session.training_request_id),
      (select b.ends_on from public.booking_series b where b.gym_id = p_session.gym_id and b.id = p_session.series_id),
      app.local_day(p_session.starts_at) + 30),
    (select m.expires_on + g.grace_days from public.member_overview m
      join public.gym_settings g on g.gym_id = m.gym_id
      where m.gym_id = p_session.gym_id and m.id = p_session.member_id))
$$;

-- Until when this person may reschedule the session, or nothing if it cannot be rescheduled.
create function app.can_reschedule(p_session uuid) returns date
language sql stable security definer set search_path = '' as $$
  select u.last_day from public.sessions s
  cross join lateral (select app.reschedule_until(s) as last_day) u
  where s.id = p_session and s.gym_id = app.gym_for('coach', 'member')
    and (s.coach_id = app.coach_id() or s.member_id = app.member_id())
    and s.missed_at is not null and s.rescheduled_from is null and u.last_day >= app.today()
    and not exists (select 1 from public.sessions n where n.gym_id = s.gym_id and n.rescheduled_from = s.id)
$$;

-- Only the session's own coach or member. Working hours and days off are checked by the API, as for bookings;
-- overlaps by the constraints on the table.
create function app.reschedule_session(p_session uuid, p_starts_at timestamptz) returns uuid
language plpgsql volatile security definer set search_path = '' as $$
declare
  missed public.sessions;
  last_day date;
  day date := app.local_day(p_starts_at);
  made uuid;
begin
  -- The lock makes two people rescheduling at once wait for each other.
  select * into missed from public.sessions
    where id = p_session and gym_id = app.gym_for('coach', 'member')
      and (coach_id = app.coach_id() or member_id = app.member_id()) for update;
  if not found then
    raise exception 'you cannot reschedule this session' using errcode = 'insufficient_privilege';
  end if;
  if missed.missed_at is null then
    raise exception 'only a session the coach marked as missed can be rescheduled' using errcode = 'restrict_violation';
  end if;
  if missed.rescheduled_from is not null then
    raise exception 'this session already replaced a missed one, so it cannot be rescheduled again' using errcode = 'restrict_violation';
  end if;
  if exists (select 1 from public.sessions where gym_id = missed.gym_id and rescheduled_from = missed.id) then
    raise exception 'this session was already rescheduled' using errcode = 'restrict_violation';
  end if;
  if p_starts_at <= now() then
    raise exception 'choose a time that has not passed' using errcode = 'restrict_violation';
  end if;
  last_day := app.reschedule_until(missed);
  if last_day is null or day > last_day then
    raise exception 'this session can only be rescheduled until %', coalesce(to_char(last_day, 'DD Mon YYYY'), 'the membership ends')
      using errcode = 'restrict_violation';
  end if;
  if exists (select 1 from public.freezes f
      join public.memberships ms on ms.gym_id = f.gym_id and ms.id = f.membership_id
      where f.gym_id = missed.gym_id and ms.member_id = missed.member_id and f.cancelled_at is null
        and day between f.starts_on and f.ends_on) then
    raise exception 'the membership is frozen on this day' using errcode = 'restrict_violation';
  end if;
  if missed.training_request_id is not null and not app.training_paid(missed.gym_id, missed.training_request_id) then
    raise exception 'the training fee is not fully paid. Please ask at the desk' using errcode = 'restrict_violation';
  end if;
  -- slot_on keeps the day a daily slot stands for, so the calendar still fills the new day as usual.
  insert into public.sessions (gym_id, branch_id, coach_id, member_id, series_id, assignment_id, slot_on,
      training_request_id, rescheduled_from, starts_at, ends_at)
    values (missed.gym_id, missed.branch_id, missed.coach_id, missed.member_id, missed.series_id, missed.assignment_id,
      case when missed.assignment_id is not null then coalesce(missed.slot_on, app.local_day(missed.starts_at)) end,
      missed.training_request_id, missed.id, p_starts_at, p_starts_at + (missed.ends_at - missed.starts_at))
    returning id into made;
  return made;
end $$;

-- As in 0026, with two additions: marks cannot be set while adding a session, and only
-- app.reschedule_session adds a replacement, which keeps the approval of the session it replaces.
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
    return new;
  end if;

  new.conducted_at := null;
  new.missed_at := null;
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

revoke execute on function app.mark_missed(uuid), app.reschedule_until(public.sessions), app.can_reschedule(uuid),
  app.reschedule_session(uuid, timestamptz) from public;
grant execute on function app.mark_missed(uuid), app.can_reschedule(uuid), app.reschedule_session(uuid, timestamptz)
  to repdesk_api;
