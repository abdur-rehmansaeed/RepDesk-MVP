"""What the gym sees: its messages, reminder rules, and sending a reminder now."""

from datetime import datetime, time
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Query
from pydantic import BaseModel, Field, model_validator

from app.core.errors import AppError
from app.core.permissions import Desk, Owner
from app.core.tenancy import Context
from app.core.values import show_time, today
from app.modules.whatsapp import messages, meta

router = APIRouter(prefix="/gyms/{slug}", tags=["messages"])

PAGE = 50


class Message(BaseModel):
    id: UUID
    member_id: UUID | None
    member_name: str | None
    to_phone: str | None
    purpose: str
    text: str
    status: str
    last_error: str | None
    is_free_reply: bool | None
    created_at: datetime
    sent_at: datetime | None
    can_retry: bool


class MessageList(BaseModel):
    connection: str
    practice: bool
    free_this_month: int
    paid_this_month: int
    failed: int
    total: int
    page_size: int
    items: list[Message]


class RuleBody(BaseModel):
    trigger: Literal["expiry", "overdue", "partial_dues"]
    offset_days: Annotated[int, Field(ge=-60, le=60)]
    send_time: time
    is_on: bool = True

    @model_validator(mode="after")
    def possible(self):
        if self.trigger != "expiry" and self.offset_days < 1:
            raise ValueError("Reminders about dues go out 1 or more days after the due date.")
        return self


class Rule(RuleBody):
    id: UUID


@router.get("/messages")
def list_messages(
    ctx: Desk,
    status: Literal["all", "waiting", "sent", "failed"] = "all",
    page: Annotated[int, Query(ge=1)] = 1,
) -> MessageList:
    where = {
        "all": "true",
        "waiting": "o.status in ('queued', 'held', 'sending')",
        "sent": "o.status in ('sent', 'delivered', 'read')",
        "failed": "o.status = 'failed' and o.purpose <> 'test'",
    }[status]
    totals = ctx.one(
        "select app.whatsapp_status(:gym) as connection,"
        " count(*) filter (where is_free_reply and sent_at >= m.start) as free_this_month,"
        " count(*) filter (where not is_free_reply and sent_at >= m.start) as paid_this_month,"
        " count(*) filter (where status = 'failed' and purpose <> 'test') as failed"
        " from outbox, (select date_trunc('month', app.today())::timestamp"
        "   at time zone 'Asia/Karachi' as start) m where gym_id = :gym"
    )
    rows = ctx.all(
        "select o.*, m.full_name as member_name, t.body, count(*) over () as total,"
        " o.status = 'failed' and app.can_send_again(o.id) as can_retry from outbox o"
        " left join members m on m.gym_id = o.gym_id and m.id = o.member_id"
        " left join message_templates t on t.gym_id = o.gym_id and t.id = o.template_id"
        f" where o.gym_id = :gym and {where}"
        " order by o.created_at desc, o.id limit :size offset :skip",
        size=PAGE,
        skip=(page - 1) * PAGE,
    )
    for row in rows:
        params = row["params"]
        row["text"] = params.get("text") or messages.fill(
            row["body"] or "", params.get("values", [])
        )
    return MessageList(
        **totals,
        practice=meta.practising(),
        total=rows[0]["total"] if rows else 0,
        page_size=PAGE,
        items=rows,
    )


@router.post("/messages/{message_id}/retry", status_code=204)
def retry(ctx: Desk, message_id: UUID) -> None:
    ctx.one("select id from outbox where gym_id = :gym and id = :id", id=message_id)
    if not ctx.value("select app.retry_message(:id)", id=message_id):
        raise AppError(
            409,
            "This message cannot be sent again. It is from an earlier day, or this person stopped"
            " messages.",
        )


@router.post("/members/{member_id}/remind", status_code=204)
def remind_now(ctx: Desk, member_id: UUID) -> None:
    """Sends one reminder now, about expiry or dues, at most once a day for each member."""
    member = ctx.one(
        "select m.*, g.name as gym,"
        " (select min(due_on) from open_charges o where o.gym_id = m.gym_id"
        "   and o.member_id = m.id and o.owed > 0) as owed_since,"
        " (select bool_or(paid > 0) from open_charges o where o.gym_id = m.gym_id"
        "   and o.member_id = m.id and o.owed > 0) as part_paid"
        " from member_overview m join gyms g on g.id = m.gym_id"
        " where m.gym_id = :gym and m.id = :id",
        id=member_id,
    )
    if not member["can_message"]:
        raise AppError(409, "This member has not agreed to WhatsApp messages, or sent STOP.")
    if ctx.value("select app.whatsapp_status(:gym)") != "connected":
        raise AppError(409, "WhatsApp is not connected. Contact RepDesk.")
    name, gym, plan = member["full_name"], member["gym"], member["plan_name"]
    if member["status"] in ("expiring", "grace", "expired"):
        days = (today() - member["expires_on"]).days
        purpose = "before_expiry" if days < 0 else "on_expiry" if days == 0 else "after_expiry"
        values = [name, plan, gym, messages.show_date(member["expires_on"])]
    elif member["balance"]:
        purpose = "partial_dues" if member["part_paid"] else "overdue"
        values = [name, f"{member['balance']:,}", gym, messages.show_date(member["owed_since"])]
    else:
        raise AppError(409, "This member's plan is running and nothing is due.")
    key = f"manual:{member_id}:{today()}"
    if not messages.queue(ctx, member_id, purpose, values, key):
        raise AppError(409, "A reminder was already sent to this member today.")
    ctx.audit("reminder_sent", "member", member_id)


@router.get("/reminders")
def list_rules(ctx: Desk) -> list[Rule]:
    return ctx.all(
        "select * from reminder_rules where gym_id = :gym"
        " order by array_position(array['expiry', 'overdue', 'partial_dues'], trigger), offset_days"
    )


def check_send_time(ctx: Context, rule: RuleBody) -> None:
    """A reminder at or after the time messages stop would never go out."""
    stop = ctx.value("select send_until from gym_settings where gym_id = :gym for share")
    if rule.is_on and rule.send_time >= stop:
        raise AppError(
            422, f"Messages stop at {show_time(stop)}, so choose an earlier time for this reminder."
        )


@router.post("/reminders", status_code=201)
def add_rule(ctx: Owner, body: RuleBody) -> dict[str, UUID]:
    check_send_time(ctx, body)
    rule_id = ctx.value(
        "insert into reminder_rules (gym_id, trigger, offset_days, send_time, language, is_on)"
        " values (:gym, :trigger, :offset_days, :send_time, 'en', :is_on) returning id",
        **body.model_dump(),
    )
    ctx.audit("reminder_rule_added", "reminder_rule", rule_id)
    return {"id": rule_id}


@router.put("/reminders/{rule_id}", status_code=204)
def change_rule(ctx: Owner, rule_id: UUID, body: RuleBody) -> None:
    check_send_time(ctx, body)
    ctx.one(
        "update reminder_rules set trigger = :trigger, offset_days = :offset_days,"
        " send_time = :send_time, is_on = :is_on where gym_id = :gym and id = :id returning id",
        id=rule_id,
        **body.model_dump(),
    )
    ctx.audit("reminder_rule_changed", "reminder_rule", rule_id, **body.model_dump(mode="json"))


@router.delete("/reminders/{rule_id}", status_code=204)
def delete_rule(ctx: Owner, rule_id: UUID) -> None:
    ctx.one("delete from reminder_rules where gym_id = :gym and id = :id returning id", id=rule_id)
    ctx.audit("reminder_rule_deleted", "reminder_rule", rule_id)
