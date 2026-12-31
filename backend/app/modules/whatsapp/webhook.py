"""Meta calls this for delivery statuses and incoming messages. Every call must be signed."""

import hashlib
import hmac
import json
import logging
import re
from datetime import UTC, datetime
from uuid import UUID

from fastapi import APIRouter, Query, Request, Response
from fastapi.concurrency import run_in_threadpool
from sqlalchemy import Connection, text

from app.core import db
from app.core.errors import AppError
from app.core.secrets import decrypt
from app.modules.whatsapp.messages import show_date

router = APIRouter(prefix="/webhooks/whatsapp", tags=["webhook"])
logger = logging.getLogger(__name__)

MAX_BYTES = 3 * 1024 * 1024  # Meta's own limit
STOPS = ("STOP", "PLEASE STOP", "STOP MESSAGES", "UNSUBSCRIBE")
DETAILS = "MY DETAILS"  # what the counter QR sends
SIGNUP = "NEW MEMBER SIGNUP"  # how the message from the public signup page starts


def secrets_of(conn: Connection, connection_id: UUID):
    row = conn.execute(text("select * from app.webhook_secrets(:id)"), {"id": connection_id})
    found = row.first()
    if not found:
        raise AppError(404, "Unknown connection.")
    return found


@router.get("/{connection_id}")
def confirm_address(
    connection_id: UUID,
    mode: str = Query("", alias="hub.mode"),
    token: str = Query("", alias="hub.verify_token"),
    challenge: str = Query("", alias="hub.challenge", max_length=200),
) -> Response:
    """Meta checks the address once, when it is entered in the Meta app."""
    with db.begin() as conn:
        expected = secrets_of(conn, connection_id).verify_token
    if mode != "subscribe" or not hmac.compare_digest(token.encode(), expected.encode()):
        raise AppError(403, "Wrong verify token.")
    return Response(challenge, media_type="text/plain")


@router.post("/{connection_id}")
async def receive(connection_id: UUID, request: Request) -> dict[str, bool]:
    body = b""
    async for part in request.stream():
        body += part
        if len(body) > MAX_BYTES:
            raise AppError(413, "Too large.")
    signature = request.headers.get("x-hub-signature-256", "")
    await run_in_threadpool(save, connection_id, body, signature)
    return {"ok": True}


def save(connection_id: UUID, body: bytes, signature: str) -> None:
    with db.begin() as conn:
        secret = decrypt(secrets_of(conn, connection_id).app_secret)
        expected = "sha256=" + hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()
        if not hmac.compare_digest(signature.encode(), expected.encode()):
            raise AppError(403, "Wrong signature.")
        changes = [
            change.get("value", {})
            for entry in json.loads(body).get("entry", [])
            for change in entry.get("changes", [])
            if change.get("field") == "messages"
        ]
        for value in changes:
            for status in value.get("statuses", []):
                save_status(conn, connection_id, status)
            for message in value.get("messages", []):
                answer(conn, connection_id, message)


def moment(value: dict) -> datetime:
    return datetime.fromtimestamp(int(value["timestamp"]), UTC)


def save_status(conn: Connection, connection_id: UUID, status: dict) -> None:
    errors = status.get("errors") or [{}]
    conn.execute(
        text("select app.record_status(:id, :wa_id, :status, :at, :error)"),
        {
            "id": connection_id,
            "wa_id": status["id"],
            "status": status["status"],
            "at": moment(status),
            "error": errors[0].get("title"),
        },
    )


def answer(conn: Connection, connection_id: UUID, message: dict) -> None:
    phone = "+" + re.sub(r"\D", "", message["from"])
    said = (message.get("text") or message.get("button") or {}).get("body") or (
        message.get("button") or {}
    ).get("text", "")
    found = conn.execute(
        text("select app.record_inbound(:id, :phone, :wa_id, :body, :at)"),
        {
            "id": connection_id,
            "phone": phone,
            "wa_id": message["id"],
            "body": said,
            "at": moment(message),
        },
    ).scalar()
    if not found:  # seen before, or the number was disconnected
        return
    word = " ".join(said.upper().split()).rstrip(" .,!?…۔؟")
    if word in STOPS:
        word = "STOP"
    if word in ("STOP", "START"):
        conn.execute(
            text("select app.set_opt_out(:id, :phone, :out)"),
            {"id": connection_id, "phone": phone, "out": word == "STOP"},
        )
    reply = write_reply(word, found)
    if reply:
        purpose, words = reply
        conn.execute(
            text("select app.queue_reply(:id, :phone, :purpose, :words, :wa_id)"),
            {
                "id": connection_id,
                "phone": phone,
                "purpose": purpose,
                "words": words,
                "wa_id": message["id"],
            },
        )


def write_reply(word: str, found: dict) -> tuple[str, str] | None:
    gym, members = found["gym"], found["members"]
    contact = f" Call {gym['phone']} for help." if gym["phone"] else " Ask at the desk for help."
    if word == "STOP":
        return "reply", f"You will get no more messages from {gym['name']}. Send START to turn on."
    if word == "START":
        return "reply", f"Messages from {gym['name']} are on. Send STOP to turn them off."
    if word == DETAILS:
        if not members:
            return "reply", f"This number is not registered at {gym['name']}.{contact}"
        return "reply", "\n\n".join(describe(member) for member in members)
    if word.startswith(SIGNUP):
        return "reply", f"Thank you. {gym['name']} has your request. Please pay at the desk."
    if found["answered"]:
        return None
    return "auto_reply", f"Thank you for your message. This number is automatic.{contact}"


def describe(member: dict) -> str:
    lines = [member["name"]]
    if member["expires_on"]:
        expires = datetime.fromisoformat(member["expires_on"]).date()
        lines.append(f"Membership until: {show_date(expires)}")
    else:
        lines.append("No membership yet")
    lines.append(f"Dues: Rs {member['balance']:,}")
    if member["receipt_no"]:
        lines.append(f"Last receipt: {member['receipt_no']}, Rs {member['receipt_amount']:,}")
    return "\n".join(lines)
