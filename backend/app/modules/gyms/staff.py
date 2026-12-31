"""The owner's staff and coaches."""

from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID, uuid4

from fastapi import APIRouter
from pydantic import BaseModel, Field

from app.core.errors import AppError
from app.core.permissions import Anyone, Owner
from app.core.tenancy import Context
from app.core.values import Email, Name, Rupees
from app.modules.accounts.service import create_account, reset_password
from app.modules.gyms.admin import NewLogin

router = APIRouter(prefix="/gyms/{slug}", tags=["staff and coaches"])


class CoachBody(BaseModel):
    display_name: Name
    coach_type: Literal["general", "personal", "both"]
    monthly_pt_fee: Rupees = 0
    session_minutes: Annotated[int, Field(ge=15, le=240)] = 60


class Coach(CoachBody):
    id: UUID
    user_id: UUID | None
    is_active: bool
    contact_phone: str | None


class CoachEdit(CoachBody):
    is_active: bool = True


class NewCoachProfile(CoachBody):
    user_id: UUID


class NewPerson(BaseModel):
    full_name: Name
    email: Email
    role: Literal["staff", "coach"]
    coach: CoachBody | None = None


class Person(BaseModel):
    user_id: UUID
    full_name: str
    email: str | None
    contact_phone: str | None
    role: str
    is_active: bool
    must_change_password: bool
    last_sign_in_at: datetime | None
    coach_id: UUID | None
    is_coaching: bool  # can be booked, whether or not they can sign in


class Active(BaseModel):
    is_active: bool
    stop_coaching: bool = False  # also takes them off the list of coaches who can be booked


def add_coach(ctx: Context, user_id: UUID, body: CoachBody) -> UUID:
    coach_id = uuid4()
    ctx.run(
        "insert into coaches (id, gym_id, branch_id, user_id, display_name, coach_type,"
        " monthly_pt_fee, session_minutes) values (:id, :gym,"
        " (select id from branches where gym_id = :gym order by created_at limit 1),"
        " :user, :display_name, :coach_type, :monthly_pt_fee, :session_minutes)",
        id=coach_id,
        user=user_id,
        **body.model_dump(include=set(CoachBody.model_fields)),
    )
    ctx.audit("coach_added", "coach", coach_id)
    return coach_id


@router.get("/staff")
def list_staff(ctx: Owner) -> list[Person]:
    return ctx.all(
        "select u.id as user_id, u.full_name, u.email, u.contact_phone, gu.role, gu.is_active,"
        " u.must_change_password, u.last_sign_in_at, c.id as coach_id,"
        " coalesce(c.is_active, false) as is_coaching"
        " from gym_users gu join users u on u.id = gu.user_id"
        " left join coaches c on c.gym_id = gu.gym_id and c.user_id = gu.user_id"
        " where gu.gym_id = :gym and gu.role <> 'member'"
        " order by gu.is_active desc, array_position(array['owner','staff','coach'], gu.role),"
        " u.full_name"
    )


@router.post("/staff", status_code=201)
def add_person(ctx: Owner, body: NewPerson) -> NewLogin:
    if body.role == "coach" and not body.coach:
        raise AppError(422, "Fill in the coach's details.")
    user_id, password = create_account(ctx, ctx.gym_id, body.role, body.full_name, body.email)
    if body.role == "coach":
        add_coach(ctx, user_id, body.coach)
    return NewLogin(id=user_id, login=body.email, temp_password=password)


@router.put("/staff/{user_id}", status_code=204)
def set_active(ctx: Owner, user_id: UUID, body: Active) -> None:
    ctx.one(
        "update gym_users set is_active = :on where gym_id = :gym and user_id = :user"
        " and role in ('staff', 'coach') returning id",
        user=user_id,
        on=body.is_active,
    )
    ctx.audit("access_turned_on" if body.is_active else "access_turned_off", "user", user_id)
    if body.stop_coaching and not body.is_active:
        coach_id = ctx.value(
            "update coaches set is_active = false where gym_id = :gym and user_id = :user"
            " and is_active returning id",
            user=user_id,
        )
        if coach_id:
            ctx.audit("coach_changed", "coach", coach_id, is_active=False)


@router.post("/staff/{user_id}/reset-password")
def reset_staff_password(ctx: Owner, user_id: UUID) -> NewLogin:
    person = ctx.one(
        "select u.email from gym_users gu join users u on u.id = gu.user_id"
        " where gu.gym_id = :gym and gu.user_id = :user and gu.role in ('staff', 'coach')",
        user=user_id,
    )
    return NewLogin(id=user_id, login=person["email"], temp_password=reset_password(ctx, user_id))


@router.get("/coaches")
def list_coaches(ctx: Anyone) -> list[Coach]:
    """A coach sees only their own profile. Members see only coaches who are working.
    Only the owner and desk staff get the contact numbers."""
    return ctx.all(
        "select c.*, case when :desk then u.contact_phone end as contact_phone"
        " from coaches c left join users u on u.id = c.user_id"
        " where c.gym_id = :gym and (c.is_active or :all)"
        " order by c.is_active desc, c.display_name",
        desk=ctx.role in ("owner", "staff"),
        all=ctx.role != "member",
    )


@router.post("/coaches", status_code=201)
def add_coach_profile(ctx: Owner, body: NewCoachProfile) -> dict[str, UUID]:
    """Lets the owner or a staff member also be a coach, without a second login."""
    ctx.one(
        "select id from gym_users where gym_id = :gym and user_id = :user and role <> 'member'",
        user=body.user_id,
    )
    if ctx.value("select id from coaches where gym_id = :gym and user_id = :u", u=body.user_id):
        raise AppError(409, "This person already has a coach profile.")
    return {"id": add_coach(ctx, body.user_id, body)}


@router.put("/coaches/{coach_id}", status_code=204)
def change_coach(ctx: Owner, coach_id: UUID, body: CoachEdit) -> None:
    ctx.one(
        "update coaches set display_name = :display_name, coach_type = :coach_type,"
        " monthly_pt_fee = :monthly_pt_fee, session_minutes = :session_minutes,"
        " is_active = :is_active where gym_id = :gym and id = :id returning id",
        id=coach_id,
        **body.model_dump(),
    )
    ctx.audit("coach_changed", "coach", coach_id, **body.model_dump(exclude={"display_name"}))
