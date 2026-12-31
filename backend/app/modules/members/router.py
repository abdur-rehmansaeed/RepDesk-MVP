"""The member register and the member's own page."""

import io
from datetime import date, datetime
from typing import Annotated
from uuid import UUID

import openpyxl
from fastapi import APIRouter, Query, Response
from openpyxl.utils import get_column_letter
from pydantic import BaseModel, StringConstraints

from app.core import auth
from app.core.errors import AppError
from app.core.permissions import Desk, Member, Owner, OwnerVisits, Support
from app.core.tenancy import Context
from app.core.values import Joined, Name, Phone, today
from app.modules.accounts.service import create_account, reset_password
from app.modules.gyms.admin import NewLogin
from app.modules.members import service

router = APIRouter(tags=["members"])

Status = Annotated[str, StringConstraints(pattern="^[a-z]{3,10}$")]


class MemberRow(BaseModel):
    id: UUID
    full_name: str
    phone: str | None
    joined_on: date
    status: str
    plan_name: str | None
    expires_on: date | None
    frozen_until: date | None
    balance: int
    overdue: int


class MemberList(BaseModel):
    total: int
    page_size: int
    items: list[MemberRow]


class Membership(BaseModel):
    id: UUID
    plan_name: str
    starts_on: date
    expires_on: date
    agreed_fee: int
    cancelled_at: datetime | None
    cancel_reason: str | None


class Freeze(BaseModel):
    id: UUID
    membership_id: UUID
    starts_on: date
    ends_on: date
    reason: str | None


class Charge(BaseModel):
    id: UUID
    kind: str
    description: str | None
    amount: int
    discount_amount: int
    discount_reason: str | None
    discounted_at: datetime | None  # none for discounts from before Task 12
    due_on: date
    voided_at: datetime | None
    void_reason: str | None
    paid: int
    owed: int


class Payment(BaseModel):
    id: UUID
    receipt_no: int
    amount: int
    received_at: datetime
    voided_at: datetime | None
    void_reason: str | None
    imported: bool


class MemberProfile(MemberRow):
    has_login: bool
    can_message: bool
    whatsapp_opted_out_at: datetime | None
    updated_at: datetime
    coming_sessions: int
    membership_id: UUID | None
    current_membership_id: UUID | None
    memberships: list[Membership]
    freezes: list[Freeze]
    charges: list[Charge]
    payments: list[Payment]


class NewMember(BaseModel):
    key: UUID  # becomes the member's id, so a retry cannot add them twice
    full_name: Name
    phone: Phone
    joined_on: Joined | None = None
    whatsapp_consent: bool = False
    create_login: bool = True


class MemberEdit(BaseModel):
    full_name: Name
    phone: Phone
    joined_on: Joined
    whatsapp_consent: bool
    updated_at: datetime  # as it was when the form opened


class NewMemberSaved(BaseModel):
    id: UUID
    login: NewLogin | None = None


class Archive(BaseModel):
    archived: bool


def show(member: dict) -> MemberProfile:
    return MemberProfile(**member, has_login=member["user_id"] is not None)


@router.get("/gyms/{slug}/members")
def list_members(
    ctx: Desk, q: str = "", status: Status = "all", page: Annotated[int, Query(ge=1)] = 1
) -> MemberList:
    return service.find(ctx, q.strip()[:100], status, page)


@router.get("/admin/gyms/{gym_id}/members")
def support_members(
    ctx: Support, q: str = "", status: Status = "all", page: Annotated[int, Query(ge=1)] = 1
) -> MemberList:
    return service.find(ctx, q.strip()[:100], status, page)


@router.get("/admin/gyms/{gym_id}/members/{member_id}")
def support_member(ctx: Support, member_id: UUID) -> MemberProfile:
    return show(service.profile(ctx, member_id))


def add_login(ctx: Context, member_id: UUID, full_name: str, phone: str) -> NewLogin:
    user_id, password = create_account(ctx, ctx.gym_id, "member", full_name, phone)
    ctx.run(
        "update members set user_id = :user where gym_id = :gym and id = :id",
        user=user_id,
        id=member_id,
    )
    return NewLogin(id=user_id, login=phone, temp_password=password)


def add_member(
    ctx: Context, key: UUID, full_name: str, phone: str, joined_on: date, consent_at
) -> None:
    ctx.run(
        "insert into members (id, gym_id, branch_id, full_name, phone, joined_on,"
        " whatsapp_consent_at) values (:id, :gym,"
        " (select id from branches where gym_id = :gym order by created_at limit 1),"
        " :name, :phone, :joined_on, :consent)",
        id=key,
        name=full_name,
        phone=phone,
        joined_on=joined_on,
        consent=consent_at,
    )
    ctx.audit("member_added", "member", key)


@router.post("/gyms/{slug}/members", status_code=201)
def create_member(ctx: Desk, body: NewMember) -> NewMemberSaved:
    if ctx.value("select 1 from members where gym_id = :gym and id = :key", key=body.key):
        return NewMemberSaved(id=body.key)
    consent = ctx.value("select now()") if body.whatsapp_consent else None
    add_member(ctx, body.key, body.full_name, body.phone, body.joined_on or today(), consent)
    if not body.create_login:
        return NewMemberSaved(id=body.key)
    login = add_login(ctx, body.key, body.full_name, body.phone)
    return NewMemberSaved(id=body.key, login=login)


@router.get("/gyms/{slug}/members/export")
def export_members(ctx: Owner) -> Response:
    rows = ctx.all(
        "select * from member_overview where gym_id = :gym and status <> 'archived'"
        " order by lower(full_name)"
    )
    book = openpyxl.Workbook()
    sheet = book.active
    sheet.title = "Members"
    sheet.append(["Name", "Phone", "Joined", "Status", "Plan", "Expires", "Dues (Rs)"])
    for row in rows:
        sheet.append(
            [row["full_name"], (row["phone"] or "").replace("+92", "0"), row["joined_on"]]
            + [row["status"], row["plan_name"], row["expires_on"], row["balance"]]
        )
        for column in (1, 2, 4, 5):  # text stays text: no formulas, and phones keep their first 0
            cell = sheet.cell(sheet.max_row, column)
            cell.data_type, cell.number_format = "s", "@"
    for number, width in enumerate((28, 14, 12, 12, 22, 12, 12), 1):
        sheet.column_dimensions[get_column_letter(number)].width = width
    ctx.audit("members_exported", "gym", ctx.gym_id, count=len(rows))
    out = io.BytesIO()
    book.save(out)
    return Response(
        out.getvalue(),
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )


@router.get("/gyms/{slug}/members/{member_id}")
def read_member(ctx: Desk, member_id: UUID) -> MemberProfile:
    return show(service.profile(ctx, member_id))


@router.put("/gyms/{slug}/members/{member_id}", status_code=204)
def edit_member(ctx: Desk, member_id: UUID, body: MemberEdit) -> None:
    old = ctx.one(
        "select phone, full_name, updated_at from members where gym_id = :gym and id = :id"
        " and archived_at is null for no key update",
        id=member_id,
    )
    if old["updated_at"] != body.updated_at:
        raise AppError(
            409, "Someone changed this member while this was open. Close it and look again."
        )
    ctx.run(
        "update members set full_name = :name, joined_on = :joined_on, whatsapp_consent_at ="
        " case when :consent then coalesce(whatsapp_consent_at, now()) end,"
        " whatsapp_opted_out_at ="
        " case when not :consent then coalesce(whatsapp_opted_out_at, now()) end"
        " where gym_id = :gym and id = :id",
        id=member_id,
        name=body.full_name,
        joined_on=body.joined_on,
        consent=body.whatsapp_consent,
    )
    if body.phone != old["phone"]:
        auth_id = ctx.value(
            "select app.change_member_phone(:id, :phone)", id=member_id, phone=body.phone
        )
        ctx.audit("member_phone_changed", "member", member_id, login_changed=bool(auth_id))
        if auth_id:
            auth.set_phone(auth_id, body.phone)


@router.post("/gyms/{slug}/members/{member_id}/login")
def member_login(ctx: Desk, member_id: UUID) -> NewLogin:
    """A new temporary password. Also creates the login if the member has none."""
    member = ctx.one(
        "select user_id, full_name, phone from members where gym_id = :gym and id = :id"
        " and archived_at is null for no key update",
        id=member_id,
    )
    if not member["user_id"]:
        return add_login(ctx, member_id, member["full_name"], member["phone"])
    password = reset_password(ctx, member["user_id"])
    return NewLogin(id=member["user_id"], login=member["phone"], temp_password=password)


@router.post("/gyms/{slug}/members/{member_id}/archive", status_code=204)
def archive_member(ctx: Desk, member_id: UUID, body: Archive) -> None:
    member = ctx.one(
        "update members set archived_at = case when :archived then now() end"
        " where gym_id = :gym and id = :id returning phone",
        id=member_id,
        archived=body.archived,
    )
    if not body.archived and not member["phone"]:
        raise AppError(409, "This member's details were deleted, so they cannot be brought back.")
    ctx.audit("member_archived" if body.archived else "member_restored", "member", member_id)


@router.post("/gyms/{slug}/members/{member_id}/erase", status_code=204)
def erase_member(visit: OwnerVisits, member_id: UUID) -> None:
    """Deletes the member's name, phone and login. Their payments stay in the gym's records.

    The login goes first, with no transaction open: Supabase has to change the person's row too, and
    would wait for ours. If a step fails, the owner can try again, also when the login is gone.
    """
    erase = "select app.erase_member(:id)"
    with visit() as ctx:
        # Done once and undone, so that every check has passed before the login is deleted.
        with ctx.conn.begin_nested() as trial:
            auth_id = ctx.value(erase, id=member_id)
            trial.rollback()
    if auth_id:
        auth.delete_login(auth_id)
    with visit() as ctx:
        ctx.run(erase, id=member_id)
        ctx.audit("member_erased", "member", member_id)


@router.get("/gyms/{slug}/me")
def my_membership(ctx: Member) -> MemberProfile:
    if not ctx.member_id:
        raise AppError(403, "Your membership record is closed. Ask the gym desk.")
    return show(service.profile(ctx, ctx.member_id))
