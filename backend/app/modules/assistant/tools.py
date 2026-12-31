"""The fixed questions the assistant may ask the database. All of them only read.

They run as the signed-in person, so the database refuses anything that person may not see. Tools
for members take no member id: they always mean the person asking.
"""

from collections.abc import Callable
from datetime import date, time, timedelta
from functools import partial
from typing import Annotated, Any, Literal
from uuid import UUID

from fastapi.encoders import jsonable_encoder
from pydantic import BaseModel, Field, ValidationError

from app.core.errors import AppError
from app.core.tenancy import Context
from app.core.values import TZ, at, today
from app.modules.assistant import ai, knowledge
from app.modules.booking.router import list_bookings, list_sessions
from app.modules.fees.router import cash_day
from app.modules.members import service as members
from app.modules.reports.router import dashboard

WEEKDAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]


class Nothing(BaseModel):
    pass


class Question(BaseModel):
    question: Annotated[str, Field(max_length=300, description="What to look for, in English")]


class Members(BaseModel):
    status: Literal[
        "all", "active", "expiring", "grace", "expired", "overdue", "owing", "frozen", "upcoming",
        "none",
    ] = Field(
        "all",
        description="active: running, also when expiring or frozen. expiring: ends"
        " within 7 days. grace: just expired, still allowed in. overdue: fees past"
        " their due date. owing: any unpaid fees. none: no plan yet.",
    )  # fmt: skip
    search: Annotated[str, Field(max_length=100, description="Part of a name or phone")] = ""


class OneMember(BaseModel):
    member_id: UUID = Field(description="The id from list_members")


class Days(BaseModel):
    first_day: date
    last_day: date


def clean(rows: list[dict], *keys: str) -> list[dict]:
    return [{key: row[key] for key in keys} for row in rows]


def account(profile: dict) -> dict:
    """The parts of a member's profile worth talking about."""
    keys = ("full_name", "phone", "joined_on", "status", "plan_name", "starts_on", "expires_on")
    owed = [c for c in profile["charges"] if not c["voided_at"]]
    return {key: profile[key] for key in keys} | {
        "frozen_until": profile["frozen_until"],
        "total_due_rupees": profile["balance"],
        "overdue_rupees": profile["overdue"],
        "charges": owed[:10],
        "payments": profile["payments"][:10],
        "memberships": profile["memberships"][:5],
    }


def search_gym_info(ctx: Context, vector: list[float]) -> Any:
    return knowledge.search(ctx, ctx.gym_id, vector) or "The gym has not added any information."


def plans(ctx: Context, args: Nothing) -> Any:
    return ctx.all(
        "select name, fee as fee_rupees, admission_fee as admission_fee_rupees, duration_value,"
        " duration_unit, includes_pt as includes_personal_training from plans"
        " where gym_id = :gym and archived_at is null order by fee"
    )


def coaches(ctx: Context, args: Nothing) -> Any:
    rows = ctx.all(
        "select c.display_name as name, c.coach_type, c.session_minutes,"
        " c.monthly_pt_fee as personal_training_fee_rupees_a_month,"
        " (select coalesce(jsonb_agg(jsonb_build_array(w.weekday, w.start_time, w.end_time)"
        "   order by w.weekday, w.start_time), '[]') from coach_availability w"
        "   where w.gym_id = c.gym_id and w.coach_id = c.id) as hours"
        " from coaches c where c.gym_id = :gym and c.is_active order by c.display_name"
    )
    for row in rows:
        row["hours"] = [f"{WEEKDAYS[d - 1]} {a[:5]}-{b[:5]}" for d, a, b in row["hours"]]
    return rows


def sessions_between(ctx: Context, first: date, last: date) -> dict:
    count = min(max((last - first).days + 1, 1), 31)
    rows = list_sessions(ctx, first, count)
    shown = [
        {
            "starts": f"{row['starts_at'].astimezone(TZ):%A %d %b %Y, %H:%M}",
            "coach": row["coach_name"],
            "member": row["member_name"],
            "status": row["status"],
        }
        for row in rows[:40]
    ]
    return {"total": len(rows), "sessions": shown}


# ---------- Members ----------


def my_account(ctx: Context, args: Nothing) -> Any:
    return account(members.profile(ctx, ctx.member_id))


def my_sessions(ctx: Context, args: Nothing) -> Any:
    keys = ("coach_name", "weekdays", "start_time", "starts_on", "ends_on")
    found = sessions_between(ctx, today(), today() + timedelta(days=30))
    return found | {"bookings": clean(list_bookings(ctx), *keys)}


# ---------- Owners ----------


def gym_numbers(ctx: Context, args: Nothing) -> Any:
    left_out = {"renewals_due", "overdue", "practice"}
    return dashboard(ctx).model_dump(exclude=left_out)


def list_members(ctx: Context, args: Members) -> Any:
    found = members.find(ctx, args.search.strip(), args.status, 1)
    keys = ("id", "full_name", "phone", "status", "plan_name", "expires_on", "balance", "overdue")
    return {"total": found["total"], "first_50": clean(found["items"], *keys)}


def member_details(ctx: Context, args: OneMember) -> Any:
    return account(members.profile(ctx, args.member_id))


def cash(ctx: Context, args: Days) -> Any:
    found = cash_day(ctx, args.first_day, args.last_day).model_dump()
    keys = ("receipt_no", "member_name", "amount", "received_at", "staff_name", "voided_at")
    return found | {"payments": clean(found["payments"][:30], *keys)}


def gym_sessions(ctx: Context, args: Days) -> Any:
    return sessions_between(ctx, args.first_day, args.last_day)


def new_members(ctx: Context, args: Days) -> Any:
    rows = ctx.all(
        "select full_name, joined_on, plan_name from member_overview where gym_id = :gym"
        " and status <> 'archived' and joined_on between :first_day and :last_day"
        " order by joined_on desc",
        **args.model_dump(),
    )
    waiting = ctx.all(
        "select full_name, phone, created_at from signup_requests where gym_id = :gym"
        " and status = 'pending' and expires_at > :now order by created_at",
        now=at(today(), time()),
    )
    return {"joined": len(rows), "first_30": rows[:30], "signup_requests_waiting": waiting[:20]}


Tool = tuple[Callable[[Context, Any], Any], type[BaseModel], str]

SHARED: list[Tool] = [
    (
        search_gym_info,
        Question,
        "Searches the gym's own documents: rules, timings, facilities, policies, offers.",
    ),
    (plans, Nothing, "Membership plans with prices and lengths."),
    (coaches, Nothing, "Coaches with working hours and personal training fees."),
]
FOR: dict[str, list[Tool]] = {
    "member": [
        *SHARED,
        (my_account, Nothing, "The member's own plan, expiry, dues and payments."),
        (my_sessions, Nothing, "The member's own coming sessions and bookings."),
    ],
    "owner": [
        *SHARED,
        (gym_numbers, Nothing, "Today's totals: members by status, cash, dues, sessions."),
        (list_members, Members, "Members by status or name, with expiry dates and dues."),
        (member_details, OneMember, "One member's plan, dues and payments."),
        (cash, Days, "Cash received from one day to another (up to 31 days), and by staff."),
        (gym_sessions, Days, "Training sessions between two days (up to 31 days)."),
        (new_members, Days, "Members who joined between two days, and waiting signup requests."),
    ],
}


def declared(role: str) -> list[ai.Tool]:
    return [ai.Tool(f.__name__, about, args.model_json_schema()) for f, args, about in FOR[role]]


def prepare(role: str, call: ai.Call, until: float) -> Callable[[Context], Any]:
    """Everything a tool needs before the database: its values, and for a search the AI's reading of
    the question. So no database connection waits for the AI."""
    for function, kind, _ in FOR[role]:
        if function.__name__ == call.name:
            try:
                args = kind.model_validate(call.args)
            except ValidationError as error:
                problem = str(error.errors(include_url=False, include_context=False))[:500]
                return partial(refuse, problem)
            if function is search_gym_info:
                args = ai.embedding_model().question(args.question, until)
            return partial(run, function, args)
    return partial(refuse, "There is no such tool.")


def refuse(problem: str, ctx: Context) -> dict:
    """Problems are told to the model, which can then correct itself."""
    return {"error": problem}


def run(function: Callable, args: Any, ctx: Context) -> dict:
    try:
        return {"result": jsonable_encoder(function(ctx, args))}
    except AppError as error:
        return {"error": error.message}
