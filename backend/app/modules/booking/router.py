"""Booking personal trainers: a fixed slot for up to a month, confirmed at once when it is free."""

import calendar
from datetime import date, datetime, time, timedelta
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Query
from pydantic import BaseModel, Field, StringConstraints

from app.core.errors import AppError
from app.core.permissions import Anyone, Coach, Desk, Trainers
from app.core.tenancy import Context
from app.core.values import at, now, today
from app.modules.coaches.router import SESSIONS, Hours, Session, find_coach

router = APIRouter(prefix="/gyms/{slug}", tags=["booking"])

Weekday = Annotated[int, Field(ge=1, le=7)]


class Slot(BaseModel):
    coach_id: UUID
    member_id: UUID | None = None  # members always book for themselves
    weekdays: Annotated[set[Weekday], Field(min_length=1)]
    start_time: time
    starts_on: date
    ends_on: date


class NewBooking(Slot):
    key: UUID
    skip: set[date] = set()  # days with a clash that the user agreed to leave out


class Day(BaseModel):
    date: date
    problem: str | None


class Check(BaseModel):
    days: list[Day]
    minutes: int


class BookableCoach(BaseModel):
    id: UUID
    display_name: str
    monthly_pt_fee: int
    session_minutes: int
    hours: list[Hours]
    approved_from: date | None = None  # one entry per approved month; empty if training is included
    approved_until: date | None = None


class Options(BaseModel):
    refusal: str | None  # why this member cannot book at all right now
    last_day: date | None
    separate_fee: bool
    cutoff_minutes: int
    coaches: list[BookableCoach]


class Series(BaseModel):
    id: UUID
    coach_name: str
    member_id: UUID
    member_name: str
    weekdays: list[int]
    start_time: time
    starts_on: date
    ends_on: date
    first_session: datetime | None  # starts_on need not be one of the chosen weekdays


Note = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]


class NewTime(BaseModel):
    starts_at: datetime
    note: Note | None = None


class Rescheduled(BaseModel):
    applied: bool  # false while the other side still has to accept


class Answer(BaseModel):
    answer: Literal["accept", "decline", "withdraw"]


class Cancellation(BaseModel):
    note: Note | None = None
    owed: int | None = None  # the replacements shown on screen before confirming


class CancelPreview(BaseModel):
    sessions: int
    stay: int  # too close to their start for this person to cancel
    owed: int
    last_day: date | None  # until when a replacement can be used
    cutoff_minutes: int


class Clash(BaseModel):
    id: UUID
    starts_at: datetime
    problem: str


class CoachChange(BaseModel):
    moving: int
    clashes: list[Clash]  # cancelled if the owner goes on
    owed: int


class NewCoach(BaseModel):
    from_coach: UUID
    to_coach: UUID
    cancel: set[UUID] = set()
    owed: int = 0


class Trained(BaseModel):
    coach_id: UUID
    coach_name: str
    member_id: UUID
    member_name: str
    sessions: int


class Client(BaseModel):
    id: UUID
    full_name: str
    phone: str | None
    can_book: bool


def settings_of(ctx: Context) -> dict:
    return ctx.one("select * from gym_settings where gym_id = :gym")


def state_of(ctx: Context, member_id: UUID | None) -> dict:
    """The member being booked, if this person may book them."""
    member_id = ctx.member_id if ctx.role == "member" else member_id
    state = member_id and ctx.value("select app.booking_state(:id)", id=member_id)
    if not state:
        raise AppError(404, "This member was not found.")
    for name in ("starts_on", "expires_on", "last_day"):
        state[name] = state[name] and date.fromisoformat(state[name])
    return state


def refusal(ctx: Context, state: dict, settings: dict) -> str | None:
    if state["status"] in ("none", "archived"):
        return "There is no membership yet. Please visit the gym desk."
    if state["status"] == "expired":
        ended = f"{state['expires_on']:%d %b %Y}"
        return f"The membership expired on {ended}. Please renew at the desk first."
    if state["status"] == "frozen":
        return "The membership is frozen. End the freeze at the desk first."
    if state["overdue"] and ctx.role == "coach":  # coaches do not see fees
        return "This member cannot book right now. Please ask at the desk."
    if state["overdue"]:
        return "There are overdue fees. Please pay at the desk before booking."
    if settings["pt_fee_mode"] == "included" and not state["includes_pt"]:
        return "This plan does not include personal training. Please ask at the desk."
    return None


def working_coach(ctx: Context, coach_id: UUID) -> dict:
    coach = find_coach(ctx, coach_id)
    if not coach["is_active"] or coach["coach_type"] == "general":
        raise AppError(409, "This coach does not take personal training bookings.")
    return coach


def joined(hours: list[dict]) -> list[dict]:
    """Hours that touch, such as 9 to 12 and 12 to 3, count as one."""
    blocks: list[dict] = []
    for row in sorted(hours, key=lambda h: (h["weekday"], h["start_time"])):
        last = blocks[-1] if blocks else None
        if last and (last["weekday"], last["end_time"]) == (row["weekday"], row["start_time"]):
            last["end_time"] = row["end_time"]
        else:
            blocks.append(dict(row))
    return blocks


def problems(
    ctx: Context,
    coach: dict,
    member_id: UUID | None,
    starts: list[datetime],
    minutes: int,
    moving: UUID | None = None,
) -> list[str | None]:
    """For each start time, why it cannot be booked, or None."""
    length = timedelta(minutes=minutes)
    params = {"coach": coach["id"], "low": min(starts), "high": max(starts) + length}
    hours = joined(
        ctx.all(
            "select weekday, start_time, end_time from coach_availability"
            " where gym_id = :gym and coach_id = :coach",
            coach=coach["id"],
        )
    )
    # Frozen days, and days between two memberships.
    closed = {
        row["day"]: row["problem"]
        for row in ctx.all(
            "select * from app.member_day_problems(:member, cast(:days as date[]))",
            member=member_id,
            days=sorted({start.date() for start in starts}),
        )
    }
    time_off = ctx.all(
        "select starts_at, ends_at from coach_time_off where gym_id = :gym and coach_id = :coach"
        " and starts_at < :high and ends_at > :low",
        **params,
    )
    busy = ctx.all(
        "select * from app.busy_times(:coach, :member, :low, :high, :moving)",
        member=member_id,
        moving=moving,
        **params,
    )

    def problem(start: datetime) -> str | None:
        end = start + length
        if start <= now():
            return "This time has passed"
        if start.date() in closed:
            return closed[start.date()]
        if not any(
            h["weekday"] == start.isoweekday()
            and at(start.date(), h["start_time"]) <= start
            and end <= at(start.date(), h["end_time"])
            for h in hours
        ):
            return "The coach does not work at this time"
        if any(off["starts_at"] < end and off["ends_at"] > start for off in time_off):
            return "The coach has the day off"
        taken = [b["who"] for b in busy if b["starts_at"] < end and b["ends_at"] > start]
        if "coach" in taken:
            return "The coach is already booked"
        return "The member already has a session then" if taken else None

    return [problem(start) for start in starts]


def one_month_after(day: date) -> date:
    year, month = (day.year, day.month + 1) if day.month < 12 else (day.year + 1, 1)
    return date(year, month, min(day.day, calendar.monthrange(year, month)[1]))


def approved_months(ctx: Context, member_id: UUID) -> list[dict]:
    """Paid months the owner approved for this member and that are not over."""
    return ctx.all(
        "select coach_id, starts_on, ends_on from app.training_list()"
        " where member_id = :id and status = 'approved' and ends_on >= app.today()"
        " order by coach_name, starts_on",
        id=member_id,
    )


def check_approval(ctx: Context, coach: dict, member_id: UUID, body: Slot) -> None:
    months = [m for m in approved_months(ctx, member_id) if m["coach_id"] == coach["id"]]
    if any(m["starts_on"] <= body.starts_on and body.ends_on <= m["ends_on"] for m in months):
        return
    name = coach["display_name"]
    if not months:
        raise AppError(409, f"Training with {name} needs payment and the owner's approval first.")
    spans = " and ".join(f"{m['starts_on']:%d %b %Y} to {m['ends_on']:%d %b %Y}" for m in months)
    raise AppError(409, f"Training with {name} is approved for {spans}. Choose days inside it.")


def check_slot(ctx: Context, body: Slot) -> tuple[dict, dict, dict, list[Day]]:
    coach = working_coach(ctx, body.coach_id)
    settings = settings_of(ctx)
    state = state_of(ctx, body.member_id)
    reason = refusal(ctx, state, settings)
    if reason:
        raise AppError(409, reason)
    if not today() <= body.starts_on <= body.ends_on:
        raise AppError(422, "Choose a start date from today on, and an end date after it.")
    if body.ends_on > one_month_after(body.starts_on):
        raise AppError(422, "A booking can last one month at most.")
    if body.ends_on > state["last_day"]:
        last = f"{state['last_day']:%d %b %Y}"
        raise AppError(409, f"The membership covers bookings until {last}. Renew it first.")
    if body.starts_on < state["starts_on"]:
        first = f"{state['starts_on']:%d %b %Y}"
        raise AppError(409, f"The membership starts on {first}.")
    if settings["pt_fee_mode"] == "separate":
        check_approval(ctx, coach, state["id"], body)
    span = (body.ends_on - body.starts_on).days + 1
    dates = [body.starts_on + timedelta(days=n) for n in range(span)]
    dates = [day for day in dates if day.isoweekday() in body.weekdays]
    if not dates:
        raise AppError(422, "None of the chosen weekdays fall between these dates.")
    starts = [at(day, body.start_time) for day in dates]
    found = problems(ctx, coach, state["id"], starts, coach["session_minutes"])
    days = [Day(date=day, problem=why) for day, why in zip(dates, found, strict=True)]
    return coach, settings, state, days


@router.get("/booking/options")
def booking_options(ctx: Anyone, member_id: UUID | None = None) -> Options:
    settings, state = settings_of(ctx), state_of(ctx, member_id)
    coaches = ctx.all(
        "select c.*, (select coalesce(jsonb_agg(jsonb_build_object('weekday', w.weekday,"
        "   'start_time', w.start_time, 'end_time', w.end_time)"
        "   order by w.weekday, w.start_time), '[]') from coach_availability w"
        "   where w.gym_id = c.gym_id and w.coach_id = c.id) as hours"
        " from coaches c where c.gym_id = :gym and c.is_active and c.coach_type <> 'general'"
        " and (cast(:own as uuid) is null or c.id = :own) order by c.display_name",
        own=ctx.coach_id if ctx.role == "coach" else None,
    )
    separate = settings["pt_fee_mode"] == "separate"
    if separate:
        found = {coach["id"]: coach for coach in coaches}
        coaches = [
            found[m["coach_id"]] | {"approved_from": m["starts_on"], "approved_until": m["ends_on"]}
            for m in approved_months(ctx, state["id"])
            if m["coach_id"] in found
        ]
    return Options(
        refusal=refusal(ctx, state, settings),
        last_day=state["last_day"],
        separate_fee=separate,
        cutoff_minutes=settings["booking_cutoff_minutes"],
        coaches=coaches,
    )


@router.post("/booking/check")
def check_booking(ctx: Anyone, body: Slot) -> Check:
    """Every date of the booking, and what stands in its way. Saves nothing."""
    coach, _, _, days = check_slot(ctx, body)
    return Check(days=days, minutes=coach["session_minutes"])


@router.post("/booking", status_code=201)
def book(ctx: Anyone, body: NewBooking) -> dict[str, UUID]:
    """Books every date or none. The database refuses a slot that someone else takes meanwhile."""
    if ctx.value("select 1 from booking_series where gym_id = :gym and id = :key", key=body.key):
        return {"id": body.key}
    coach, settings, state, days = check_slot(ctx, body)
    clashes = [day for day in days if day.problem and day.date not in body.skip]
    if clashes:
        first = f"{clashes[0].problem} on {clashes[0].date:%d %b}."
        raise AppError(409, first, code="clash")
    days = [day for day in days if not day.problem and day.date not in body.skip]
    if not days:
        raise AppError(409, "No free days are left in this booking.")
    ctx.run(
        "insert into booking_series (id, gym_id, branch_id, coach_id, member_id, weekdays,"
        " start_time, session_minutes, starts_on, ends_on, fee_mode)"
        " values (:key, :gym, :branch, :coach, :member, :weekdays, :start_time, :minutes,"
        " :starts_on, :ends_on, :fee_mode)",
        key=body.key,
        branch=coach["branch_id"],
        coach=coach["id"],
        member=state["id"],
        weekdays=sorted(body.weekdays),
        start_time=body.start_time,
        minutes=coach["session_minutes"],
        starts_on=body.starts_on,
        ends_on=body.ends_on,
        fee_mode=settings["pt_fee_mode"],
    )
    ctx.run(
        "insert into sessions"
        " (gym_id, branch_id, coach_id, member_id, series_id, starts_at, ends_at)"
        " select :gym, :branch, :coach, :member, :key, s, s + :minutes * interval '1 minute'"
        " from unnest(cast(:starts as timestamptz[])) s",
        branch=coach["branch_id"],
        coach=coach["id"],
        member=state["id"],
        key=body.key,
        minutes=coach["session_minutes"],
        starts=[at(day.date, body.start_time) for day in days],
    )
    ctx.audit("booking_made", "booking", body.key, sessions=len(days))
    return {"id": body.key}


@router.get("/bookings")
def list_bookings(ctx: Anyone) -> list[Series]:
    """Running bookings. Coaches and members see only their own."""
    return ctx.all(
        "select b.*, c.display_name as coach_name, m.full_name as member_name,"
        " (select min(s.starts_at) from sessions s where s.gym_id = b.gym_id"
        "   and s.series_id = b.id and s.status <> 'cancelled') as first_session"
        " from booking_series b join coaches c on c.gym_id = b.gym_id and c.id = b.coach_id"
        " join members m on m.gym_id = b.gym_id and m.id = b.member_id"
        " where b.gym_id = :gym and b.status = 'active' and b.ends_on >= app.today()"
        " order by b.starts_on, b.start_time"
    )


@router.get("/sessions")
def list_sessions(
    ctx: Anyone,
    start: date,
    days: Annotated[int, Query(ge=1, le=31)] = 7,
    coach_id: UUID | None = None,
    show: Literal["booked", "history", "all"] = "booked",
) -> list[Session]:
    """The calendar. Coaches see their own clients and members see their own sessions.

    "history" adds the sessions someone cancelled, with their notes and replacements.
    """
    rows = ctx.all(
        f"{SESSIONS} and s.starts_at >= :low and s.starts_at < :high"
        " and (cast(:coach as uuid) is null or s.coach_id = :coach)"
        " and (s.status <> 'cancelled' or :show = 'all'"
        "   or (:show = 'history' and s.replacement is not null))"
        " order by s.starts_at, c.display_name",
        low=at(start, time()),
        high=at(start + timedelta(days=days), time()),
        coach=coach_id,
        show=show,
    )
    return with_changes(ctx, rows)


def with_changes(ctx: Context, rows: list[dict]) -> list[dict]:
    history = ctx.all(
        "select * from app.session_history(cast(:ids as uuid[]))", ids=[row["id"] for row in rows]
    )
    return [
        row | {"changes": [change for change in history if change["session_id"] == row["id"]]}
        for row in rows
    ]


@router.get("/sessions/open")
def list_open(ctx: Anyone) -> list[Session]:
    """Sessions with an unanswered request, or with a replacement that is still owed."""
    rows = ctx.all(f"{SESSIONS} and s.id in (select app.open_sessions()) order by s.starts_at")
    return with_changes(ctx, rows)


@router.get("/clients")
def list_clients(ctx: Coach) -> list[Client]:
    """The members this coach trains, has trained or is approved to train."""
    return ctx.all(
        "select id, full_name, phone, (select pt_fee_mode from gym_settings where gym_id = :gym)"
        "   = 'included' or id in (select member_id from app.training_list()"
        "   where status = 'approved' and ends_on >= app.today()) as can_book"
        " from members where gym_id = :gym and archived_at is null order by lower(full_name)"
    )


def cancel(ctx: Context, body: Cancellation | None, **target: UUID) -> dict:
    """The database checks who may cancel until when, and works out the replacements."""
    target = {"session": None, "series": None} | target
    note, promised = (body.note, body.owed) if body else (None, None)
    done = ctx.value("select app.cancel_sessions(:session, :series, :note)", note=note, **target)
    if promised is not None and done["owed"] < promised:
        raise AppError(409, "A free time was just taken, so fewer replacements fit. Check again.")
    return done


def preview(ctx: Context, **target: UUID) -> CancelPreview:
    target = {"session": None, "series": None} | target
    found = ctx.value("select app.cancel_preview(:session, :series)", **target)
    return CancelPreview(cutoff_minutes=settings_of(ctx)["booking_cutoff_minutes"], **found)


@router.get("/sessions/{session_id}/cancel")
def preview_session(ctx: Anyone, session_id: UUID) -> CancelPreview:
    """What cancelling would do, shown before it is confirmed. Saves nothing."""
    ctx.one("select id from sessions where gym_id = :gym and id = :id", id=session_id)
    return preview(ctx, session=session_id)


@router.post("/sessions/{session_id}/cancel", status_code=204)
def cancel_session(ctx: Anyone, session_id: UUID, body: Cancellation | None = None) -> None:
    ctx.one("select id from sessions where gym_id = :gym and id = :id", id=session_id)
    done = cancel(ctx, body, session=session_id)
    ctx.audit("session_cancelled", "session", session_id, owed=done["owed"])


@router.post("/sessions/{session_id}/conducted", status_code=204)
def mark_conducted(ctx: Trainers, session_id: UUID) -> None:
    """The coach confirms that their session took place. The database checks that it has ended."""
    mark(ctx, session_id, "conducted")


@router.post("/sessions/{session_id}/missed", status_code=204)
def mark_missed(ctx: Trainers, session_id: UUID) -> None:
    """The coach says that their session did not take place. It can then be rescheduled once."""
    mark(ctx, session_id, "missed")


def mark(ctx: Context, session_id: UUID, kind: Literal["conducted", "missed"]) -> None:
    session = ctx.one(
        "select conducted_at, missed_at, coach_id = app.own_coach_profile() as own"
        " from sessions where gym_id = :gym and id = :id",
        id=session_id,
    )
    if not session["own"]:
        raise AppError(403, "Only the coach of this session can mark it.")
    if session[f"{kind}_at"]:
        return  # a second tap
    if session["conducted_at"] or session["missed_at"]:
        other = "missed" if session["missed_at"] else "conducted"
        raise AppError(409, f"This session is already marked as {other}.")
    if not ctx.value(f"select app.mark_{kind}(:id)", id=session_id):
        raise AppError(409, f"Only a session that has ended can be marked as {kind}.")
    ctx.audit(f"session_{kind}", "session", session_id)


def check_time(ctx: Context, session: dict, starts_at: datetime) -> datetime:
    """Working hours, days off and clashes. The database checks the rest."""
    if not starts_at.tzinfo:
        raise AppError(422, "Times need a time zone.")
    booked = session["status"] == "booked"
    # A missed session can stay with the old coach after the member moved to another one.
    coach_id = (
        session["coach_id"]
        if booked
        else ctx.value(
            "select coalesce((select coach_id from app.training_list() where id = :request),"
            " (select coach_id from booking_series where gym_id = :gym and id = :series),"
            " (select coach_id from trainer_assignments where gym_id = :gym and id = :slot),"
            " :coach)",
            request=session["training_request_id"],
            series=session["series_id"],
            slot=session["assignment_id"],
            coach=session["coach_id"],
        )
    )
    coach = find_coach(ctx, coach_id)
    if not coach["is_active"]:
        raise AppError(409, "This coach is not working.")
    start = starts_at.astimezone(now().tzinfo)
    minutes = int((session["ends_at"] - session["starts_at"]).total_seconds() // 60)
    moving = session["id"] if booked else None
    [problem] = problems(ctx, coach, session["member_id"], [start], minutes, moving)
    if problem:
        raise AppError(409, f"{problem}.")
    return start


@router.post("/sessions/{session_id}/reschedule")
def reschedule_session(ctx: Anyone, session_id: UUID, body: NewTime) -> Rescheduled:
    """The desk changes the time at once. A coach or member asks, and the other one must accept."""
    session = ctx.one("select * from sessions where gym_id = :gym and id = :id", id=session_id)
    start = check_time(ctx, session, body.starts_at)
    applied = ctx.value(
        "select app.reschedule_session(:id, :start, :note)",
        id=session_id,
        start=start,
        note=body.note,
    )
    action = "session_rescheduled" if applied else "reschedule_requested"
    ctx.audit(action, "session", session_id)
    return Rescheduled(applied=applied)


@router.post("/session-requests/{request_id}", status_code=204)
def answer_request(ctx: Anyone, request_id: UUID, body: Answer) -> None:
    """Accept, decline or withdraw. The old time stands until the new one is accepted."""
    change = ctx.first(
        "select * from app.session_history(array(select app.open_sessions())) where id = :id",
        id=request_id,
    )
    if change and change["can_answer"] and body.answer == "accept":
        session = ctx.one(
            "select * from sessions where gym_id = :gym and id = :id", id=change["session_id"]
        )
        check_time(ctx, session, change["new_starts_at"])
    ctx.run("select app.answer_request(:id, :answer)", id=request_id, answer=body.answer)
    ctx.audit(f"reschedule_{body.answer}", "session_change", request_id)


@router.get("/bookings/{series_id}/cancel")
def preview_booking(ctx: Anyone, series_id: UUID) -> CancelPreview:
    ctx.one("select id from booking_series where gym_id = :gym and id = :id", id=series_id)
    return preview(ctx, series=series_id)


@router.post("/bookings/{series_id}/cancel")
def cancel_booking(
    ctx: Anyone, series_id: UUID, body: Cancellation | None = None
) -> dict[str, bool | None]:
    """Cancels what is left of it.

    For bookings made before training needed approval, it says whether the fee was cancelled too,
    but not to a coach. Later ones have no fee of their own: it belongs to the approved month.
    """
    series = ctx.one(
        "select training_request_id from booking_series where gym_id = :gym and id = :id"
        " and status = 'active'",
        id=series_id,
    )
    done = cancel(ctx, body, series=series_id)
    fee_cancelled = None
    if not series["training_request_id"]:
        fee_cancelled = ctx.value("select app.cancel_pt_charge(:id)", id=series_id)
    ctx.audit("booking_cancelled", "booking", series_id, fee_cancelled=fee_cancelled, **done)
    return {"fee_cancelled": None if ctx.role == "coach" else fee_cancelled}


@router.get("/coaches/left")
def list_left(ctx: Desk, coach_id: UUID | None = None) -> list[Trained]:
    """Members who still train with a coach who is not working. With an id: with that coach."""
    return ctx.all(
        "with trained as ("
        "  select coach_id, member_id, id as session_id from sessions"
        "    where gym_id = :gym and status = 'booked' and starts_at > now()"
        "  union all select coach_id, member_id, null from trainer_assignments"
        "    where gym_id = :gym and (ends_on is null or ends_on >= app.today())"
        "  union all select coach_id, member_id, null from app.training_list()"
        "    where status = 'approved' and ends_on >= app.today())"
        " select c.id as coach_id, c.display_name as coach_name, m.id as member_id,"
        "  m.full_name as member_name, count(t.session_id) as sessions"
        " from trained t join coaches c on c.gym_id = :gym and c.id = t.coach_id"
        " join members m on m.gym_id = :gym and m.id = t.member_id and m.archived_at is null"
        " where case when cast(:coach as uuid) is null then not c.is_active else c.id = :coach end"
        " group by c.id, m.id, c.display_name, m.full_name order by 2, lower(m.full_name)",
        coach=coach_id,
    )


def coach_change(ctx: Context, member_id: UUID, from_coach: UUID, to_coach: UUID) -> CoachChange:
    if ctx.role != "owner" and find_coach(ctx, from_coach)["is_active"]:
        raise AppError(403, "Only the owner can change a coach who is working.")
    ctx.one("select id from members where gym_id = :gym and id = :id", id=member_id)
    coach = find_coach(ctx, to_coach)
    if not coach["is_active"] or from_coach == to_coach:
        raise AppError(409, "Choose another coach who is working.")
    coming = ctx.all(
        "select id, starts_at, extract(epoch from ends_at - starts_at)::integer / 60 as minutes"
        " from sessions where gym_id = :gym and member_id = :member and coach_id = :coach"
        " and status = 'booked' and starts_at > now() order by starts_at",
        member=member_id,
        coach=from_coach,
    )
    clashes = []
    for minutes in {session["minutes"] for session in coming}:
        same = [session for session in coming if session["minutes"] == minutes]
        starts = [session["starts_at"].astimezone(now().tzinfo) for session in same]
        # The times stay the same, so only the new coach's calendar matters.
        found = problems(ctx, coach, None, starts, minutes)
        clashes += [s | {"problem": why} for s, why in zip(same, found, strict=True) if why]
    clashes.sort(key=lambda session: session["starts_at"])
    owed = ctx.value(
        "select app.replacements_with(:coach, cast(:ids as uuid[]))",
        coach=to_coach,
        ids=[session["id"] for session in clashes],
    )
    return CoachChange(moving=len(coming) - len(clashes), clashes=clashes, owed=owed or 0)


@router.get("/members/{member_id}/coach")
def preview_coach(ctx: Desk, member_id: UUID, from_coach: UUID, to_coach: UUID) -> CoachChange:
    """What moves to the new coach, and the sessions that cannot. Saves nothing."""
    return coach_change(ctx, member_id, from_coach, to_coach)


@router.post("/members/{member_id}/coach", status_code=204)
def change_coach(ctx: Desk, member_id: UUID, body: NewCoach) -> None:
    """Moves the approved months, bookings, daily slots and coming sessions. No fee is added.
    The owner can always do this, desk staff only for a coach who is not working."""
    found = coach_change(ctx, member_id, body.from_coach, body.to_coach)
    if {clash.id for clash in found.clashes} != body.cancel or found.owed < body.owed:
        raise AppError(409, "The coach's calendar just changed. Check again.")
    done = ctx.value(
        "select app.change_coach(:member, :old, :new, cast(:cancel as uuid[]))",
        member=member_id,
        old=body.from_coach,
        new=body.to_coach,
        cancel=list(body.cancel),
    )
    ctx.audit(
        "coach_changed",
        "member",
        member_id,
        from_coach=body.from_coach,
        to_coach=body.to_coach,
        **done,
    )
