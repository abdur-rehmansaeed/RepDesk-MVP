"""Asking for a personal trainer: request, pay at the desk, then the owner approves one month."""

from datetime import date, datetime
from typing import Literal
from uuid import UUID

from fastapi import APIRouter
from pydantic import BaseModel

from app.core.errors import AppError
from app.core.permissions import Anyone, Member, Owner, Requester
from app.core.tenancy import Context
from app.core.values import Reason
from app.modules.booking.router import refusal, settings_of, state_of

router = APIRouter(prefix="/gyms/{slug}/training-requests", tags=["training"])


class TrainingRequest(BaseModel):
    id: UUID
    member_id: UUID
    member_name: str
    coach_id: UUID
    coach_name: str
    status: Literal["waiting_payment", "waiting_approval", "approved", "rejected", "withdrawn"]
    fee_paid: bool
    fee: int | None  # amounts are empty for a coach
    paid: int | None
    starts_on: date | None
    ends_on: date | None
    reject_reason: str | None
    requested_at: datetime | None  # none for the older booking that a migration approved
    decided_at: datetime | None = None


class NewRequest(BaseModel):
    coach_id: UUID
    member_id: UUID | None = None  # members always ask for themselves


class Rejection(BaseModel):
    reason: Reason


@router.get("")
def list_requests(ctx: Anyone) -> list[TrainingRequest]:
    """The desk sees all, a coach and a member their own. Those waiting come first."""
    return ctx.all(
        "select * from app.training_list()"
        " order by status not in ('waiting_payment', 'waiting_approval'),"
        " requested_at desc nulls last limit 200"
    )


@router.post("", status_code=201)
def request_training(ctx: Requester, body: NewRequest) -> dict[str, UUID]:
    """Adds the coach's monthly fee to the dues. Nothing can be booked until the owner approves."""
    state = state_of(ctx, body.member_id)
    reason = refusal(ctx, state, settings_of(ctx))
    if reason:
        raise AppError(409, reason)
    made = ctx.value(
        "select app.request_training(:member, :coach)", member=state["id"], coach=body.coach_id
    )
    ctx.audit("training_requested", "training_request", made, coach_id=body.coach_id)
    return {"id": made}


def find_request(ctx: Context, request_id: UUID) -> None:
    ctx.one(
        "select id from app.training_list() where id = :id",
        "This request was not found.",
        id=request_id,
    )


@router.post("/{request_id}/approve", status_code=204)
def approve(ctx: Owner, request_id: UUID) -> None:
    """The database checks the owner and the payment again, and sets the month."""
    find_request(ctx, request_id)
    ctx.run("select app.approve_training(:id)", id=request_id)
    ctx.audit("training_approved", "training_request", request_id)


@router.post("/{request_id}/reject", status_code=204)
def reject(ctx: Owner, request_id: UUID, body: Rejection) -> None:
    find_request(ctx, request_id)
    ctx.run("select app.reject_training(:id, :reason)", id=request_id, reason=body.reason)
    ctx.audit("training_rejected", "training_request", request_id, reason=body.reason)


@router.post("/{request_id}/withdraw", status_code=204)
def withdraw(ctx: Member, request_id: UUID) -> None:
    """Only the member's own request, and only while nothing is paid. Its fee is voided."""
    find_request(ctx, request_id)
    ctx.run("select app.withdraw_training(:id)", id=request_id)
    ctx.audit("training_withdrawn", "training_request", request_id)
