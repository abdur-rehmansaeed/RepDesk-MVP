"""The cash desk: renewals, payments, discounts, freezes, receipts and the daily summary."""

from datetime import date, datetime, timedelta
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter
from pydantic import BaseModel, Field

from app.core.errors import AppError
from app.core.permissions import Desk, Member, Owner
from app.core.tenancy import Context
from app.core.values import Note, Reason, Rupees, last_day, today
from app.modules.fees import service

router = APIRouter(prefix="/gyms/{slug}", tags=["fees"])

Paid = Annotated[int, Field(ge=1, le=10_000_000)]


class NewMembership(BaseModel):
    key: UUID  # made when the form opens, so a double tap or retry is recognised
    plan_id: UUID
    starts_on: date | None = None  # empty means the renewal rule decides
    with_admission: bool = False
    amount_received: Rupees = 0
    discount: Rupees = 0
    discount_reason: Reason | None = None


class PlanOption(BaseModel):
    id: UUID
    name: str
    fee: int
    admission_fee: int
    expires_on: date


class RenewalOptions(BaseModel):
    starts_on: date
    current_plan_id: UUID | None
    is_new: bool
    owed: int
    plans: list[PlanOption]


class Saved(BaseModel):
    payment_id: UUID | None = None


class NewPayment(BaseModel):
    key: UUID
    amount: Paid


class WithReason(BaseModel):
    reason: Reason


class Discount(BaseModel):
    amount: Rupees
    reason: Reason


class NewCharge(BaseModel):
    key: UUID  # becomes the charge's id, so a retry cannot add it twice
    kind: Literal["admission", "personal_training"]
    description: Note | None = None
    amount: Paid
    due_on: date | None = None


class NewFreeze(BaseModel):
    starts_on: date
    ends_on: date
    reason: Note | None = None
    sessions: int | None = None  # the sessions to be cancelled, as shown before confirming


class ReceiptLine(BaseModel):
    kind: str
    description: str | None
    amount: int


class Receipt(BaseModel):
    id: UUID
    receipt_no: int
    amount: int
    received_at: datetime
    received_by: str | None
    voided_at: datetime | None
    void_reason: str | None
    imported: bool  # then only the day it was received is known
    member_name: str
    gym_name: str
    gym_address: str | None
    gym_phone: str | None
    balance: int
    lines: list[ReceiptLine]


class CashRow(BaseModel):
    id: UUID
    receipt_no: int
    amount: int
    received_at: datetime
    staff_id: UUID | None
    staff_name: str | None
    member_id: UUID
    member_name: str
    voided_at: datetime | None


class StaffTotal(BaseModel):
    staff_name: str
    amount: int
    receipts: int


class CashDay(BaseModel):
    day: date
    until: date
    total: int
    receipts: int
    by_staff: list[StaffTotal]
    payments: list[CashRow]


@router.get("/members/{member_id}/renewal")
def renewal_options(ctx: Desk, member_id: UUID) -> RenewalOptions:
    member = ctx.one(
        "select plan_id, balance from member_overview where gym_id = :gym and id = :id",
        id=member_id,
    )
    starts_on = service.renewal_start(ctx, member_id)
    plans = ctx.all(
        "select * from plans where gym_id = :gym and archived_at is null order by fee, name"
    )
    for plan in plans:
        plan["expires_on"] = last_day(starts_on, plan["duration_value"], plan["duration_unit"])
    return RenewalOptions(
        starts_on=starts_on,
        current_plan_id=member["plan_id"],
        is_new=member["plan_id"] is None,
        owed=member["balance"],
        plans=plans,
    )


@router.post("/members/{member_id}/memberships", status_code=201)
def add_membership(ctx: Desk, member_id: UUID, body: NewMembership) -> Saved:
    """Starts or renews a membership, and takes the cash for it in the same step."""
    member = service.lock_member(ctx, member_id)
    if ctx.value("select 1 from memberships where gym_id = :gym and id = :key", key=body.key):
        payment = ctx.value(
            "select id from payments where gym_id = :gym and idempotency_key = :key", key=body.key
        )
        return Saved(payment_id=payment)
    service.add_membership(
        ctx,
        body.key,
        member_id,
        body.plan_id,
        body.starts_on,
        body.with_admission,
        body.discount,
        body.discount_reason,
    )
    if not body.amount_received:
        return Saved()
    return Saved(payment_id=service.record_payment(ctx, member, body.amount_received, body.key))


@router.post("/members/{member_id}/payments", status_code=201)
def take_payment(ctx: Desk, member_id: UUID, body: NewPayment) -> Saved:
    member = service.lock_member(ctx, member_id)
    return Saved(payment_id=service.record_payment(ctx, member, body.amount, body.key))


@router.post("/payments/{payment_id}/void", status_code=204)
def void_payment(ctx: Owner, payment_id: UUID, body: WithReason) -> None:
    ctx.one(
        "update payments set voided_at = now(), void_reason = :reason"
        " where gym_id = :gym and id = :id returning id",
        id=payment_id,
        reason=body.reason,
    )
    ctx.audit("payment_voided", "payment", payment_id, reason=body.reason)


@router.post("/members/{member_id}/charges", status_code=201)
def add_charge(ctx: Desk, member_id: UUID, body: NewCharge) -> dict[str, UUID]:
    service.lock_member(ctx, member_id)
    if ctx.value(
        "select 1 from charges where gym_id = :gym and id = :key and member_id = :member",
        key=body.key,
        member=member_id,
    ):
        return {"id": body.key}
    charge_id = service.add_charge(
        ctx,
        member_id,
        body.kind,
        body.amount,
        body.due_on or today(),
        description=body.description,
        key=body.key,
    )
    ctx.audit("charge_added", "charge", charge_id, amount=body.amount, kind=body.kind)
    return {"id": charge_id}


@router.post("/charges/{charge_id}/discount", status_code=204)
def give_discount(ctx: Owner, charge_id: UUID, body: Discount) -> None:
    charge = ctx.one("select amount from charges where gym_id = :gym and id = :id", id=charge_id)
    if body.amount > charge["amount"]:
        raise AppError(422, "The discount is more than the charge.")
    ctx.run(
        "update charges set discount_amount = :amount, discount_reason = :reason"
        " where gym_id = :gym and id = :id",
        id=charge_id,
        **body.model_dump(),
    )
    ctx.audit("discount_given", "charge", charge_id, **body.model_dump())


@router.post("/charges/{charge_id}/void", status_code=204)
def void_charge(ctx: Owner, charge_id: UUID, body: WithReason) -> None:
    ctx.one(
        "update charges set voided_at = now(), void_reason = :reason"
        " where gym_id = :gym and id = :id returning id",
        id=charge_id,
        reason=body.reason,
    )
    ctx.audit("charge_voided", "charge", charge_id, reason=body.reason)


@router.post("/memberships/{membership_id}/cancel", status_code=204)
def cancel_membership(ctx: Owner, membership_id: UUID, body: WithReason) -> None:
    """Cancels a membership and voids the charges nobody has paid towards. There are no refunds."""
    service.find_membership(ctx, membership_id)
    ctx.run(
        "update memberships set cancelled_at = now(), cancel_reason = :reason"
        " where gym_id = :gym and id = :id",
        id=membership_id,
        reason=body.reason,
    )
    voided = ctx.run(
        "update charges set voided_at = now(), void_reason = 'Membership cancelled'"
        " where gym_id = :gym and id in (select id from open_charges"
        "   where gym_id = :gym and membership_id = :id and paid = 0)",
        id=membership_id,
    ).rowcount
    ctx.audit(
        "membership_cancelled",
        "membership",
        membership_id,
        reason=body.reason,
        voided_charges=voided,
    )


@router.post("/memberships/{membership_id}/freeze", status_code=201)
def freeze_membership(ctx: Desk, membership_id: UUID, body: NewFreeze) -> dict[str, int]:
    return service.freeze(ctx, membership_id, **body.model_dump())


@router.get("/memberships/{membership_id}/freeze")
def preview_freeze(
    ctx: Desk, membership_id: UUID, starts_on: date, ends_on: date
) -> dict[str, int]:
    """How many booked sessions this freeze would cancel. Saves nothing."""
    sessions = ctx.one(
        "select app.sessions_between(member_id, :starts_on, :ends_on) as sessions"
        " from memberships where gym_id = :gym and id = :id",
        id=membership_id,
        starts_on=starts_on,
        ends_on=ends_on,
    )
    return sessions


@router.post("/freezes/{freeze_id}/end")
def end_freeze(ctx: Desk, freeze_id: UUID) -> dict[str, int]:
    return {"days_given_back": service.end_freeze(ctx, freeze_id)}


def read_receipt(ctx: Context, payment_id: UUID) -> dict:
    receipt = ctx.one(
        "select p.id, p.receipt_no, p.amount, p.received_at, p.voided_at, p.void_reason,"
        " p.import_batch_id is not null as imported,"
        " u.full_name as received_by, m.full_name as member_name, m.balance,"
        " g.name as gym_name, g.address as gym_address, g.phone as gym_phone"
        " from payments p join member_overview m on m.gym_id = p.gym_id and m.id = p.member_id"
        " join gyms g on g.id = p.gym_id left join users u on u.id = p.received_by"
        " where p.gym_id = :gym and p.id = :id",
        "This receipt was not found.",
        id=payment_id,
    )
    receipt["lines"] = ctx.all(
        "select c.kind, c.description, a.amount from payment_allocations a"
        " join charges c on c.gym_id = a.gym_id and c.id = a.charge_id"
        " where a.gym_id = :gym and a.payment_id = :id order by c.due_on, c.created_at",
        id=payment_id,
    )
    return receipt


@router.get("/receipts/{payment_id}")
def receipt(ctx: Desk, payment_id: UUID) -> Receipt:
    return read_receipt(ctx, payment_id)


@router.get("/me/receipts/{payment_id}")
def my_receipt(ctx: Member, payment_id: UUID) -> Receipt:
    """The database shows a member only their own payments."""
    return read_receipt(ctx, payment_id)


@router.get("/cash")
def cash_day(ctx: Desk, day: date | None = None, until: date | None = None) -> CashDay:
    """Receipts of one or more days. Staff see their own for today; the owner sees everyone's."""
    day = day or today()
    until = until or day
    if not timedelta(0) <= until - day <= timedelta(days=31):
        raise AppError(422, "Choose up to one month, with the first day before the last.")
    if ctx.role != "owner" and (day, until) != (today(), today()):
        raise AppError(403, "Staff can see today's cash only.")
    payments = ctx.all(
        "select p.id, p.receipt_no, p.amount, p.received_at, p.voided_at, p.member_id,"
        " p.received_by as staff_id, u.full_name as staff_name, m.full_name as member_name"
        " from payments p join members m on m.gym_id = p.gym_id and m.id = p.member_id"
        " left join users u on u.id = p.received_by"
        " where p.gym_id = :gym and p.import_batch_id is null"
        " and p.received_at >= cast(:day as date)::timestamp at time zone 'Asia/Karachi'"
        " and p.received_at < (cast(:until as date) + 1)::timestamp at time zone 'Asia/Karachi'"
        " and (:everyone or p.received_by = :user) order by p.receipt_no desc",
        day=day,
        until=until,
        everyone=ctx.role == "owner",
        user=ctx.user_id,
    )
    counted = [p for p in payments if not p["voided_at"]]
    staff: dict[UUID, StaffTotal] = {}
    for payment in counted:
        row = staff.setdefault(
            payment["staff_id"],
            StaffTotal(staff_name=payment["staff_name"] or "–", amount=0, receipts=0),
        )
        row.amount += payment["amount"]
        row.receipts += 1
    return CashDay(
        day=day,
        until=until,
        total=sum(p["amount"] for p in counted),
        receipts=len(counted),
        by_staff=list(staff.values()),
        payments=payments,
    )
