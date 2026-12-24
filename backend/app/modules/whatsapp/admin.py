"""The superadmin connects each gym's own WhatsApp number. Secrets go in and never come back out."""

import secrets
from datetime import datetime
from typing import Annotated
from uuid import UUID, uuid4

from fastapi import APIRouter
from pydantic import BaseModel, SecretStr, StringConstraints

from app.core.config import settings
from app.core.errors import AppError
from app.core.permissions import Superadmin
from app.core.secrets import decrypt, encrypt
from app.core.tenancy import Context
from app.core.values import Phone
from app.modules.whatsapp import meta
from app.modules.whatsapp.messages import TEMPLATES

router = APIRouter(prefix="/admin/gyms/{gym_id}/whatsapp", tags=["superadmin: WhatsApp"])

MetaId = Annotated[str, StringConstraints(strip_whitespace=True, pattern=r"^[0-9]{5,30}$")]
Pin = Annotated[str, StringConstraints(pattern=r"^[0-9]{6}$")]


class MetaApp(BaseModel):
    app_id: MetaId
    app_secret: SecretStr


class Connect(BaseModel):
    waba_id: MetaId
    phone_number_id: MetaId
    access_token: SecretStr
    pin: Pin | None = None


class NewToken(BaseModel):
    access_token: SecretStr


class TestMessage(BaseModel):
    phone: Phone


class TemplateRow(BaseModel):
    purpose: str
    body: str
    status: str
    rejection_reason: str | None


class Connection(BaseModel):
    id: UUID
    waba_id: str
    phone_number_id: str
    status: str
    display_name: str | None
    display_phone: str | None
    quality_rating: str | None
    messaging_limit: str | None
    last_verified_at: datetime | None
    token_expires_at: datetime | None
    first_webhook_at: datetime | None
    disconnected_at: datetime | None
    disconnected_by: str | None


class Summary(BaseModel):
    practice: bool
    app_id: str | None
    connection: Connection | None
    webhook_url: str | None = None
    verify_token: str | None = None
    test_status: str | None = None
    templates: list[TemplateRow]


def refuse(error: meta.SendError) -> AppError:
    return AppError(422, f"Meta said: {error.message}")


def live_account(ctx: Context) -> dict:
    return ctx.one(
        "select a.*, m.meta_app_id as app_id, m.app_secret_encrypted from whatsapp_accounts a"
        " join meta_apps m on m.id = a.meta_app_id"
        " where a.gym_id = :gym and a.disconnected_at is null",
        "WhatsApp is not connected.",
    )


@router.get("")
def summary(ctx: Superadmin) -> Summary:
    app_id = ctx.value("select meta_app_id from meta_apps where gym_id = :gym")
    account = ctx.first(
        "select a.*, u.full_name as disconnected_by from whatsapp_accounts a"
        " left join users u on u.id = a.disconnected_by where a.gym_id = :gym"
        " order by a.disconnected_at is null desc, a.created_at desc limit 1"
    )
    result = Summary(
        practice=meta.practising(),
        app_id=app_id,
        connection=account and Connection(**without_secrets(account)),
        templates=ctx.all(
            "select purpose, body, status, rejection_reason from message_templates"
            " where gym_id = :gym and purpose <> 'password_reset' order by created_at, purpose"
        ),
    )
    if account and not account["disconnected_at"]:
        result.webhook_url = f"{settings.api_url}/webhooks/whatsapp/{account['id']}"
        result.verify_token = account["verify_token"]
        result.test_status = ctx.value("select app.test_message_status(:gym)")
    return result


def without_secrets(account: dict) -> dict:
    return {k: v for k, v in account.items() if not k.endswith("_encrypted")}


@router.put("/app", status_code=204)
def save_app(ctx: Superadmin, body: MetaApp) -> None:
    secret = body.app_secret.get_secret_value().strip()
    if len(secret) < 8:
        raise AppError(422, "Enter the app secret.")
    ctx.run(
        "insert into meta_apps (gym_id, meta_app_id, app_secret_encrypted)"
        " values (:gym, :app, :secret) on conflict (gym_id) do update"
        " set meta_app_id = excluded.meta_app_id,"
        " app_secret_encrypted = excluded.app_secret_encrypted",
        app=body.app_id,
        secret=encrypt(secret),
    )
    ctx.audit("whatsapp_app_saved", "gym", ctx.gym_id)


@router.post("/connect", status_code=204)
def connect(ctx: Superadmin, body: Connect) -> None:
    """Checks everything first. If any check fails nothing is saved."""
    app = ctx.one(
        "select * from meta_apps where gym_id = :gym for update", "Save the gym's Meta app first."
    )
    if ctx.value("select 1 from whatsapp_accounts where gym_id = :gym and disconnected_at is null"):
        raise AppError(409, "This gym is already connected. Disconnect it first.")
    if ctx.value(
        "select 1 from whatsapp_accounts where phone_number_id = :id and disconnected_at is null",
        id=body.phone_number_id,
    ):
        raise AppError(409, "This number is already connected to another gym.")
    token = body.access_token.get_secret_value().strip()
    client = meta.connect(token)
    try:
        expires = client.check_token(app["meta_app_id"], decrypt(app["app_secret_encrypted"]))
        number = client.read_number(body.waba_id, body.phone_number_id)
        if not number["registered"]:
            if not body.pin:
                raise AppError(
                    422, "Enter a 6-digit PIN to register this number.", code="needs_pin"
                )
            client.register(body.phone_number_id, body.pin)
        client.subscribe(body.waba_id)
    except meta.SendError as error:
        raise refuse(error) from None
    account_id = uuid4()
    ctx.run(
        "insert into whatsapp_accounts (id, gym_id, meta_app_id, waba_id, phone_number_id,"
        " access_token_encrypted, verify_token, status, display_name, display_phone,"
        " quality_rating, messaging_limit, last_verified_at, token_expires_at)"
        " values (:id, :gym, :app, :waba, :number, :token, :verify, 'connected', :display_name,"
        " :display_phone, :quality_rating, :messaging_limit, now(), :expires)",
        id=account_id,
        app=app["id"],
        waba=body.waba_id,
        number=body.phone_number_id,
        token=encrypt(token),
        verify=secrets.token_urlsafe(24),
        expires=expires,
        **{k: v for k, v in number.items() if k != "registered"},
    )
    make_templates(ctx, client, body.waba_id)
    ctx.run("select app.hold_messages(:gym, false)")
    ctx.audit("whatsapp_connected", "whatsapp_account", account_id)


def make_templates(ctx: Context, client: meta.Meta, waba_id: str) -> None:
    """Creates each missing template and refreshes approvals. One failure does not undo the rest."""
    try:
        existing = client.list_templates(waba_id)
    except meta.SendError:
        existing = {}
    rows = []
    for purpose, template in TEMPLATES.items():
        name = f"repdesk_{purpose}_v1"
        try:
            found = existing.get(name) or client.create_template(
                waba_id, name, template.body, template.example
            )
            status, reason = found.get("status", "PENDING").lower(), found.get("rejected_reason")
        except meta.SendError as error:
            found, status, reason = {}, "draft", error.message
        rows.append(
            {
                "purpose": purpose,
                "name": name,
                "body": template.body,
                "meta_template_id": found.get("id"),
                "status": status if status in ("approved", "rejected", "draft") else "pending",
                "rejection_reason": None if reason in (None, "NONE") else reason[:300],
            }
        )
    ctx.run(
        "insert into message_templates (gym_id, purpose, language, name, body,"
        " meta_template_id, status, rejection_reason)"
        " select :gym, purpose, 'en', name, body, meta_template_id, status, rejection_reason"
        " from jsonb_to_recordset(cast(:rows as jsonb) -> 'rows') as r (purpose text, name text,"
        " body text, meta_template_id text, status text, rejection_reason text)"
        " on conflict (gym_id, purpose, language) do update set name = excluded.name,"
        " body = excluded.body, meta_template_id = excluded.meta_template_id,"
        " status = excluded.status, rejection_reason = excluded.rejection_reason",
        rows={"rows": rows},
    )


def check(ctx: Context, account: dict, token: str) -> None:
    client = meta.connect(token)
    try:
        expires = client.check_token(account["app_id"], decrypt(account["app_secret_encrypted"]))
        number = client.read_number(account["waba_id"], account["phone_number_id"])
    except meta.SendError as error:
        raise refuse(error) from None
    ctx.run(
        "update whatsapp_accounts set status = 'connected', last_verified_at = now(),"
        " token_expires_at = :expires, access_token_encrypted = :token,"
        " display_name = :display_name, display_phone = :display_phone,"
        " quality_rating = :quality_rating, messaging_limit = :messaging_limit where id = :id",
        id=account["id"],
        expires=expires,
        token=encrypt(token),
        **{k: v for k, v in number.items() if k != "registered"},
    )
    make_templates(ctx, client, account["waba_id"])


@router.post("/verify", status_code=204)
def verify(ctx: Superadmin) -> None:
    account = live_account(ctx)
    check(ctx, account, decrypt(account["access_token_encrypted"]))
    ctx.audit("whatsapp_verified", "whatsapp_account", account["id"])


@router.post("/token", status_code=204)
def replace_token(ctx: Superadmin, body: NewToken) -> None:
    account = live_account(ctx)
    check(ctx, account, body.access_token.get_secret_value().strip())
    ctx.audit("whatsapp_token_replaced", "whatsapp_account", account["id"])


@router.post("/test", status_code=204)
def send_test(ctx: Superadmin, body: TestMessage) -> None:
    """Uses the sample template that Meta gives every account."""
    account = live_account(ctx)
    client = meta.connect(decrypt(account["access_token_encrypted"]))
    try:
        wa_id = client.send_template(
            account["phone_number_id"], body.phone, "hello_world", [], "en_US"
        )
    except meta.SendError as error:
        raise refuse(error) from None
    ctx.run("select app.add_test_message(:gym, :phone, :wa_id)", phone=body.phone, wa_id=wa_id)
    ctx.audit("whatsapp_test_sent", "whatsapp_account", account["id"])


@router.post("/disconnect", status_code=204)
def disconnect(ctx: Superadmin) -> None:
    account = live_account(ctx)
    ctx.run(
        "update whatsapp_accounts set status = 'disconnected', disconnected_at = now(),"
        " disconnected_by = :user where id = :id",
        id=account["id"],
        user=ctx.user_id,
    )
    ctx.run("select app.hold_messages(:gym, true)")
    ctx.audit("whatsapp_disconnected", "whatsapp_account", account["id"])
