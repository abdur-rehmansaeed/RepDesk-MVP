"""The superadmin's gyms: onboarding, billing, suspension and support access."""

import secrets
from datetime import date, datetime, timedelta
from typing import Annotated
from uuid import UUID, uuid4

from fastapi import APIRouter
from pydantic import BaseModel, Field, field_validator, model_validator

from app.core import auth
from app.core.errors import AppError
from app.core.permissions import Superadmin
from app.core.values import Email, Name, Note, Rupees
from app.modules.accounts.service import create_account, reset_password

router = APIRouter(prefix="/admin/gyms", tags=["superadmin: gyms"])

DueDay = Annotated[int, Field(ge=1, le=28)]

# Days before or after expiry, or after a due date. The last two start switched off.
DEFAULT_REMINDERS = [
    ("expiry", -2, True),
    ("expiry", 0, True),
    ("expiry", 3, True),
    ("overdue", 3, False),
    ("partial_dues", 3, False),
]


class GymRow(BaseModel):
    id: UUID
    name: str
    slug: str
    status: str
    owner_name: str | None
    owner_last_sign_in: datetime | None
    monthly_fee: int
    overdue_invoices: int
    whatsapp_status: str
    support_until: datetime | None


class Invoice(BaseModel):
    id: UUID
    period_month: date
    amount: int
    due_on: date
    received_at: datetime | None
    note: str | None


class GymDetail(GymRow):
    owner_id: UUID | None
    owner_email: str | None
    due_day: int
    ai_monthly_tokens: int
    created_at: datetime
    invoices: list[Invoice]


class NewGym(BaseModel):
    name: Name
    owner_name: Name
    owner_email: Email
    monthly_fee: Rupees = 5000
    due_day: DueDay = 5


class NewLogin(BaseModel):
    id: UUID
    login: str
    temp_password: str


class Billing(BaseModel):
    monthly_fee: Rupees
    due_day: DueDay
    ai_monthly_tokens: Annotated[int, Field(ge=0, le=1_000_000_000)]


class NewInvoice(BaseModel):
    period_month: date
    amount: Annotated[int, Field(ge=1, le=10_000_000)]
    due_on: date

    @field_validator("period_month")
    @classmethod
    def first_day(cls, value: date) -> date:
        return value.replace(day=1)

    @model_validator(mode="after")
    def check(self):
        if not self.period_month <= self.due_on <= self.period_month + timedelta(days=366):
            raise ValueError("The due date must be in the invoice's month or up to a year later.")
        return self


class Received(BaseModel):
    received: bool
    note: Note | None = None


class OwnerEmail(BaseModel):
    email: Email


class SupportAccess(BaseModel):
    open: bool


GYMS = """
    select g.id, g.name, g.slug, g.status, g.created_at,
      case when g.support_access_until > now() then g.support_access_until end as support_until,
      o.id as owner_id, o.full_name as owner_name, o.email as owner_email,
      o.last_sign_in_at as owner_last_sign_in,
      a.monthly_fee, a.due_day, a.ai_monthly_tokens,
      (select count(*) from saas_invoices i where i.gym_id = g.id and i.received_at is null
        and i.due_on < app.today()) as overdue_invoices,
      coalesce((select w.status from whatsapp_accounts w where w.gym_id = g.id
        order by w.disconnected_at is null desc, w.created_at desc limit 1), 'not_connected')
        as whatsapp_status
    from gyms g
    join gym_accounts a on a.gym_id = g.id
    left join gym_users gu on gu.gym_id = g.id and gu.role = 'owner' and gu.is_active
    left join users o on o.id = gu.user_id
"""


@router.get("")
def list_gyms(ctx: Superadmin) -> list[GymRow]:
    return ctx.all(f"{GYMS} order by lower(g.name), g.created_at")


@router.post("", status_code=201)
def create_gym(ctx: Superadmin, body: NewGym) -> NewLogin:
    gym_id, branch_id = uuid4(), uuid4()
    ctx.run("insert into gyms (id, name) values (:id, :name)", id=gym_id, name=body.name)
    ctx.run(
        "insert into branches (id, gym_id, name) values (:id, :gym_id, 'Main')",
        id=branch_id,
        gym_id=gym_id,
    )
    ctx.run("insert into gym_settings (gym_id) values (:gym_id)", gym_id=gym_id)
    ctx.run(
        "update gym_accounts set monthly_fee = :fee, due_day = :day where gym_id = :gym_id",
        fee=body.monthly_fee,
        day=body.due_day,
        gym_id=gym_id,
    )
    ctx.run(
        "insert into signup_links (gym_id, branch_id, code) values (:gym_id, :branch, :code)",
        gym_id=gym_id,
        branch=branch_id,
        code=secrets.token_hex(5),
    )
    ctx.run(
        "insert into reminder_rules (gym_id, trigger, offset_days, send_time, language, is_on)"
        " select :gym_id, t, d, '10:00', 'en', o"
        " from unnest(cast(:triggers as text[]), cast(:days as int[]), cast(:on as bool[]))"
        " as rule (t, d, o)",
        gym_id=gym_id,
        triggers=[rule[0] for rule in DEFAULT_REMINDERS],
        days=[rule[1] for rule in DEFAULT_REMINDERS],
        on=[rule[2] for rule in DEFAULT_REMINDERS],
    )
    ctx.audit("gym_created", "gym", gym_id)
    _, password = create_account(ctx, gym_id, "owner", body.owner_name, body.owner_email)
    return NewLogin(id=gym_id, login=body.owner_email, temp_password=password)


@router.get("/{gym_id}")
def read_gym(ctx: Superadmin) -> GymDetail:
    gym = ctx.one(f"{GYMS} where g.id = :gym")
    gym["invoices"] = ctx.all(
        "select id, period_month, amount, due_on, received_at, note from saas_invoices"
        " where gym_id = :gym order by period_month desc"
    )
    return gym


@router.put("/{gym_id}/billing", status_code=204)
def change_billing(ctx: Superadmin, body: Billing) -> None:
    ctx.run(
        "update gym_accounts set monthly_fee = :monthly_fee, due_day = :due_day,"
        " ai_monthly_tokens = :ai_monthly_tokens where gym_id = :gym",
        **body.model_dump(),
    )
    ctx.audit("billing_changed", "gym", ctx.gym_id, **body.model_dump())


@router.post("/{gym_id}/invoices", status_code=204)
def create_invoice(ctx: Superadmin, body: NewInvoice) -> None:
    """By hand only. A second press is refused, because a gym has one invoice a month."""
    invoice_id = uuid4()
    ctx.run(
        "insert into saas_invoices (id, gym_id, period_month, amount, due_on)"
        " values (:id, :gym, :period_month, :amount, :due_on)",
        id=invoice_id,
        **body.model_dump(),
    )
    ctx.audit("invoice_created", "saas_invoice", invoice_id, amount=body.amount)


@router.post("/{gym_id}/invoices/{invoice_id}/received", status_code=204)
def mark_received(ctx: Superadmin, invoice_id: UUID, body: Received) -> None:
    ctx.one(
        "update saas_invoices set note = coalesce(:note, note),"
        " received_at = case when :received then now() end,"
        " received_by = case when :received then cast(:user as uuid) end"
        " where gym_id = :gym and id = :id returning id",
        id=invoice_id,
        note=body.note,
        received=body.received,
        user=ctx.user_id,
    )
    action = "invoice_received" if body.received else "invoice_reopened"
    ctx.audit(action, "saas_invoice", invoice_id)


@router.post("/{gym_id}/suspend", status_code=204)
def suspend(ctx: Superadmin) -> None:
    ctx.run("update gyms set status = 'suspended', suspended_at = now() where id = :gym")
    ctx.audit("gym_suspended", "gym", ctx.gym_id)


@router.post("/{gym_id}/reactivate", status_code=204)
def reactivate(ctx: Superadmin) -> None:
    ctx.run("update gyms set status = 'active', suspended_at = null where id = :gym")
    ctx.audit("gym_reactivated", "gym", ctx.gym_id)


@router.post("/{gym_id}/support", status_code=204)
def support_access(ctx: Superadmin, body: SupportAccess) -> None:
    """Opens the gym's member data for 24 hours, or closes it. The database logs both."""
    ctx.run(
        "update gyms set support_access_until ="
        " case when :open then now() + interval '24 hours' else now() end where id = :gym",
        open=body.open,
    )


@router.put("/{gym_id}/owner/email", status_code=204)
def change_owner_email(ctx: Superadmin, body: OwnerEmail) -> None:
    """The owner signs in with the new email. Their password stays."""
    auth_id = ctx.value("select app.change_owner_email(:gym, :email)", email=body.email)
    ctx.audit("owner_email_changed", "gym", ctx.gym_id)
    if auth_id:  # last, because it is outside this transaction
        auth.set_email(auth_id, body.email)


@router.post("/{gym_id}/owner/reset-password")
def reset_owner_password(ctx: Superadmin) -> NewLogin:
    owner = ctx.one(f"{GYMS} where g.id = :gym")
    if not owner["owner_id"]:
        raise AppError(404, "This gym has no owner.")
    password = reset_password(ctx, owner["owner_id"])
    return NewLogin(id=ctx.gym_id, login=owner["owner_email"], temp_password=password)
