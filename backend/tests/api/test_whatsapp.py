import hashlib
import hmac
import json
import time
from uuid import uuid4

import httpx2
import pytest

from app.core.config import settings
from app.core.values import today
from app.modules.whatsapp import meta
from app.modules.whatsapp.messages import TEMPLATES, fill
from tests.seed import SLUG_A, SLUG_B

SECRET = "the-app-secret"
TOKEN = "the-access-token"


class Gym:
    """A new gym with one member who has a one-month plan, so tests never share rows."""

    def __init__(self, api):
        self.api = api
        self.name = f"Test {uuid4().hex[:8]}"
        self.number = str(uuid4().int)[:14] + "1"
        email = f"{uuid4().hex}@test.example.com"
        body = {"name": self.name, "owner_name": "Test Owner", "owner_email": email}
        gym = api.post("superadmin", "/admin/gyms", body, 201)
        self.owner = str(api.auth.logins[email])
        self.admin = f"/admin/gyms/{gym['id']}/whatsapp"
        owner_id = api.value("select id from users where email = :e", e=email)
        api.sql(
            "select set_config('app.user_id', :u, true), set_config('app.gym_id', :g, true)",
            u=str(owner_id),
            g=gym["id"],
        )
        api.sql(
            "update users set must_change_password = false, temp_password_expires_at = null"
            " where id = :id",
            id=owner_id,
        )
        slug = api.value("select slug from gyms where id = :id", id=gym["id"])
        self.path = f"/gyms/{slug}"
        self.keys = {"waba_id": "12345", "phone_number_id": self.number, "access_token": TOKEN}
        self.phone = f"92311{uuid4().int % 10**7:07}"
        self.member = f"/members/{gym['id']}"  # one id for all of it keeps this short
        for statement in (
            "insert into members (id, gym_id, branch_id, full_name, phone, joined_on)"
            " values (:id, :id, (select id from branches where gym_id = :id), 'Test Person',"
            " :phone, app.today())",
            "insert into plans (id, gym_id, name, duration_value, duration_unit, fee)"
            " values (:id, :id, 'Monthly', 1, 'month', 3000)",
            "insert into memberships (id, gym_id, member_id, plan_id, starts_on, expires_on,"
            " agreed_fee) values (:id, :id, :id, :id, app.today(), app.today() + 30, 3000)",
            "insert into charges (gym_id, member_id, membership_id, kind, description, amount,"
            " due_on) values (:id, :id, :id, 'membership', 'Monthly', 3000, app.today())",
        ):
            values = {"id": gym["id"], "phone": f"+{self.phone}"}
            api.sql(statement, **{k: v for k, v in values.items() if f":{k}" in statement})

    def get(self, path, **kwargs):
        return self.api.get(self.owner, self.path + path, **kwargs)

    def post(self, path, body=None, expect=200):
        return self.api.post(self.owner, self.path + path, body, expect)

    def save_app(self):
        body = {"app_id": "11111", "app_secret": SECRET}
        self.api.put("superadmin", f"{self.admin}/app", body, 204)

    def connect(self) -> str:
        self.save_app()
        self.api.post("superadmin", f"{self.admin}/connect", self.keys, 204)
        return self.summary()["connection"]["id"]

    def summary(self) -> dict:
        return self.api.get("superadmin", self.admin)

    def agree(self, consent=True):
        """Ticks "agreed to WhatsApp messages" for the member."""
        old = self.get(self.member)
        body = {key: old[key] for key in ("full_name", "phone", "joined_on", "updated_at")}
        path = self.path + self.member
        self.api.put(self.owner, path, body | {"whatsapp_consent": consent}, 204)

    def pay(self):
        self.post(f"{self.member}/payments", {"key": str(uuid4()), "amount": 100}, 201)

    def queued(self) -> list[dict]:
        return self.get("/messages", params={"status": "waiting"})["items"]


@pytest.fixture
def gym(api):
    return Gym(api)


def call(api, connection: str, expect=200, secret=SECRET, **value):
    body = json.dumps({"entry": [{"changes": [{"field": "messages", "value": value}]}]})
    signature = "sha256=" + hmac.new(secret.encode(), body.encode(), hashlib.sha256).hexdigest()
    response = api.client.post(
        f"/webhooks/whatsapp/{connection}",
        content=body,
        headers={"X-Hub-Signature-256": signature},
    )
    assert response.status_code == expect, response.text


def say(api, connection: str, words: str, phone: str, wa_id=None) -> None:
    message = {"from": phone, "id": wa_id or f"wamid.{uuid4()}", "text": {"body": words}}
    call(api, connection, messages=[message | {"timestamp": str(int(time.time()))}])


def test_wrong_details_save_nothing_and_say_why(api, gym):
    connect = f"{gym.admin}/connect"
    api.post("superadmin", connect, gym.keys, 404)  # the Meta app comes first
    gym.save_app()
    bad = api.post("superadmin", connect, gym.keys | {"access_token": "bad"}, 422)
    assert "token is not valid" in bad["message"]
    bad = api.post("superadmin", connect, gym.keys | {"phone_number_id": "54000"}, 422)
    assert "Phone Number ID" in bad["message"]
    assert gym.summary()["connection"] is None


def test_connecting_hides_every_secret_and_a_number_connects_once(api, gym):
    connection = gym.connect()
    response = api.client.get(gym.admin, headers={"Authorization": "Bearer superadmin"}).text
    assert SECRET not in response and TOKEN not in response
    saved = api.value(
        "select access_token_encrypted from whatsapp_accounts where id = :id", id=connection
    )
    assert TOKEN.encode() not in bytes(saved)
    summary = gym.summary()
    assert {t["purpose"] for t in summary["templates"]} == set(TEMPLATES)
    assert {t["status"] for t in summary["templates"]} == {"approved"}
    assert summary["webhook_url"].endswith(f"/webhooks/whatsapp/{connection}")

    other = Gym(api)
    other.save_app()
    refused = api.post("superadmin", f"{other.admin}/connect", gym.keys, 409)
    assert "another gym" in refused["message"]
    api.post("superadmin", f"{gym.admin}/token", {"access_token": "bad one"}, 422)
    api.post("superadmin", f"{gym.admin}/verify", expect=204)


def test_test_message_gets_its_delivery_status(api, gym):
    connection = gym.connect()
    api.post("superadmin", f"{gym.admin}/test", {"phone": "0300 1112223"}, 204)
    assert gym.summary()["test_status"] == "sent"
    [message] = gym.get("/messages")["items"]
    wa_id = api.value("select wa_message_id from outbox where id = :id", id=message["id"])

    def status(name):
        value = {"id": wa_id, "status": name, "timestamp": "1798000000"}
        call(api, connection, statuses=[value])
        return gym.summary()["test_status"]

    seen = [status(name) for name in ("delivered", "read", "delivered", "sent")]
    assert seen == ["delivered", "read", "read", "read"]
    assert gym.summary()["connection"]["first_webhook_at"]


def test_webhook_needs_the_right_signature(api, gym):
    connection = gym.connect()
    call(api, connection, 403, secret="wrong")
    call(api, str(uuid4()), 404)
    path = f"/webhooks/whatsapp/{connection}"
    query = {"hub.mode": "subscribe", "hub.challenge": "42"}
    query["hub.verify_token"] = gym.summary()["verify_token"]
    assert api.get(None, path, params=query).text == "42"
    api.get(None, path, 403, params=query | {"hub.verify_token": "x"})


def test_receipt_needs_consent_and_a_connection(gym):
    gym.agree()
    gym.pay()
    assert gym.queued() == []  # never connected: nothing is written
    gym.connect()
    gym.agree(consent=False)
    gym.pay()
    assert gym.queued() == []
    gym.agree()
    gym.pay()
    [message] = gym.queued()
    assert message["text"].startswith(f"Hi Test Person, {gym.name} received Rs 100 in cash.")
    assert "Balance due: Rs 2,700." in message["text"]


def test_a_gym_cannot_see_or_retry_another_gyms_messages(api, gym):
    connection = gym.connect()
    gym.agree()
    gym.pay()
    [message] = gym.queued()
    other = api.get("owner_b", f"/gyms/{SLUG_B}/messages")["items"]
    assert message["id"] not in {m["id"] for m in other}
    api.post("owner_b", f"/gyms/{SLUG_B}/messages/{message['id']}/retry", expect=404)
    api.post("owner_b", f"/gyms/{SLUG_B}{gym.member}/remind", expect=404)
    assert connection not in str(other)


def test_disconnecting_holds_messages_and_reconnecting_releases_them(api, gym):
    gym.connect()
    gym.agree()
    api.post("superadmin", f"{gym.admin}/disconnect", expect=204)
    gym.pay()
    assert gym.queued()[0]["status"] == "held"
    assert gym.summary()["connection"]["disconnected_by"]
    api.post("superadmin", f"{gym.admin}/connect", gym.keys, 204)
    assert gym.queued()[0]["status"] == "queued"


def test_stop_start_and_automatic_answers(api, gym):
    connection = gym.connect()
    gym.agree()
    say(api, connection, "hello", gym.phone, wa_id=f"wamid.{gym.phone}")
    say(api, connection, "hello", gym.phone, wa_id=f"wamid.{gym.phone}")  # Meta repeats calls
    say(api, connection, "anyone there?", gym.phone)
    texts = [m["text"] for m in gym.queued()]
    assert len(texts) == 1 and "This number is automatic" in texts[0]

    say(api, connection, " stop. ", gym.phone)
    assert not gym.get(gym.member)["can_message"]
    before = len(gym.queued())
    gym.pay()
    assert len(gym.queued()) == before
    say(api, connection, "Start", gym.phone)
    assert gym.get(gym.member)["can_message"]


def test_counter_qr_answers_only_about_the_senders_own_number(api, gym):
    connection = gym.connect()
    say(api, connection, "My details", gym.phone)
    [answer] = gym.queued()
    assert answer["to_phone"] == f"+{gym.phone}"
    assert "Test Person" in answer["text"] and "Dues: Rs 3,000" in answer["text"]
    # A member of another gym is a stranger here.
    say(api, connection, "MY DETAILS", "923000000001")
    answers = [m["text"] for m in gym.queued() if m["to_phone"] == "+923000000001"]
    assert len(answers) == 1 and "not registered" in answers[0]


def test_reminder_now_goes_once_a_day(gym):
    path = f"{gym.member}/remind"
    assert "not agreed" in gym.post(path, expect=409)["message"]
    gym.agree()
    assert "not connected" in gym.post(path, expect=409)["message"]
    gym.connect()
    gym.post(path, expect=204)
    assert "already sent" in gym.post(path, expect=409)["message"]
    assert len(gym.queued()) == 1


def test_owner_manages_reminder_rules(api):
    rules = f"/gyms/{SLUG_A}/reminders"
    rule = {"trigger": "expiry", "offset_days": 10, "send_time": "18:00:00", "is_on": True}
    made = api.post("owner", rules, rule, 201)["id"]
    api.post("owner", rules, rule, 409)
    api.post("owner", rules, rule | {"trigger": "overdue", "offset_days": 0}, 422)
    api.put("owner", f"{rules}/{made}", rule | {"is_on": False}, 204)
    api.call("DELETE", "owner_b", f"/gyms/{SLUG_B}/reminders/{made}", 404)
    api.call("DELETE", "owner", f"{rules}/{made}", 204)


def test_messages_hold_no_link_or_password_and_fill_completely():
    for template in TEMPLATES.values():
        text = fill(template.body, template.example)
        assert "{{" not in text and "http" not in text and "password" not in text.lower()


def test_real_meta_client_reads_answers_and_errors(monkeypatch):
    """Checks our side only. The real service was never called."""
    calls, answers = [], []

    def request(method, url, **kwargs):
        calls.append((method, url, kwargs))
        status, body = answers.pop(0)
        return httpx2.Response(status, json=body)

    monkeypatch.setattr(meta.httpx2, "request", request)
    client = meta.Meta("token")
    answers.append((200, {"messages": [{"id": "wamid.1"}]}))
    assert client.send_template("55", "+923001234567", "name", ["Ali"]) == "wamid.1"
    sent = calls[0][2]["json"]
    assert (sent["to"], sent["template"]["name"]) == ("923001234567", "name")
    for body, expected in (
        ({"error": {"code": 190, "message": "expired"}}, (False, True)),
        ({"error": {"code": 130429, "message": "slow down"}}, (True, False)),
        ({"error": {"code": 131026, "message": "undeliverable"}}, (False, False)),
    ):
        answers.append((400, body))
        with pytest.raises(meta.SendError) as caught:
            client.send_text("55", "+923001234567", "hi")
        assert (caught.value.retry, caught.value.bad_token) == expected
    scopes = {"data": {"is_valid": True, "app_id": "1", "scopes": []}}
    answers.append((200, scopes))
    with pytest.raises(meta.SendError, match="missing"):
        client.check_token("1", "secret")
    assert settings.whatsapp_mode == "fake"


def test_approved_signup_gets_a_welcome_message(api, gym):
    """From the poster form to the welcome message, at a gym with WhatsApp connected."""
    gym.connect()
    code = gym.get("/poster")["link"].rsplit("/", 1)[1]
    plan = gym.get("/plans")[0]["id"]
    form = {"plan_id": plan, "full_name": "Test Visitor", "phone": "03151112223", "consent": True}
    form["starts_on"] = str(today())
    api.post(None, f"/public/signup/{code}", form, 204)
    [request] = gym.get("/signups")
    body = {"kind": "new", "amount_received": 3000, "created_at": request["created_at"]}
    gym.post(f"/signups/{request['id']}/approve", body)
    sent = {m["purpose"]: m for m in gym.queued()}
    assert set(sent) == {"welcome", "receipt"}
    assert sent["welcome"]["to_phone"] == "+923151112223"


def test_analytics_count_a_gyms_conversations(api, gym):
    connection = gym.connect()
    for phone in (gym.phone, gym.phone, "923331234567"):
        say(api, connection, "hello", phone)
    rows = api.get("superadmin", "/admin/analytics")["gyms"]
    [row] = [r for r in rows if r["name"] == gym.name]
    assert row["conversations"] == 2  # two people, one of them wrote twice
    assert (row["members"], row["active_members"], row["connection"]) == (1, 1, "connected")
    assert row["waiting"] == len(gym.queued())


@pytest.mark.parametrize(
    "words", ["STOP", "Please stop!", "stop  messages", "Unsubscribe.", " please STOP ۔ "]
)
def test_common_ways_to_stop(api, gym, words):
    connection = gym.connect()
    gym.agree()
    say(api, connection, words, gym.phone)
    assert not gym.get(gym.member)["can_message"]
    assert "no more messages" in gym.queued()[0]["text"]


def test_other_words_do_not_stop(api, gym):
    connection = gym.connect()
    gym.agree()
    for words in ("don't stop", "where does the bus stop?", "stop by at 5"):
        say(api, connection, words, gym.phone)
    assert gym.get(gym.member)["can_message"]


def test_reminders_after_messages_stop_are_refused(api):
    path, settings_path = f"/gyms/{SLUG_A}/reminders", f"/gyms/{SLUG_A}/settings"
    rules = api.get("owner", settings_path) | {"send_from": "09:00:00", "send_until": "21:00:00"}
    api.put("owner", settings_path, rules, 204)
    late = {"trigger": "expiry", "offset_days": 11, "send_time": "22:30", "is_on": True}
    assert "stop at 9:00 pm" in api.post("owner", path, late, 422)["message"]
    api.post("owner", path, late | {"send_time": "21:00"}, 422)
    made = api.post("owner", path, late | {"send_time": "20:30"}, 201)["id"]
    api.put("owner", f"{path}/{made}", late, 422)
    # The stop time cannot move before a reminder either.
    refused = api.put("owner", settings_path, rules | {"send_until": "20:00:00"}, 409)
    assert "8:30 pm" in refused["message"]
    assert api.get("owner", settings_path)["send_until"] == "21:00:00"
    # One that is off does not matter.
    api.put("owner", f"{path}/{made}", late | {"is_on": False}, 204)
    api.put("owner", settings_path, rules | {"send_until": "20:00:00"}, 204)
