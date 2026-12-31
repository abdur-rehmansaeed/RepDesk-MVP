"""When coaches work, their days off, and members who keep a fixed daily slot."""

from datetime import date, datetime, time
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter
from pydantic import BaseModel, Field, model_validator

from app.core.errors import AppError
from app.core.permissions import Desk, Trainers
from app.core.tenancy import Context
from app.core.values import Reason, now, today

router = APIRouter(prefix="/gyms/{slug}", tags=["coaches"])


class Hours(BaseModel):
    weekday: Annotated[int, Field(ge=1, le=7)]  # 1 is Monday
    start_time: time
    end_time: time

    @model_validator(mode="after")
    def in_order(self):
        if self.end_time <= self.start_time:
            raise ValueError("Working hours must end after they start.")
        return self


class WorkingWeek(BaseModel):
    hours: Annotated[list[Hours], Field(max_length=28)]

    @model_validator(mode="after")
    def no_overlap(self):
        ordered = sorted(self.hours, key=lambda h: (h.weekday, h.start_time))
        for first, second in zip(ordered, ordered[1:], strict=False):
            if first.weekday == second.weekday and second.start_time < first.end_time:
                raise ValueError("Two of these working hours overlap.")
        return self


class NewTimeOff(BaseModel):
    starts_at: datetime
    ends_at: datetime
    reason: Reason | None = None

    @model_validator(mode="after")
    def possible(self):
        if not self.starts_at.tzinfo or not self.ends_at.tzinfo:
            raise ValueError("Times need a time zone.")
        if self.ends_at <= self.starts_at or self.ends_at < now():
            raise ValueError("Time off must end after it starts, and not in the past.")
        return self


class TimeOff(BaseModel):
    id: UUID
    starts_at: datetime
    ends_at: datetime
    reason: str | None


class Change(BaseModel):
    """One change to a session, or one request for a new time, with who did it."""

    id: UUID
    kind: Literal["reschedule", "cancel", "coach"]
    status: Literal["waiting", "applied", "declined", "withdrawn", "expired", "closed"]
    old_starts_at: datetime
    new_starts_at: datetime | None
    old_coach: str
    new_coach: str | None
    note: str | None
    by_name: str
    by_role: str
    decided_name: str | None
    decided_role: str | None
    decided_at: datetime | None = None
    expires_at: datetime | None
    created_at: datetime
    can_answer: bool
    can_withdraw: bool


class Session(BaseModel):
    id: UUID
    coach_id: UUID
    coach_name: str
    member_id: UUID
    member_name: str
    series_id: UUID | None
    assignment_id: UUID | None
    starts_at: datetime
    ends_at: datetime
    status: str
    conducted_at: datetime | None = None  # when the coach confirmed it took place
    missed_at: datetime | None = None  # when the coach marked it as missed
    cancelled_at: datetime | None = None
    moved_to: datetime | None = None  # the session that replaces a missed or cancelled one
    replaces: datetime | None = None  # the session this one replaces
    replacement: Literal["none", "owed", "lost"] | None = None  # empty for older cancellations
    replacement_until: date | None = None
    reschedule_until: date | None = None  # set only if this person can reschedule it
    is_own: bool = False  # this person is its coach, so they mark it
    changes: list[Change] = []


class CoachWeek(BaseModel):
    can_edit: bool  # only the coach sets their hours
    hours: list[Hours]
    time_off: list[TimeOff]


class NewAssignment(BaseModel):
    coach_id: UUID
    member_id: UUID
    start_time: time
    starts_on: date


class Assignment(BaseModel):
    id: UUID
    coach_id: UUID
    coach_name: str
    member_id: UUID
    member_name: str
    start_time: time
    session_minutes: int
    starts_on: date


SESSIONS = (
    "select s.*, c.display_name as coach_name, m.full_name as member_name,"
    " (select n.starts_at from sessions n where n.gym_id = s.gym_id"
    "   and n.rescheduled_from = s.id) as moved_to,"
    " (select o.starts_at from sessions o where o.gym_id = s.gym_id"
    "   and o.id = s.rescheduled_from) as replaces,"
    " case when s.missed_at is not null or s.replacement_until >= app.today()"
    "   or (s.status = 'booked' and s.starts_at > now())"
    "   then app.can_reschedule(s.id) end as reschedule_until,"
    " coalesce(s.coach_id = (select app.own_coach_profile()), false) as is_own"
    " from sessions s"
    " join coaches c on c.gym_id = s.gym_id and c.id = s.coach_id"
    " join members m on m.gym_id = s.gym_id and m.id = s.member_id where s.gym_id = :gym"
)


def find_coach(ctx: Context, coach_id: UUID) -> dict:
    """A coach may only touch their own profile."""
    if ctx.role == "coach" and ctx.coach_id != coach_id:
        raise AppError(404, "This coach was not found.")
    return ctx.one(
        "select * from coaches where gym_id = :gym and id = :id",
        "This coach was not found.",
        id=coach_id,
    )


@router.get("/coaches/{coach_id}/week")
def read_week(ctx: Trainers, coach_id: UUID) -> CoachWeek:
    find_coach(ctx, coach_id)
    return CoachWeek(
        can_edit=ctx.value("select app.own_coach_profile()") == coach_id,
        hours=ctx.all(
            "select weekday, start_time, end_time from coach_availability"
            " where gym_id = :gym and coach_id = :id order by weekday, start_time",
            id=coach_id,
        ),
        time_off=ctx.all(
            "select * from coach_time_off where gym_id = :gym and coach_id = :id"
            " and ends_at > now() order by starts_at",
            id=coach_id,
        ),
    )


@router.put("/coaches/{coach_id}/week", status_code=204)
def save_week(ctx: Trainers, coach_id: UUID, body: WorkingWeek) -> None:
    """Replaces the coach's own weekly hours. Sessions already booked stay."""
    find_coach(ctx, coach_id)
    if ctx.value("select app.own_coach_profile()") != coach_id:
        raise AppError(403, "Only the coach can change their weekly hours.")
    ctx.run("delete from coach_availability where gym_id = :gym and coach_id = :id", id=coach_id)
    ctx.run(
        "insert into coach_availability"
        " (gym_id, branch_id, coach_id, weekday, start_time, end_time)"
        " select c.gym_id, c.branch_id, c.id, h.weekday, h.start_time, h.end_time from coaches c,"
        " jsonb_to_recordset(cast(:body as jsonb) -> 'hours')"
        "   as h (weekday integer, start_time time, end_time time)"
        " where c.gym_id = :gym and c.id = :id",
        id=coach_id,
        body=body.model_dump(mode="json"),
    )
    ctx.audit("working_hours_changed", "coach", coach_id)


@router.post("/coaches/{coach_id}/time-off", status_code=201)
def add_time_off(ctx: Trainers, coach_id: UUID, body: NewTimeOff) -> list[Session]:
    """Returns the sessions already booked in that time. Someone must move or cancel them."""
    find_coach(ctx, coach_id)
    ctx.run(
        "insert into coach_time_off (gym_id, coach_id, starts_at, ends_at, reason)"
        " values (:gym, :id, :starts_at, :ends_at, :reason)",
        id=coach_id,
        **body.model_dump(),
    )
    ctx.audit("time_off_added", "coach", coach_id)
    return ctx.all(
        f"{SESSIONS} and s.coach_id = :id and s.status = 'booked' and s.starts_at < :ends_at"
        " and s.ends_at > :starts_at order by s.starts_at",
        id=coach_id,
        starts_at=body.starts_at,
        ends_at=body.ends_at,
    )


@router.delete("/coaches/{coach_id}/time-off/{time_off_id}", status_code=204)
def remove_time_off(ctx: Trainers, coach_id: UUID, time_off_id: UUID) -> None:
    find_coach(ctx, coach_id)
    ctx.one(
        "delete from coach_time_off where gym_id = :gym and coach_id = :coach and id = :id"
        " returning id",
        coach=coach_id,
        id=time_off_id,
    )


@router.get("/assignments")
def list_assignments(ctx: Trainers) -> list[Assignment]:
    """Members with a fixed daily slot. A coach sees only their own."""
    return ctx.all(
        "select a.*, c.display_name as coach_name, m.full_name as member_name"
        " from trainer_assignments a"
        " join coaches c on c.gym_id = a.gym_id and c.id = a.coach_id"
        " join members m on m.gym_id = a.gym_id and m.id = a.member_id"
        " where a.gym_id = :gym and (a.ends_on is null or a.ends_on >= app.today())"
        " order by c.display_name, a.start_time"
    )


@router.post("/assignments", status_code=201)
def assign_trainer(ctx: Desk, body: NewAssignment) -> dict[str, int]:
    """Gives the member this time every day the coach works. Returns how many days were booked."""
    coach = find_coach(ctx, body.coach_id)
    if not coach["is_active"] or coach["coach_type"] == "personal":
        raise AppError(409, "Choose a general trainer who is working.")
    if body.starts_on < today():
        raise AppError(422, "Start today or later.")
    # Two people assigning at once wait for each other here.
    ctx.run(
        "select 1 from members where gym_id = :gym and id = :id for no key update",
        id=body.member_id,
    )
    state = ctx.value("select app.booking_state(:id)", id=body.member_id)
    if not state or state["status"] in ("archived", "none", "expired"):
        raise AppError(409, "This member needs a running membership first.")
    if ctx.value(
        "select 1 from trainer_assignments where gym_id = :gym and member_id = :id"
        " and (ends_on is null or ends_on >= app.today())",
        id=body.member_id,
    ):
        raise AppError(409, "This member already has an assigned trainer. End that one first.")
    assignment_id = ctx.value(
        "insert into trainer_assignments"
        " (gym_id, branch_id, coach_id, member_id, start_time, session_minutes, starts_on)"
        " values (:gym, :branch, :coach_id, :member_id, :start_time, :minutes, :starts_on)"
        " returning id",
        branch=coach["branch_id"],
        minutes=coach["session_minutes"],
        **body.model_dump(),
    )
    days = ctx.value("select app.fill_assignments(:id)", id=assignment_id)
    if not days:
        raise AppError(409, "The coach is not free at this time on any day in the next month.")
    ctx.audit("trainer_assigned", "assignment", assignment_id, member_id=body.member_id)
    return {"days": days}


@router.post("/assignments/{assignment_id}/end", status_code=204)
def end_assignment(ctx: Desk, assignment_id: UUID) -> None:
    """Frees the slot from now on."""
    ctx.one(
        "update trainer_assignments set ends_on = greatest(starts_on, app.today() - 1)"
        " where gym_id = :gym and id = :id and (ends_on is null or ends_on >= app.today())"
        " returning id",
        id=assignment_id,
    )
    ctx.run("select app.release_sessions(null, :id, null, null)", id=assignment_id)
    ctx.audit("trainer_unassigned", "assignment", assignment_id)
