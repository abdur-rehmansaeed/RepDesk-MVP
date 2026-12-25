-- Task 08: coach and member agree on a new time, the desk changes it at once, and a cancellation by the coach or
-- the gym owes a replacement. Sessions change only through the functions below, which also keep the history.

-- Set when a session is cancelled from now on: 'none' by the member, 'owed' until a day, or 'lost' if no free
-- time was left. Empty for older cancellations, freezes and ended daily slots, which owe nothing.
alter table public.sessions add column replacement text check (replacement in ('none', 'owed', 'lost')),
  add column replacement_until date,
  add constraint sessions_replacement_cancelled check (replacement is null or status = 'cancelled'),
  add constraint sessions_replacement_day check (coalesce(replacement = 'owed', false) = (replacement_until is not null));

-- Every change and every request. rescheduled_from on the new session links a replacement to its original.
create table public.session_changes (
  id uuid primary key default gen_random_uuid(),
  gym_id uuid not null references public.gyms (id),
  session_id uuid not null,
  kind text not null check (kind in ('reschedule', 'cancel', 'coach')),
  -- 'closed' means that another change to the session came first.
  status text not null check (status in ('waiting', 'applied', 'declined', 'withdrawn', 'expired', 'closed')),
  old_starts_at timestamptz not null,
  new_starts_at timestamptz,
  old_coach_id uuid not null,
  new_coach_id uuid,
  note text check (btrim(note) <> '' and char_length(note) <= 100),
  requested_by uuid not null references public.users (id),
  requested_role text not null check (requested_role in ('owner', 'staff', 'coach', 'member')),
  decided_by uuid references public.users (id),
  decided_role text check (decided_role in ('owner', 'staff', 'coach', 'member')),
  decided_at timestamptz,
  expires_at timestamptz,
  created_at timestamptz not null default now(),
  foreign key (gym_id, session_id) references public.sessions (gym_id, id),
  foreign key (gym_id, old_coach_id) references public.coaches (gym_id, id),
  foreign key (gym_id, new_coach_id) references public.coaches (gym_id, id),
  check ((kind = 'reschedule') = (new_starts_at is not null)),
  check ((kind = 'coach') = (new_coach_id is not null)),
  check (status <> 'waiting' or (kind = 'reschedule' and expires_at is not null))
);
create unique index session_changes_one_waiting on public.session_changes (gym_id, session_id) where status = 'waiting';
create index on public.session_changes (gym_id, session_id);
create index on public.session_changes (gym_id, old_coach_id);
create index on public.session_changes (gym_id, new_coach_id);
create index on public.session_changes (requested_by);
create index on public.session_changes (decided_by);
-- No policies and no rights: the API reads and adds to it only through functions, and nobody can edit a note.
alter table public.session_changes enable row level security;

-- Moving, cancelling or giving a session to another coach now goes through the functions only.
revoke update on public.sessions from repdesk_api;
revoke update (coach_id) on public.trainer_assignments from repdesk_api;

-- ---------- For our own functions only ----------

create function app.cutoff() returns interval
language sql stable security definer set search_path = '' as $$
  select booking_cutoff_minutes * interval '1 minute' from public.gym_settings where gym_id = app.gym_id()
$$;

-- The desk for any session, a coach and a member for their own.
create function app.my_session(s public.sessions) returns boolean
language sql stable security definer set search_path = '' as $$
  select coalesce(s.gym_id = app.gym_for('owner', 'staff', 'coach', 'member')
    and (app.gym_role() in ('owner', 'staff') or s.coach_id = app.coach_id() or s.member_id = app.member_id()), false)
$$;

create function app.can_sign_in(p_gym uuid, p_user uuid) returns boolean
language sql stable security definer set search_path = '' as $$
  select exists (select 1 from public.gym_users where gym_id = p_gym and user_id = p_user and is_active)
$$;

-- The days this session or its replacement may be on: the approved month, or the booking's own dates if it has no
-- approval, or up to 30 days later for a daily slot. Never past the membership plus grace.
create function app.session_days(s public.sessions, out first_day date, out last_day date)
language sql stable security definer set search_path = '' as $$
  select greatest(app.today(), coalesce(r.starts_on, b.starts_on)),
    case when m.expires_on is not null and m.archived_at is null then
      least(coalesce(r.ends_on, b.ends_on, app.local_day(s.starts_at) + 30), m.expires_on + g.grace_days) end
  from public.member_overview m
  join public.gym_settings g on g.gym_id = m.gym_id
  left join public.training_requests r on r.gym_id = s.gym_id and r.id = s.training_request_id
  left join public.booking_series b on b.gym_id = s.gym_id and b.id = s.series_id
  where m.gym_id = s.gym_id and m.id = s.member_id
$$;

create function app.is_frozen(p_gym uuid, p_member uuid, p_day date) returns boolean
language sql stable security definer set search_path = '' as $$
  select exists (select 1 from public.freezes f
    join public.memberships ms on ms.gym_id = f.gym_id and ms.id = f.membership_id
    where f.gym_id = p_gym and ms.member_id = p_member and f.cancelled_at is null
      and p_day between f.starts_on and f.ends_on)
$$;

-- How many more replacements of this length fit with this coach before the last day: the coach's hours, without
-- days off, frozen days and booked times, less the replacements this member is already owed. Sessions about to be
-- cancelled are still booked here, so their own times do not count.
create function app.free_slots(s public.sessions, p_coach uuid) returns integer
language sql stable security definer set search_path = '' as $$
  with days as (select * from app.session_days(s)),
  hours as (
    select tstzrange(greatest((d.day::date + w.start_time) at time zone 'Asia/Karachi', date_trunc('minute', now()) + interval '1 minute'),
      (d.day::date + w.end_time) at time zone 'Asia/Karachi') as span
    from days cross join lateral generate_series(days.first_day, days.last_day, interval '1 day') as d (day)
    join public.coaches c on c.gym_id = s.gym_id and c.id = p_coach and c.is_active
    join public.coach_availability w on w.gym_id = c.gym_id and w.coach_id = c.id and w.weekday = extract(isodow from d.day)
    where (d.day::date + w.end_time) at time zone 'Asia/Karachi' > date_trunc('minute', now()) + interval '1 minute'
      and not app.is_frozen(s.gym_id, s.member_id, d.day::date)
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
      from hours, taken, lateral unnest(tstzmultirange(hours.span) - taken.spans) as free), 0)
    - (select count(*) from public.sessions o where o.gym_id = s.gym_id and o.member_id = s.member_id
        and o.replacement_until >= app.today()
        and not exists (select 1 from public.sessions n where n.gym_id = o.gym_id and n.rescheduled_from = o.id)))::integer
$$;

-- Why the signed-in person cannot reschedule this session, or nothing if they can.
create function app.reschedule_refusal(s public.sessions) returns text
language sql stable security definer set search_path = '' as $$
  select case
    when exists (select 1 from public.sessions n where n.gym_id = s.gym_id and n.rescheduled_from = s.id)
      then 'this session was already rescheduled'
    when s.missed_at is not null then
      -- One reschedule in total, also if a replacement in between was cancelled.
      case when exists (
          with recursive earlier as (
            select s.rescheduled_from as id
            union all
            select p.rescheduled_from from public.sessions p join earlier on p.id = earlier.id
          ) select 1 from earlier join public.sessions x on x.id = earlier.id where x.missed_at is not null)
        then 'this session already replaced a missed one, so it cannot be rescheduled again' end
    when s.status = 'cancelled' then
      case when s.replacement_until is null then 'no replacement is owed for this session'
        when s.replacement_until < app.today() then 'the replacement for this session was not used in time, so it is lost' end
    when s.status <> 'booked' or s.starts_at <= now()
      then 'only a coming session, or one the coach marked as missed, can be rescheduled'
    when app.gym_role() in ('coach', 'member') and s.starts_at <= now() + app.cutoff()
      then format('it is too late to reschedule this session. That is possible until %s minutes before', extract(epoch from app.cutoff())::integer / 60)
    when app.gym_role() = 'member' and exists (select 1 from public.session_changes c
        where c.gym_id = s.gym_id and c.session_id = s.id and c.kind = 'reschedule' and c.status = 'applied' and c.requested_role = 'member')
      then 'you have already rescheduled this session once'
  end
$$;

-- Checked when asking and again when accepting. Working hours and days off are checked by the API, as for
-- bookings; overlaps by the constraints on the table.
create function app.check_new_time(s public.sessions, p_starts_at timestamptz) returns void
language plpgsql stable security definer set search_path = '' as $$
declare
  days record;
  day date := app.local_day(p_starts_at);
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
  if app.is_frozen(s.gym_id, s.member_id, day) then
    raise exception 'the membership is frozen on this day' using errcode = 'restrict_violation';
  end if;
  -- A booked session stays booked if its payment is voided, but no new one is added.
  if s.status <> 'booked' and s.training_request_id is not null and not app.training_paid(s.gym_id, s.training_request_id) then
    raise exception 'the training fee is not fully paid. Please ask at the desk' using errcode = 'restrict_violation';
  end if;
end $$;

-- A coming session moves. A missed or cancelled one stays as it is, and a new session is added in its place.
create function app.apply_new_time(s public.sessions, p_starts_at timestamptz) returns void
language plpgsql volatile security definer set search_path = '' as $$
begin
  if s.status = 'booked' then
    update public.sessions set starts_at = p_starts_at, ends_at = p_starts_at + (s.ends_at - s.starts_at) where id = s.id;
    return;
  end if;
  -- slot_on keeps the day a daily slot stands for, so the calendar still fills the new day as usual.
  insert into public.sessions (gym_id, branch_id, coach_id, member_id, series_id, assignment_id, slot_on,
      training_request_id, rescheduled_from, starts_at, ends_at)
    values (s.gym_id, s.branch_id,
      -- A missed session can stay with the old coach after the owner moved the member to another one.
      coalesce((select coach_id from public.training_requests where gym_id = s.gym_id and id = s.training_request_id),
        (select coach_id from public.booking_series where gym_id = s.gym_id and id = s.series_id),
        (select coach_id from public.trainer_assignments where gym_id = s.gym_id and id = s.assignment_id), s.coach_id),
      s.member_id, s.series_id, s.assignment_id,
      case when s.assignment_id is not null then coalesce(s.slot_on, app.local_day(s.starts_at)) end,
      s.training_request_id, s.id, p_starts_at, p_starts_at + (s.ends_at - s.starts_at));
end $$;

-- Cancels these sessions and returns how many replacements are owed. The earliest sessions come first.
create function app.cancel_these(p_ids uuid[], p_coach uuid, p_note text) returns integer
language plpgsql volatile security definer set search_path = '' as $$
declare
  one record;
  owes boolean := app.gym_role() <> 'member';
  owed integer := 0;
  gives boolean;
begin
  for one in
    select x.id, x.gym_id, x.starts_at, x.coach_id, d.last_day, case when owes then app.free_slots(x, p_coach) else 0 end as slots
    from public.sessions x cross join lateral app.session_days(x) d
    where x.id = any (p_ids) order by x.starts_at
  loop
    gives := owed < one.slots and one.last_day is not null;
    owed := owed + gives::integer;
    insert into public.session_changes (gym_id, session_id, kind, status, old_starts_at, old_coach_id, note, requested_by, requested_role)
      values (one.gym_id, one.id, 'cancel', 'applied', one.starts_at, one.coach_id, p_note, app.user_id(), app.gym_role());
    update public.sessions set status = 'cancelled', cancelled_at = now(), cancelled_by = app.user_id(), coach_id = p_coach,
      replacement = case when not owes then 'none' when gives then 'owed' else 'lost' end,
      replacement_until = case when gives then one.last_day end
      where id = one.id;
  end loop;
  return owed;
end $$;

-- A request for a session that was changed or cancelled meanwhile is no longer open.
create function app.close_requests() returns trigger
language plpgsql security definer set search_path = '' as $$
begin
  if (new.status, new.starts_at, new.coach_id) is distinct from (old.status, old.starts_at, old.coach_id) then
    update public.session_changes set status = case when expires_at <= now() then 'expired' else 'closed' end
      where gym_id = new.gym_id and session_id = new.id and status = 'waiting';
  end if;
  return null;
end $$;
create trigger close_requests after update on public.sessions for each row execute function app.close_requests();

-- ---------- What the API may call ----------

-- Until when this person may reschedule the session, or nothing if they cannot.
create or replace function app.can_reschedule(p_session uuid) returns date
language sql stable security definer set search_path = '' as $$
  select d.last_day from public.sessions s cross join lateral app.session_days(s) d
  where s.id = p_session and app.my_session(s) and app.reschedule_refusal(s) is null and d.last_day >= app.today()
$$;

drop function app.reschedule_session(uuid, timestamptz);
drop function app.reschedule_until(public.sessions);

-- The desk changes the time at once (returns true). A coach or member asks, and the other one must accept
-- (returns false). A request ends at the cut-off before the old or the new time, whichever is first.
create function app.reschedule_session(p_session uuid, p_starts_at timestamptz, p_note text) returns boolean
language plpgsql volatile security definer set search_path = '' as $$
declare
  s public.sessions;
  at_once boolean := app.gym_role() in ('owner', 'staff');
  refusal text;
  until_when timestamptz;
begin
  -- The lock makes two people changing one session wait for each other.
  select * into s from public.sessions x where x.id = p_session and app.my_session(x) for update;
  if not found then
    raise exception 'you cannot reschedule this session' using errcode = 'insufficient_privilege';
  end if;
  refusal := app.reschedule_refusal(s);
  if refusal is not null then
    raise exception '%', refusal using errcode = 'restrict_violation';
  end if;
  perform app.check_new_time(s, p_starts_at);
  update public.session_changes set status = case when expires_at <= now() then 'expired' else 'closed' end
    where gym_id = s.gym_id and session_id = s.id and status = 'waiting' and (at_once or expires_at <= now());
  if not at_once then
    until_when := least(p_starts_at, case when s.status = 'booked' then s.starts_at end) - app.cutoff();
    if until_when <= now() then
      raise exception 'choose a later time. The other side can accept only until % minutes before', extract(epoch from app.cutoff())::integer / 60
        using errcode = 'restrict_violation';
    end if;
    if exists (select 1 from public.session_changes where gym_id = s.gym_id and session_id = s.id and status = 'waiting') then
      raise exception 'there is already an open request for this session' using errcode = 'restrict_violation';
    end if;
  end if;
  insert into public.session_changes (gym_id, session_id, kind, status, old_starts_at, new_starts_at, old_coach_id, note,
      requested_by, requested_role, expires_at)
    values (s.gym_id, s.id, 'reschedule', case when at_once then 'applied' else 'waiting' end, s.starts_at, p_starts_at, s.coach_id,
      p_note, app.user_id(), app.gym_role(), until_when);
  if at_once then
    perform app.apply_new_time(s, p_starts_at);
  end if;
  return at_once;
end $$;

-- Who may accept or decline: the other side, or the desk for someone who has no login.
create function app.can_answer(c public.session_changes, s public.sessions) returns boolean
language sql stable security definer set search_path = '' as $$
  select coalesce(app.my_session(s) and case c.requested_role
    when 'coach' then s.member_id = app.member_id() or (app.gym_role() in ('owner', 'staff')
      and not app.can_sign_in(s.gym_id, (select user_id from public.members where gym_id = s.gym_id and id = s.member_id)))
    when 'member' then s.coach_id = app.coach_id() or (app.gym_role() in ('owner', 'staff')
      and not app.can_sign_in(s.gym_id, (select user_id from public.coaches where gym_id = s.gym_id and id = s.coach_id and is_active)))
  end, false)
$$;

-- p_answer is 'accept', 'decline' or 'withdraw'. Only the person who asked can withdraw.
create function app.answer_request(p_change uuid, p_answer text) returns void
language plpgsql volatile security definer set search_path = '' as $$
declare
  c public.session_changes;
  s public.sessions;
begin
  select x.* into s from public.sessions x join public.session_changes r on r.gym_id = x.gym_id and r.session_id = x.id
    where r.id = p_change and app.my_session(x) for update of x;
  select * into c from public.session_changes where id = p_change and session_id = s.id;
  if c.id is null or p_answer is null or p_answer not in ('accept', 'decline', 'withdraw')
    or not (case when p_answer = 'withdraw' then c.requested_by = app.user_id() else app.can_answer(c, s) end) then
    raise exception 'you cannot answer this request' using errcode = 'insufficient_privilege';
  end if;
  if c.status = 'expired' or (c.status = 'waiting' and c.expires_at <= now()) then
    raise exception 'this request was not answered in time, so nothing changes' using errcode = 'restrict_violation';
  end if;
  if c.status <> 'waiting' then
    raise exception 'this request is no longer open' using errcode = 'restrict_violation';
  end if;
  if p_answer = 'accept' then
    perform app.check_new_time(s, c.new_starts_at);
  end if;
  update public.session_changes set decided_by = app.user_id(), decided_role = app.gym_role(), decided_at = now(),
    status = case p_answer when 'accept' then 'applied' when 'decline' then 'declined' else 'withdrawn' end
    where id = c.id;
  if p_answer = 'accept' then
    perform app.apply_new_time(s, c.new_starts_at);
  end if;
end $$;

-- The sessions this person could cancel now, either one or all remaining ones of a booking.
create function app.cancellable(p_session uuid, p_series uuid) returns setof public.sessions
language sql stable security definer set search_path = '' as $$
  select s from public.sessions s
  where (s.id = p_session or s.series_id = p_series) and app.my_session(s) and s.status = 'booked' and s.starts_at > now()
    and (app.gym_role() <> 'member' or s.starts_at >= now() + app.cutoff())
$$;

-- What a cancellation would do, to show before it is confirmed.
create function app.cancel_preview(p_session uuid, p_series uuid) returns jsonb
language sql stable security definer set search_path = '' as $$
  select jsonb_build_object('sessions', count(*), 'owed', case when app.gym_role() = 'member' then 0 else
      least(count(*), coalesce((select app.free_slots(f, f.coach_id) from app.cancellable(p_session, p_series) f order by f.starts_at limit 1), 0)) end,
    'last_day', max(d.last_day),
    'stay', (select count(*) from public.sessions x where (x.id = p_session or x.series_id = p_series) and app.my_session(x)
      and x.status = 'booked' and x.starts_at > now()) - count(*))
  from app.cancellable(p_session, p_series) s cross join lateral app.session_days(s) d
$$;

-- Returns how many were cancelled and how many replacements are owed.
create function app.cancel_sessions(p_session uuid, p_series uuid, p_note text) returns jsonb
language plpgsql volatile security definer set search_path = '' as $$
declare
  ids uuid[];
  coach uuid;
begin
  if (p_session is null) = (p_series is null) then
    raise exception 'choose one session or one booking' using errcode = 'restrict_violation';
  end if;
  perform 1 from public.sessions s where (s.id = p_session or s.series_id = p_series) and app.my_session(s) order by s.id for update;
  if not found then
    raise exception 'you cannot cancel this' using errcode = 'insufficient_privilege';
  end if;
  select array_agg(s.id), (array_agg(s.coach_id))[1] into ids, coach from app.cancellable(p_session, p_series) s;
  if p_session is not null and ids is null then
    raise exception 'it is too late to cancel this session%', case when app.gym_role() = 'member' and app.cutoff() > interval '0'
      then format('. Sessions can be cancelled until %s minutes before', extract(epoch from app.cutoff())::integer / 60) else '' end
      using errcode = 'restrict_violation';
  end if;
  if p_series is not null then
    update public.booking_series set status = 'cancelled' where gym_id = app.gym_id() and id = p_series;
  end if;
  return jsonb_build_object('sessions', coalesce(cardinality(ids), 0),
    'owed', case when ids is null then 0 else app.cancel_these(ids, coach, p_note) end);
end $$;

-- For a freeze, or when a daily slot ends: the desk frees the coming sessions and no replacement is owed.
create function app.release_sessions(p_member uuid, p_assignment uuid, p_from date, p_to date) returns integer
language plpgsql volatile security definer set search_path = '' as $$
declare
  released integer;
begin
  if app.gym_for('owner', 'staff') is null then
    raise exception 'staff only' using errcode = 'insufficient_privilege';
  end if;
  update public.sessions set status = 'cancelled', cancelled_at = now(), cancelled_by = app.user_id()
    where gym_id = app.gym_id() and status = 'booked' and starts_at > now()
      and ((p_assignment is null and member_id = p_member and app.local_day(starts_at) between p_from and p_to)
        or (p_member is null and assignment_id = p_assignment));
  get diagnostics released = row_count;
  return released;
end $$;

-- Only the owner: everything still to come with one coach goes to another, without a fee. Sessions in p_cancel are
-- those the new coach cannot do; they are cancelled and a replacement with the new coach is owed.
create function app.change_coach(p_member uuid, p_from uuid, p_to uuid, p_cancel uuid[]) returns jsonb
language plpgsql volatile security definer set search_path = '' as $$
declare
  gym uuid := app.gym_for('owner');
  target public.coaches;
  coming uuid[];
  open_ones uuid[];
  dropped uuid[];
  months integer;
  bookings integer;
  slots integer;
begin
  if gym is null then
    raise exception 'only the owner can change the coach' using errcode = 'insufficient_privilege';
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
    select gym, s.id, 'coach', 'applied', s.starts_at, p_from, p_to, app.user_id(), 'owner'
    from public.sessions s where s.id = any (coming || open_ones);
  update public.sessions set coach_id = p_to where id = any (coming || open_ones) and not id = any (dropped);
  return jsonb_build_object('sessions', coalesce(cardinality(coming), 0) - cardinality(dropped), 'cancelled', cardinality(dropped),
    'owed', app.cancel_these(dropped, p_to, null));
end $$;

-- How many of these sessions could be replaced with the new coach, to show the owner before confirming.
create function app.replacements_with(p_coach uuid, p_sessions uuid[]) returns integer
language sql stable security definer set search_path = '' as $$
  select least(cardinality(p_sessions), coalesce(max(app.free_slots(s, p_coach)), 0))::integer
  from public.sessions s where s.gym_id = app.gym_for('owner') and s.id = any (p_sessions)
$$;

-- The history of these sessions, with who did it. "expired" is worked out here, so nothing has to run for it.
create function app.session_history(p_sessions uuid[]) returns table (id uuid, session_id uuid, kind text, status text,
  old_starts_at timestamptz, new_starts_at timestamptz, old_coach text, new_coach text, note text, by_name text, by_role text,
  decided_name text, decided_role text, expires_at timestamptz, created_at timestamptz, can_answer boolean, can_withdraw boolean)
language sql stable security definer set search_path = '' as $$
  select c.id, c.session_id, c.kind, x.status, c.old_starts_at, c.new_starts_at, o.display_name, n.display_name, c.note,
    u.full_name, c.requested_role, d.full_name, c.decided_role, c.expires_at, c.created_at,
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

-- Sessions someone still has to act on: an open request, or a replacement that is owed.
create function app.open_sessions() returns setof uuid
language sql stable security definer set search_path = '' as $$
  select s.id from public.sessions s
  where s.gym_id = app.gym_id() and app.my_session(s) and (
    exists (select 1 from public.session_changes c where c.gym_id = s.gym_id and c.session_id = s.id
      and c.status = 'waiting' and c.expires_at > now())
    or (s.replacement_until >= app.today()
      and not exists (select 1 from public.sessions n where n.gym_id = s.gym_id and n.rescheduled_from = s.id)))
$$;

-- As in 0027, with one addition: a replacement cannot be claimed while adding a session.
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

-- As in 0016, with one addition: the notes this member wrote are removed too.
create or replace function app.erase_member(p_member uuid) returns uuid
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
  update public.session_changes set note = null where gym_id = gym and requested_by = login;
  return result;
end $$;

revoke execute on function app.cutoff(), app.my_session(public.sessions), app.can_sign_in(uuid, uuid), app.session_days(public.sessions),
  app.is_frozen(uuid, uuid, date), app.free_slots(public.sessions, uuid), app.reschedule_refusal(public.sessions),
  app.check_new_time(public.sessions, timestamptz), app.apply_new_time(public.sessions, timestamptz),
  app.cancel_these(uuid[], uuid, text), app.close_requests(), app.reschedule_session(uuid, timestamptz, text),
  app.can_answer(public.session_changes, public.sessions), app.answer_request(uuid, text), app.cancellable(uuid, uuid),
  app.cancel_preview(uuid, uuid), app.cancel_sessions(uuid, uuid, text), app.release_sessions(uuid, uuid, date, date),
  app.change_coach(uuid, uuid, uuid, uuid[]), app.replacements_with(uuid, uuid[]), app.session_history(uuid[]), app.open_sessions()
  from public;
grant execute on function app.reschedule_session(uuid, timestamptz, text), app.answer_request(uuid, text), app.cancel_preview(uuid, uuid),
  app.cancel_sessions(uuid, uuid, text), app.release_sessions(uuid, uuid, date, date), app.change_coach(uuid, uuid, uuid, uuid[]),
  app.replacements_with(uuid, uuid[]), app.session_history(uuid[]), app.open_sessions() to repdesk_api;
