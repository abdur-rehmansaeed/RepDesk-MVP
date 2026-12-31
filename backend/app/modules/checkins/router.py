"""Members checked in at the desk. There is no check-out."""

from datetime import date, datetime, time, timedelta
from typing import Literal
from uuid import UUID

from fastapi import APIRouter
from pydantic import BaseModel

from app.core.errors import AppError
from app.core.permissions import Desk
from app.core.tenancy import Context
from app.core.values import at, today

router = APIRouter(prefix="/gyms/{slug}", tags=["check-ins"])

Exercise = Literal["strength", "cardio", "class", "personal_training"]

# Their membership runs, or its grace days do.
MAY_TRAIN = ("active", "expiring", "grace")


class NewCheckIn(BaseModel):
    key: UUID  # becomes the check-in's id, so a retry cannot add it twice
    anyway: bool = False  # the warning about the membership was shown
    again: bool = False  # the warning about an earlier check-in today was shown


class ExerciseType(BaseModel):
    exercise_type: Exercise | None


class CheckIn(BaseModel):
    id: UUID
    member_id: UUID
    member_name: str
    checked_in_at: datetime
    checked_in_by: str | None
    exercise_type: Exercise | None
    despite: str | None  # the status when someone pressed "Check in anyway"
    undone_at: datetime | None
    undone_by: str | None


class CheckInDay(BaseModel):
    day: date
    total: int  # undone ones left out
    items: list[CheckIn]


CHECK_INS = (
    "select c.id, c.member_id, m.full_name as member_name, c.checked_in_at, c.exercise_type,"
    " c.despite, c.undone_at, u.full_name as checked_in_by, x.full_name as undone_by"
    " from check_ins c join members m on m.gym_id = c.gym_id and m.id = c.member_id"
    " left join users u on u.id = c.checked_in_by left join users x on x.id = c.undone_by"
    " where c.gym_id = :gym"
)


def read(ctx: Context, check_in_id: UUID) -> dict:
    return ctx.one(f"{CHECK_INS} and c.id = :id", id=check_in_id)


@router.get("/check-ins")
def list_check_ins(ctx: Desk, day: date | None = None) -> CheckInDay:
    day = day or today()
    items = ctx.all(
        f"{CHECK_INS} and c.checked_in_at >= :start and c.checked_in_at < :end"
        " order by c.checked_in_at desc, c.id",
        start=at(day, time()),
        end=at(day + timedelta(days=1), time()),
    )
    return CheckInDay(day=day, total=sum(not i["undone_at"] for i in items), items=items)


@router.post("/members/{member_id}/check-ins", status_code=201)
def check_in(ctx: Desk, member_id: UUID, body: NewCheckIn) -> CheckIn:
    # The lock makes a second desk wait, so it sees the first check-in.
    ctx.one(
        "select id from members where gym_id = :gym and id = :id and archived_at is null"
        " for no key update",
        "This member was not found, or is archived.",
        id=member_id,
    )
    if ctx.value("select 1 from check_ins where gym_id = :gym and id = :key", key=body.key):
        return read(ctx, body.key)
    member = ctx.one(
        "select status, expires_on, frozen_until, starts_on, (select max(c.checked_in_at)"
        "   from check_ins c where c.gym_id = m.gym_id and c.member_id = m.id"
        "   and c.undone_at is null and c.checked_in_at >= :start) as already_at"
        " from member_overview m where gym_id = :gym and id = :id",
        id=member_id,
        start=at(today(), time()),
    )
    despite = None if member["status"] in MAY_TRAIN else member["status"]
    if (despite and not body.anyway) or (member["already_at"] and not body.again):
        dates = {k: v and v.isoformat() for k, v in member.items() if k != "status"}
        message = "Check this member before you let them in."
        raise AppError(409, message, code="check_in_warning", membership=despite, **dates)
    ctx.run(
        "insert into check_ins (id, gym_id, branch_id, member_id, despite)"
        " select :key, gym_id, branch_id, id, :despite from members"
        " where gym_id = :gym and id = :id",
        key=body.key,
        id=member_id,
        despite=despite,
    )
    return read(ctx, body.key)


@router.put("/check-ins/{check_in_id}/exercise")
def set_exercise(ctx: Desk, check_in_id: UUID, body: ExerciseType) -> CheckIn:
    ctx.one(
        "update check_ins set exercise_type = :type where gym_id = :gym and id = :id returning id",
        id=check_in_id,
        type=body.exercise_type,
    )
    return read(ctx, check_in_id)


@router.post("/check-ins/{check_in_id}/undo")
def undo(ctx: Desk, check_in_id: UUID) -> CheckIn:
    ctx.one(
        "update check_ins set undone_at = now() where gym_id = :gym and id = :id returning id",
        id=check_in_id,
    )
    return read(ctx, check_in_id)
