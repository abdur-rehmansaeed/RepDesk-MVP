"""The gym's "Today" page and the superadmin's analytics."""

from datetime import date, datetime, time, timedelta
from uuid import UUID

from fastapi import APIRouter
from pydantic import BaseModel

from app.core.permissions import Desk, Superadmin
from app.core.values import at, today
from app.modules.whatsapp import meta

router = APIRouter(tags=["reports"])


class DayCash(BaseModel):
    day: date
    amount: int


class Money(BaseModel):
    cash_today: int
    cash_month: int
    outstanding: int
    archived_owed: int  # by members who were archived, not part of outstanding
    cash_days: list[DayCash]  # the last 14 days, today included


class Person(BaseModel):
    id: UUID
    full_name: str
    phone: str | None
    status: str
    plan_name: str | None
    expires_on: date | None
    frozen_until: date | None
    balance: int
    can_message: bool


class Dashboard(BaseModel):
    active: int  # expiring and frozen members too: their membership is running
    expiring: int
    grace: int
    expired: int
    owing: int
    money: Money | None  # the owner only
    signups: int
    sessions_today: int
    failed_messages: int
    connection: str
    practice: bool
    renewals_due: list[Person]
    overdue: list[Person]


class GymAnalytics(BaseModel):
    gym_id: UUID
    name: str
    status: str
    members: int
    active_members: int
    connection: str
    quality_rating: str | None
    conversations: int
    sent: int
    free_replies: int
    failed: int
    waiting: int
    ai_tokens: int


class Analytics(BaseModel):
    since: datetime
    gyms: list[GymAnalytics]


# Uses the same view and conditions as the lists each number opens, so they always match.
DASHBOARD = """
with people as materialized (
  select * from member_overview where gym_id = :gym and status <> 'archived'
), cash as (
  select coalesce(sum(amount), 0) as month,
    coalesce(sum(amount) filter (where received_at >= :day), 0) as today
  from payments where gym_id = :gym and :owner and voided_at is null and import_batch_id is null
    and received_at >= :month
)
select
  count(*) filter (where status in ('active', 'expiring', 'frozen')) as active,
  count(*) filter (where status = 'expiring') as expiring,
  count(*) filter (where status = 'grace') as grace,
  count(*) filter (where status = 'expired') as expired,
  count(*) filter (where balance > 0) as owing,
  coalesce(sum(balance), 0) as outstanding,
  (select coalesce(sum(balance), 0) from member_overview
    where gym_id = :gym and status = 'archived' and :owner) as archived_owed,
  (select today from cash) as cash_today,
  (select month from cash) as cash_month,
  (select coalesce(jsonb_agg(jsonb_build_object('day', d::date, 'amount', coalesce((
      select sum(amount) from payments where gym_id = :gym and voided_at is null
        and import_batch_id is null and received_at >= d at time zone 'Asia/Karachi'
        and received_at < (d + interval '1 day') at time zone 'Asia/Karachi'), 0))
      order by d), '[]')
    from generate_series(cast(:first_day as timestamp), cast(:first_day as timestamp)
      + interval '13 days', interval '1 day') d where :owner) as cash_days,
  (select count(*) from signup_requests where gym_id = :gym and status = 'pending'
    and expires_at > now()) as signups,
  (select count(*) from sessions where gym_id = :gym and status <> 'cancelled'
    and starts_at >= :day and starts_at < :day + interval '1 day') as sessions_today,
  (select count(*) from outbox where gym_id = :gym and status = 'failed'
    and purpose <> 'test') as failed_messages,
  app.whatsapp_status(:gym) as connection,
  (select coalesce(jsonb_agg(to_jsonb(x)), '[]') from (select * from people
    where status in ('expiring', 'grace') order by expires_on, id limit 5) x) as renewals_due,
  (select coalesce(jsonb_agg(to_jsonb(x)), '[]') from (select * from people
    where overdue > 0 order by overdue desc, id limit 5) x) as overdue
from people
"""


@router.get("/gyms/{slug}/dashboard")
def dashboard(ctx: Desk) -> Dashboard:
    is_owner = ctx.role == "owner"
    row = ctx.one(
        DASHBOARD,
        owner=is_owner,
        day=at(today(), time()),
        first_day=today() - timedelta(days=13),
        month=at(today().replace(day=1), time()),
    )
    return Dashboard(**row, money=Money(**row) if is_owner else None, practice=meta.practising())


@router.get("/admin/analytics")
def analytics(ctx: Superadmin) -> Analytics:
    """This month so far, for every gym."""
    since = at(today().replace(day=1), time())
    return Analytics(
        since=since, gyms=ctx.all("select * from app.platform_analytics(:since)", since=since)
    )
