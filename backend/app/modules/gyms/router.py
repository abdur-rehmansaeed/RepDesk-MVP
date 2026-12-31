"""A gym's own profile, settings and activity log."""

from datetime import datetime, time
from typing import Annotated, Literal

from fastapi import APIRouter, Response, UploadFile
from pydantic import BaseModel, Field, StringConstraints, model_validator
from sqlalchemy import text

from app.core import db, storage
from app.core.errors import AppError
from app.core.permissions import Anyone, Desk, Owner
from app.core.values import show_time

router = APIRouter(tags=["gym setup"])

IMAGES = {b"\x89PNG\r\n\x1a\n": "image/png", b"\xff\xd8\xff": "image/jpeg"}


class OpenHours(BaseModel):
    day: Annotated[int, Field(ge=1, le=7)]  # 1 is Monday
    opens: time
    closes: time


class ProfileBody(BaseModel):
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]
    address: Annotated[str, StringConstraints(strip_whitespace=True, max_length=300)] | None = None
    phone: (
        Annotated[
            str, StringConstraints(strip_whitespace=True, max_length=20, pattern=r"^[0-9+\-() ]*$")
        ]
        | None
    ) = None
    opening_hours: Annotated[list[OpenHours], Field(max_length=14)] = []


class Profile(ProfileBody):
    has_logo: bool


class Settings(BaseModel):
    grace_days: Annotated[int, Field(ge=0, le=60)]
    renewal_rule: Literal["from_expiry_within_grace", "from_payment_date"]
    booking_cutoff_minutes: Annotated[int, Field(ge=0, le=10_080)]
    pt_fee_mode: Literal["separate", "included"]
    send_from: time
    send_until: time
    block_booking_when_overdue: bool

    @model_validator(mode="after")
    def hours_in_order(self):
        if self.send_until <= self.send_from:
            raise ValueError("Messages must stop later than they start.")
        return self


class Activity(BaseModel):
    id: int
    action: str
    actor: str | None
    details: dict | None
    created_at: datetime


@router.get("/gyms/{slug}/profile")
def read_profile(ctx: Anyone) -> Profile:
    row = ctx.one(
        "select name, address, phone, opening_hours, logo_path is not null as has_logo"
        " from gyms where id = :gym"
    )
    return Profile(**row | {"opening_hours": (row["opening_hours"] or {}).get("days", [])})


@router.put("/gyms/{slug}/profile", status_code=204)
def save_profile(ctx: Owner, body: ProfileBody) -> None:
    ctx.run(
        "update gyms set name = :name, address = :address, phone = :phone, opening_hours = :hours"
        " where id = :gym",
        name=body.name,
        address=body.address,
        phone=body.phone,
        hours={"days": [hours.model_dump(mode="json") for hours in body.opening_hours]},
    )
    ctx.audit("profile_changed", "gym", ctx.gym_id)


def image_type(data: bytes) -> str | None:
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp"
    return next((kind for start, kind in IMAGES.items() if data.startswith(start)), None)


@router.put("/gyms/{slug}/logo", status_code=204)
def save_logo(ctx: Owner, file: UploadFile) -> None:
    data = file.file.read(2 * 1024 * 1024 + 1)
    if len(data) > 2 * 1024 * 1024:
        raise AppError(413, "The logo can be 2 MB at most.")
    kind = image_type(data)
    if not kind:
        raise AppError(422, "Use a PNG, JPG or WebP image.")
    path = storage.save(ctx.gym_id, "logo", data, kind)
    ctx.run("update gyms set logo_path = :path where id = :gym", path=path)
    ctx.audit("logo_changed", "gym", ctx.gym_id)


@router.get("/public/logos/{slug}")
def show_logo(slug: str) -> Response:
    """Public, because the logo is printed on posters and shown to visitors."""
    with db.begin() as conn:
        path = conn.execute(text("select app.public_logo(:slug)"), {"slug": slug}).scalar()
    if not path:
        raise AppError(404, "This gym has no logo.")
    data = storage.read(path)
    headers = {"Cache-Control": "public, max-age=300", "X-Content-Type-Options": "nosniff"}
    return Response(data, media_type=image_type(data), headers=headers)


@router.get("/gyms/{slug}/settings")
def read_settings(ctx: Desk) -> Settings:
    return ctx.one("select * from gym_settings where gym_id = :gym")


@router.put("/gyms/{slug}/settings", status_code=204)
def save_settings(ctx: Owner, body: Settings) -> None:
    columns = ", ".join(f"{name} = :{name}" for name in Settings.model_fields)
    ctx.run(f"update gym_settings set {columns} where gym_id = :gym", **body.model_dump())
    late = ctx.value(
        "select max(send_time) from reminder_rules where gym_id = :gym and is_on"
        " and send_time >= :stop",
        stop=body.send_until,
    )
    if late:
        raise AppError(
            409,
            f"A reminder is set for {show_time(late)} and would never go out. Change it on the"
            " Messages page first, or let messages stop later.",
        )
    ctx.audit("settings_changed", "gym", ctx.gym_id, **body.model_dump(mode="json"))


@router.get("/gyms/{slug}/activity")
def read_activity(ctx: Owner, before: int | None = None) -> list[Activity]:
    """Money, access and superadmin actions, newest first."""
    return ctx.all(
        "select a.id, a.action, a.details, a.created_at,"
        " case when a.actor_user_id is null then null"
        " else coalesce(u.full_name, 'RepDesk support') end as actor"
        " from audit_log a left join users u on u.id = a.actor_user_id"
        " where a.gym_id = :gym and (cast(:before as bigint) is null or a.id < :before)"
        " order by a.id desc limit 50",
        before=before,
    )
