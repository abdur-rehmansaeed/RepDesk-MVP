"""The owner's analytics of their own gym, for the days they choose, in Pakistan time."""

from datetime import date, time, timedelta
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Query
from pydantic import BaseModel

from app.core.errors import AppError
from app.core.permissions import Owner
from app.core.values import at, today
from app.modules.reports.router import DayCash

router = APIRouter(tags=["reports"])

LONGEST = 366  # days


class Hour(BaseModel):
    """One hour of the week, over all the days chosen."""

    weekday: int  # 1 is Monday
    hour: int
    is_open: bool | None  # by the gym's opening hours, or nothing if it has set none
    check_ins: int
    sessions: int
    coaches: int  # who work in this hour, by their hours of today


class Weekday(BaseModel):
    weekday: int
    days: int  # how many of them were chosen
    days_recorded: int  # the same, from the first check-in on


class Bookings(BaseModel):
    booked: int  # all but the cancelled ones
    finished: int
    missed: int
    cancelled: int


class CoachTime(BaseModel):
    id: UUID
    name: str
    is_active: bool
    booked_minutes: int
    working_minutes: int  # their weekly hours of today, less days off


class Movement(BaseModel):
    new: int
    renewed: int
    lost: int
    returned: int


class PlanCount(BaseModel):
    name: str
    sold: int  # memberships added on these days
    members: int  # active members on it now


class ExerciseCount(BaseModel):
    exercise_type: str | None
    check_ins: int


class GymAnalytics(BaseModel):
    start: date
    until: date
    check_ins: int
    recorded_since: date | None  # the gym's first check-in
    hours: list[Hour]
    weekdays: list[Weekday]
    bookings: Bookings
    coaches: list[CoachTime]
    cash_total: int
    cash_by: str  # day, week or month
    cash: list[DayCash]
    movement: Movement
    plans: list[PlanCount]
    exercises: list[ExerciseCount]


ANALYTICS = """
with visits as materialized (
  select checked_in_at at time zone 'Asia/Karachi' as clock, exercise_type
  from check_ins where gym_id = :gym and undone_at is null
    and checked_in_at >= :from and checked_in_at < :to
), booked as materialized (
  select coach_id, status, missed_at, starts_at at time zone 'Asia/Karachi' as clock,
    extract(epoch from ends_at - starts_at) / 60 as minutes
  from sessions where gym_id = :gym and starts_at >= :from and starts_at < :to
), working as materialized (
  select a.coach_id, a.weekday, a.start_time, a.end_time
  from coach_availability a join coaches c on c.gym_id = a.gym_id and c.id = a.coach_id
  where a.gym_id = :gym and c.is_active
), opening as materialized (
  select (o ->> 'day')::int as weekday, (o ->> 'opens')::time as opens, (o ->> 'closes')::time as closes
  from gyms g, jsonb_array_elements(coalesce(g.opening_hours -> 'days', '[]')) o where g.id = :gym
), hours as (
  select d as weekday, h as hour,
    case when exists (select 1 from opening) then exists (select 1 from opening o
      where o.weekday = d and extract(hour from o.opens) <= h
        -- Closing at midnight or later: open until the end of the day.
        and (o.closes <= o.opens or o.closes > make_time(h, 0, 0))) end as is_open,
    (select count(*) from visits v
      where extract(isodow from v.clock) = d and extract(hour from v.clock) = h) as check_ins,
    (select count(*) from booked b where b.status <> 'cancelled'
      and extract(isodow from b.clock) = d and extract(hour from b.clock) = h) as sessions,
    (select count(distinct w.coach_id) from working w where w.weekday = d
      and extract(hour from w.start_time) <= h and w.end_time > make_time(h, 0, 0)) as coaches
  from generate_series(1, 7) d, generate_series(0, 23) h
), coach_time as (
  select c.id, c.display_name as name, c.is_active,
    coalesce((select sum(b.minutes) from booked b
      where b.coach_id = c.id and b.status <> 'cancelled'), 0)::int as booked_minutes,
    coalesce((select sum(extract(epoch from upper(r) - lower(r)) / 60) from unnest(
      coalesce((select range_agg(tstzrange((d + w.start_time) at time zone 'Asia/Karachi',
          (d + w.end_time) at time zone 'Asia/Karachi'))
        from generate_series(cast(:start as timestamp), cast(:until as timestamp), interval '1 day') d
        join working w on w.coach_id = c.id and w.weekday = extract(isodow from d)
        where d::date >= app.local_day(c.created_at)), '{}'::tstzmultirange)
      - coalesce((select range_agg(tstzrange(t.starts_at, t.ends_at)) from coach_time_off t
        where t.gym_id = :gym and t.coach_id = c.id and t.starts_at < :to and t.ends_at > :from),
        '{}'::tstzmultirange)) r), 0)::int as working_minutes
  from coaches c where c.gym_id = :gym
), takings as materialized (
  select date_trunc(:step, received_at at time zone 'Asia/Karachi') as step, sum(amount) as amount
  from payments where gym_id = :gym and voided_at is null and import_batch_id is null
    and received_at >= :from and received_at < :to group by 1
), added as materialized (
  -- One row for each membership, beside the one before and the one after it.
  select ms.plan_id, app.local_day(ms.created_at) as added_on,
    ms.import_batch_id is not null as imported, ms.expires_on + s.grace_days as grace_ends,
    lag(ms.expires_on) over next_ones + s.grace_days as grace_ended,
    lead(app.local_day(ms.created_at)) over next_ones as next_added_on
  from memberships ms join gym_settings s on s.gym_id = ms.gym_id
  where ms.gym_id = :gym and ms.cancelled_at is null
  window next_ones as (partition by ms.member_id order by ms.starts_on)
), sold as (
  select plan_id, case when grace_ended is null then 'new'
    when added_on <= grace_ended then 'renewed' else 'returned' end as kind
  from added where not imported and added_on between :start and :until
), plan_counts as (
  select p.name, (select count(*) from sold where sold.plan_id = p.id) as sold,
    (select count(*) from memberships ms join members m on m.gym_id = ms.gym_id and m.id = ms.member_id
      where ms.gym_id = :gym and ms.plan_id = p.id and ms.cancelled_at is null
        and m.archived_at is null
        and app.today() between ms.starts_on and ms.expires_on) as members
  from plans p where p.gym_id = :gym
)
select
  (select count(*) from visits) as check_ins,
  (select app.local_day(min(checked_in_at)) from check_ins
    where gym_id = :gym and undone_at is null) as recorded_since,
  (select jsonb_agg(to_jsonb(h) order by h.weekday, h.hour) from hours h) as hours,
  (select jsonb_build_object(
      'booked', count(*) filter (where status <> 'cancelled'),
      'finished', count(*) filter (where status = 'completed' and missed_at is null),
      'missed', count(*) filter (where missed_at is not null),
      'cancelled', count(*) filter (where status = 'cancelled')) from booked) as bookings,
  (select coalesce(jsonb_agg(to_jsonb(c) order by c.booked_minutes desc, lower(c.name)), '[]')
    from coach_time c where c.is_active or c.booked_minutes > 0) as coaches,
  (select coalesce(sum(amount), 0) from takings) as cash_total,
  (select jsonb_agg(jsonb_build_object('day', greatest(d::date, cast(:start as date)),
      'amount', coalesce(t.amount, 0)) order by d)
    from generate_series(date_trunc(:step, cast(:start as timestamp)), cast(:until as timestamp),
      cast('1 ' || :step as interval)) d left join takings t on t.step = d) as cash,
  (select jsonb_build_object(
      'new', count(*) filter (where kind = 'new'),
      'renewed', count(*) filter (where kind = 'renewed'),
      'returned', count(*) filter (where kind = 'returned'),
      -- Until the last day of grace is over, they can still renew.
      'lost', (select count(*) from added where grace_ends between :start and :until
        and grace_ends < app.today() and (next_added_on is null or next_added_on > grace_ends)))
    from sold) as movement,
  (select coalesce(jsonb_agg(to_jsonb(p) order by p.members desc, p.sold desc, lower(p.name)), '[]')
    from plan_counts p where p.members > 0 or p.sold > 0) as plans,
  (select coalesce(jsonb_agg(jsonb_build_object('exercise_type', exercise_type, 'check_ins', n)
      order by exercise_type is null, n desc, exercise_type), '[]')
    from (select exercise_type, count(*) as n from visits group by exercise_type) e) as exercises
"""  # noqa: E501


@router.get("/gyms/{slug}/analytics")
def gym_analytics(
    ctx: Owner, start: Annotated[date | None, Query()] = None, until: date | None = None
) -> GymAnalytics:
    """The last 30 days, unless others are chosen."""
    until = until or today()
    start = start or until - timedelta(days=29)
    if start > until or until > today():
        raise AppError(422, "Choose a first day, and a last day that is not after today.")
    chosen = [start + timedelta(days=n) for n in range((until - start).days + 1)]
    if len(chosen) > LONGEST:
        raise AppError(422, "Choose at most one year.")
    step = "day" if len(chosen) <= 31 else "week" if len(chosen) <= 183 else "month"
    row = ctx.one(
        ANALYTICS,
        **{"from": at(start, time()), "to": at(until + timedelta(days=1), time())},
        start=start,
        until=until,
        step=step,
    )
    since = row["recorded_since"]
    recorded = [day for day in chosen if since and day >= since]
    weekdays = [
        Weekday(
            weekday=number,
            days=sum(day.isoweekday() == number for day in chosen),
            days_recorded=sum(day.isoweekday() == number for day in recorded),
        )
        for number in range(1, 8)
    ]
    return GymAnalytics(**row, start=start, until=until, cash_by=step, weekdays=weekdays)
