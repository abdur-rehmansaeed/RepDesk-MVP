"""The text of every WhatsApp message. No message holds a link or a password."""

from dataclasses import dataclass
from datetime import date
from uuid import UUID

from app.core.tenancy import Context


@dataclass
class Template:
    body: str
    example: list[str]  # Meta wants sample values when it reviews a template


STOP = " Reply STOP to stop these messages."
VISIT = " Please visit the desk to renew." + STOP

TEMPLATES = {
    "welcome": Template(
        "Hi {{1}}, welcome to {{2}}. Your {{3}} membership is active until {{4}}. "
        "Ask the desk for your sign-in details." + STOP,
        ["Ali", "Iron House", "Monthly", "31 Jan 2027"],
    ),
    "before_expiry": Template(
        "Hi {{1}}, your {{2}} membership at {{3}} ends on {{4}}." + VISIT,
        ["Ali", "Monthly", "Iron House", "31 Jan 2027"],
    ),
    "on_expiry": Template(
        "Hi {{1}}, your {{2}} membership at {{3}} ends today, {{4}}." + VISIT,
        ["Ali", "Monthly", "Iron House", "31 Jan 2027"],
    ),
    "after_expiry": Template(
        "Hi {{1}}, your {{2}} membership at {{3}} ended on {{4}}." + VISIT,
        ["Ali", "Monthly", "Iron House", "31 Jan 2027"],
    ),
    "overdue": Template(
        "Hi {{1}}, your fee of Rs {{2}} at {{3}} was due on {{4}}. Please pay at the desk." + STOP,
        ["Ali", "4,000", "Iron House", "1 Jan 2027"],
    ),
    "partial_dues": Template(
        "Hi {{1}}, Rs {{2}} of your fee at {{3}} is still due since {{4}}."
        " Please pay at the desk." + STOP,
        ["Ali", "1,500", "Iron House", "1 Jan 2027"],
    ),
    "receipt": Template(
        "Hi {{1}}, {{2}} received Rs {{3}} in cash. Receipt number {{4}}. Balance due: Rs {{5}}."
        " Thank you.",
        ["Ali", "Iron House", "2,500", "118", "1,500"],
    ),
}


def fill(body: str, values: list[str]) -> str:
    for number, value in enumerate(values, 1):
        body = body.replace(f"{{{{{number}}}}}", value)
    return body


def show_date(value: date) -> str:
    return f"{value.day} {value:%b %Y}"


def queue(ctx: Context, member_id: UUID, purpose: str, values: list[str], key: str) -> bool:
    """Writes a message to send, in the same transaction as the change it is about."""
    return ctx.value(
        "select app.queue_message(:member, :purpose, :params, :key)",
        member=member_id,
        purpose=purpose,
        params={"values": values},
        key=key,
    )


def queue_receipt(ctx: Context, payment_id: UUID) -> None:
    row = ctx.one(
        "select p.member_id, p.amount, p.receipt_no, m.full_name, m.balance, g.name as gym"
        " from payments p join member_overview m on m.gym_id = p.gym_id and m.id = p.member_id"
        " join gyms g on g.id = p.gym_id where p.gym_id = :gym and p.id = :id",
        id=payment_id,
    )
    values = [row["full_name"], row["gym"], f"{row['amount']:,}", str(row["receipt_no"])]
    queue(
        ctx,
        row["member_id"],
        "receipt",
        [*values, f"{row['balance']:,}"],
        f"receipt:{payment_id}",
    )


def queue_welcome(ctx: Context, member_id: UUID) -> None:
    row = ctx.one(
        "select m.full_name, m.plan_name, m.expires_on, g.name as gym from member_overview m"
        " join gyms g on g.id = m.gym_id where m.gym_id = :gym and m.id = :id",
        id=member_id,
    )
    values = [row["full_name"], row["gym"], row["plan_name"], show_date(row["expires_on"])]
    queue(ctx, member_id, "welcome", values, f"welcome:{member_id}")
