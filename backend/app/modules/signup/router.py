"""A visitor signs up from the poster. Nothing exists until staff take the cash and approve."""

from datetime import date, datetime, timedelta
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Request
from pydantic import BaseModel
from sqlalchemy import text

from app.core import db, limits
from app.core.config import settings
from app.core.errors import AppError
from app.core.permissions import Desk
from app.core.values import Name, Phone, Reason, Rupees, today
from app.modules.fees import service as fees
from app.modules.gyms.admin import NewLogin
from app.modules.members.router import add_login, add_member
from app.modules.whatsapp import messages

router = APIRouter(tags=["signup"])


class PublicPlan(BaseModel):
    id: UUID
    name: str
    fee: int
    admission_fee: int
    duration_value: int
    duration_unit: str


class SignupPage(BaseModel):
    gym: str
    slug: str
    has_logo: bool
    address: str | None
    phone: str | None
    whatsapp: str | None
    plans: list[PublicPlan]


class Signup(BaseModel):
    full_name: Name
    phone: Phone
    plan_id: UUID
    starts_on: date
    consent: Literal[True]


class Poster(BaseModel):
    link: str
    whatsapp: str | None


class SamePhone(BaseModel):
    id: UUID
    full_name: str
    status: str


class SignupRequest(BaseModel):
    id: UUID
    full_name: str
    phone: str
    plan_name: str
    plan_archived: bool
    fee: int
    admission_fee: int
    quoted_fee: int
    starts_on: date
    created_at: datetime
    expires_at: datetime
    same_phone: list[SamePhone]


class Approval(BaseModel):
    # new: also gets a login. family: shares a number that already has a login. renew: is a member.
    kind: Literal["new", "family", "renew"]
    created_at: datetime  # of the request the desk saw: the visitor may have sent a newer one
    plan_id: UUID | None = None  # another plan, when the requested one is archived
    member_id: UUID | None = None
    amount_received: Rupees
    discount: Rupees = 0
    discount_reason: Reason | None = None


class Approved(BaseModel):
    member_id: UUID
    payment_id: UUID | None
    login: NewLogin | None


class Rejection(BaseModel):
    reason: Reason | None = None


@router.get("/public/signup/{code}")
def signup_page(code: str) -> SignupPage:
    with db.begin() as conn:
        page = conn.execute(text("select app.signup_page(:code)"), {"code": code}).scalar()
    if not page:
        raise AppError(404, "This link does not work. Please ask at the desk.")
    return page


@router.post("/public/signup/{code}", status_code=204)
def sign_up(code: str, body: Signup, request: Request) -> None:
    if not today() <= body.starts_on <= today() + timedelta(days=30):
        raise AppError(422, "Choose a start date within the next 30 days.")
    if not limits.hit(
        ("signup_ip", request.client.host, 30, 3600),
        ("signup_phone", f"{code}:{body.phone}", 3, 86400),
    ):
        raise AppError(429, "Too many requests. Please ask at the desk.")
    with db.begin() as conn:
        saved = conn.execute(
            text("select app.submit_signup(:code, :plan, :name, :phone, :starts_on)"),
            {
                "code": code,
                "plan": body.plan_id,
                "name": body.full_name,
                "phone": body.phone,
                "starts_on": body.starts_on,
            },
        ).scalar()
    if not saved:
        raise AppError(404, "This plan is not available any more. Please reload the page.")


@router.get("/gyms/{slug}/poster")
def read_poster(ctx: Desk) -> Poster:
    found = ctx.one(
        "select code, app.whatsapp_number(:gym) as whatsapp from signup_links"
        " where gym_id = :gym and is_active order by created_at desc limit 1",
        "This gym has no signup page.",
    )
    # The public address, not the one this page was opened with.
    return Poster(
        link=f"{settings.web_url.rstrip('/')}/join/{found['code']}", whatsapp=found["whatsapp"]
    )


@router.get("/gyms/{slug}/signups")
def list_signups(ctx: Desk) -> list[SignupRequest]:
    """Requests waiting for approval, oldest first, with members who already use the number."""
    return ctx.all(
        "select r.*, p.name as plan_name, p.fee, p.admission_fee,"
        " p.archived_at is not null as plan_archived,"
        " (select coalesce(jsonb_agg(jsonb_build_object('id', m.id, 'full_name', m.full_name,"
        "     'status', m.status) order by m.full_name), '[]') from member_overview m"
        "   where m.gym_id = r.gym_id and m.phone = r.phone and m.archived_at is null)"
        " as same_phone"
        " from signup_requests r join plans p on p.gym_id = r.gym_id and p.id = r.plan_id"
        " where r.gym_id = :gym and r.status = 'pending' and r.expires_at > now()"
        " order by r.created_at"
    )


@router.post("/gyms/{slug}/signups/{request_id}/approve")
def approve(ctx: Desk, request_id: UUID, body: Approval) -> Approved:
    """Everything happens together: member, membership, charges, cash, receipt, login, welcome."""
    request = ctx.one(
        "select * from signup_requests where gym_id = :gym and id = :id for update",
        id=request_id,
    )
    if request["status"] == "approved":
        raise AppError(
            409,
            "This request is already approved. If no password was shown, open the member and"
            " use Reset password.",
        )
    if request["status"] != "pending" or request["expires_at"] < ctx.value("select now()"):
        raise AppError(409, "This request was rejected or has expired.")
    if request["created_at"] != body.created_at:
        raise AppError(409, "The visitor has just changed this request. Close it and look again.")
    phone = request["phone"]
    login = None
    if body.kind == "renew":
        member_id = ctx.one(
            "select id from members where gym_id = :gym and id = :id and phone = :phone"
            " and archived_at is null",
            "Choose one of the members with this number.",
            id=body.member_id,
            phone=phone,
        )["id"]
    else:
        member_id = request_id
        known = ctx.value(
            "select 1 from members where gym_id = :gym and phone = :phone and archived_at is null",
            phone=phone,
        )
        if known and body.kind == "new":
            raise AppError(409, "A member already uses this number. Choose what to do.")
        joined_on = max(request["starts_on"], today())
        add_member(ctx, member_id, request["full_name"], phone, today(), request["consent_at"])
    member = fees.lock_member(ctx, member_id)
    fees.add_membership(
        ctx,
        request_id,
        member_id,
        body.plan_id or request["plan_id"],
        None if body.kind == "renew" else joined_on,
        with_admission=body.kind != "renew",
        discount=body.discount,
        discount_reason=body.discount_reason,
    )
    payment_id = None
    if body.amount_received:
        payment_id = fees.record_payment(ctx, member, body.amount_received, request_id)
    elif fees.amount_owed(ctx, member_id):
        raise AppError(422, "Take at least part of the fee before approving.")
    ctx.run(
        "update signup_requests set status = 'approved', reviewed_by = :user, reviewed_at = now(),"
        " member_id = :member where gym_id = :gym and id = :id",
        user=ctx.user_id,
        member=member_id,
        id=request_id,
    )
    ctx.audit("signup_approved", "signup_request", request_id, member_id=member_id)
    if body.kind != "renew":
        messages.queue_welcome(ctx, member_id)
    if body.kind == "new":  # last, because the login is made outside this transaction
        login = add_login(ctx, member_id, request["full_name"], phone)
    return Approved(member_id=member_id, payment_id=payment_id, login=login)


@router.post("/gyms/{slug}/signups/{request_id}/reject", status_code=204)
def reject(ctx: Desk, request_id: UUID, body: Rejection) -> None:
    ctx.one(
        "update signup_requests set status = 'rejected', reviewed_by = :user, reviewed_at = now(),"
        " reject_reason = :reason where gym_id = :gym and id = :id and status = 'pending'"
        " returning id",
        "This request was already approved or rejected.",
        id=request_id,
        user=ctx.user_id,
        reason=body.reason,
    )
    ctx.audit("signup_rejected", "signup_request", request_id)
