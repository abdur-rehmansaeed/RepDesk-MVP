"""Talks to WhatsApp: Meta's Cloud API, or a practice version that sends nothing.

The Meta class follows Meta's documentation but was never run against a real account.
It is used only when WHATSAPP_MODE=meta.
"""

from datetime import UTC, datetime
from uuid import uuid4

import httpx2

from app.core.config import settings

GRAPH = "https://graph.facebook.com/v26.0"
SCOPES = {"whatsapp_business_messaging", "whatsapp_business_management"}
BAD_TOKEN = 190
TRY_LATER = {1, 2, 4, 80007, 130429, 131016, 131048, 131056, 133004}


class SendError(Exception):
    """Why Meta refused, in words we can show. retry: the same message may work later."""

    def __init__(self, message: str, retry: bool = False, bad_token: bool = False):
        super().__init__(message)
        self.message, self.retry, self.bad_token = message, retry, bad_token


class Meta:
    def __init__(self, token: str):
        self.token = token

    def call(self, method: str, path: str, token: str | None = None, **kwargs) -> dict:
        headers = {"Authorization": f"Bearer {token or self.token}"}
        try:
            response = httpx2.request(
                method, f"{GRAPH}/{path}", headers=headers, timeout=20, **kwargs
            )
            body = response.json()
        except (httpx2.HTTPError, ValueError):
            raise SendError("WhatsApp could not be reached.", retry=True) from None
        if response.status_code < 400:
            return body
        error = body.get("error", {})
        code = error.get("code")
        details = (error.get("error_data") or {}).get("details")
        raise SendError(
            details or error.get("message") or "WhatsApp refused the request.",
            retry=response.status_code >= 500 or code in TRY_LATER,
            bad_token=code == BAD_TOKEN,
        )

    def check_token(self, app_id: str, app_secret: str) -> datetime | None:
        """Refuses a token that is wrong, of another app or missing a permission."""
        data = self.call(
            "GET",
            "debug_token",
            token=f"{app_id}|{app_secret}",
            params={"input_token": self.token},
        )["data"]
        if not data.get("is_valid"):
            raise SendError("This access token is not valid.")
        if str(data.get("app_id")) != app_id:
            raise SendError("This access token belongs to a different Meta app.")
        missing = SCOPES - set(data.get("scopes", []))
        if missing:
            raise SendError(f"The token is missing: {', '.join(sorted(missing))}.")
        expires = data.get("expires_at")
        return datetime.fromtimestamp(expires, UTC) if expires else None

    def read_number(self, waba_id: str, number_id: str) -> dict:
        fields = (
            "id,display_phone_number,verified_name,quality_rating,"
            "whatsapp_business_manager_messaging_limit,code_verification_status,platform_type"
        )
        numbers = self.call("GET", f"{waba_id}/phone_numbers", params={"fields": fields})["data"]
        for number in numbers:
            if number["id"] == number_id:
                return {
                    "display_name": number.get("verified_name"),
                    "display_phone": number.get("display_phone_number"),
                    "quality_rating": number.get("quality_rating"),
                    "messaging_limit": number.get("whatsapp_business_manager_messaging_limit"),
                    "registered": number.get("platform_type") == "CLOUD_API",
                }
        raise SendError("This Phone Number ID is not in that WhatsApp Business Account.")

    def register(self, number_id: str, pin: str) -> None:
        body = {"messaging_product": "whatsapp", "pin": pin}
        self.call("POST", f"{number_id}/register", json=body)

    def subscribe(self, waba_id: str) -> None:
        self.call("POST", f"{waba_id}/subscribed_apps")

    def create_template(self, waba_id: str, name: str, body: str, example: list[str]) -> dict:
        text = {"type": "BODY", "text": body, "example": {"body_text": [example]}}
        template = {"name": name, "language": "en", "category": "UTILITY", "components": [text]}
        return self.call("POST", f"{waba_id}/message_templates", json=template)

    def list_templates(self, waba_id: str) -> dict[str, dict]:
        params = {"fields": "id,name,status,rejected_reason", "limit": 200}
        found = self.call("GET", f"{waba_id}/message_templates", params=params)["data"]
        return {template["name"]: template for template in found}

    def send(self, number_id: str, phone: str, content: dict) -> str:
        message = {"messaging_product": "whatsapp", "to": phone.lstrip("+"), **content}
        return self.call("POST", f"{number_id}/messages", json=message)["messages"][0]["id"]

    def send_text(self, number_id: str, phone: str, text: str) -> str:
        return self.send(number_id, phone, {"type": "text", "text": {"body": text}})

    def send_template(
        self, number_id: str, phone: str, name: str, values: list[str], language: str = "en"
    ) -> str:
        template = {"name": name, "language": {"code": language}}
        if values:
            parameters = [{"type": "text", "text": value} for value in values]
            template["components"] = [{"type": "body", "parameters": parameters}]
        return self.send(number_id, phone, {"type": "template", "template": template})


class Practice(Meta):
    """Sends nothing. Refuses tokens starting with "bad" and ids ending in 000, to try errors."""

    def check_token(self, app_id: str, app_secret: str) -> datetime | None:
        if self.token.startswith("bad"):
            raise SendError("This access token is not valid.")
        return None

    def read_number(self, waba_id: str, number_id: str) -> dict:
        if number_id.endswith("000"):
            raise SendError("This Phone Number ID is not in that WhatsApp Business Account.")
        return {
            "display_name": "Practice number",
            "display_phone": "+92 300 0000000",
            "quality_rating": "GREEN",
            "messaging_limit": "TIER_250",
            "registered": True,
        }

    def register(self, number_id: str, pin: str) -> None: ...

    def subscribe(self, waba_id: str) -> None: ...

    def create_template(self, waba_id: str, name: str, body: str, example: list[str]) -> dict:
        return {"id": f"practice-{name}", "status": "APPROVED"}

    def list_templates(self, waba_id: str) -> dict[str, dict]:
        return {}

    def send(self, number_id: str, phone: str, content: dict) -> str:
        return f"practice-{uuid4()}"


def verdict(template: dict) -> tuple[str, str | None]:
    """Meta's answer about a template, as we save it: the status and why it was rejected."""
    status, reason = template.get("status", "PENDING").lower(), template.get("rejected_reason")
    return (
        status if status in ("approved", "rejected") else "pending",
        None if reason in (None, "NONE") else reason[:300],
    )


def practising() -> bool:
    return settings.whatsapp_mode != "meta"


def connect(token: str) -> Meta:
    return Practice(token) if practising() else Meta(token)
