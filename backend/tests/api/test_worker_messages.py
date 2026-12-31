"""The worker's messages. Members are really saved, in the gym "Test Messages", because the worker
signs in to the database separately. Everything the worker does is rolled back."""

from datetime import timedelta
from uuid import UUID, uuid4

import pytest
from sqlalchemy import text

from app.core.errors import AppError
from app.core.tenancy import open_context
from app.core.values import today
from app.modules.fees import router as fees
from app.modules.fees import service
from app.modules.whatsapp import meta
from app.modules.whatsapp import router as whatsapp
from app.worker import db as worker_db
from app.worker import reminders, sender

SLUG = "test-messages"


class Desk:
    """Saves things as the owner of the test gym."""

    def __init__(self, auth_id):
        self.token = {"sub": str(auth_id)}
        self.made = []

    def run(self, action):
        with open_context(self.token, SLUG) as ctx:
            return action(ctx)

    def members(self, *people: dict) -> list:
        """Members on the Rs 3,000 plan, unpaid. Each says how many days ago the plan started and
        in how many days it ends."""
        rows = [
            {"id": str(uuid4()), "phone": f"+92313{uuid4().int % 10**7:07}", "consent": True}
            | {"started": str(today() - timedelta(days=person["started"]))}
            | {"ends": str(today() + timedelta(days=person["ends"]))}
            | {"consent": person.get("consent", True)}
            for person in people
        ]
        source = (
            " from jsonb_to_recordset(cast(:rows as jsonb) -> 'rows')"
            " as r (id uuid, phone text, consent boolean, started date, ends date)"
        )

        def save(ctx):
            for statement in (
                "insert into members (id, gym_id, branch_id, full_name, phone, joined_on,"
                " whatsapp_consent_at)"
                " select r.id, :gym, (select id from branches where gym_id = :gym), 'Test Person',"
                " r.phone, r.started, case when r.consent then now() end" + source,
                "insert into memberships (id, gym_id, member_id, plan_id, starts_on, expires_on,"
                " agreed_fee) select r.id, :gym, r.id, (select id from plans where gym_id = :gym),"
                " r.started, r.ends, 3000" + source,
                "insert into charges (gym_id, member_id, membership_id, kind, description, amount,"
                " due_on) select :gym, r.id, r.id, 'membership', 'Monthly', 3000, r.started"
                + source,
            ):
                ctx.run(statement, rows={"rows": rows})

        self.run(save)
        ids = [UUID(row["id"]) for row in rows]
        self.made += ids
        return ids

    def pay(self, member, amount: int):
        body = fees.NewPayment(key=uuid4(), amount=amount)
        self.run(lambda ctx: fees.take_payment(ctx, member, body))

    def renew(self, member):
        self.run(
            lambda ctx: service.add_membership(
                ctx, uuid4(), member, ctx.value("select id from plans where gym_id = :gym")
            )
        )


@pytest.fixture
def desk(auth_ids):
    login = "messages-owner@test.example.com"
    if login not in auth_ids:
        pytest.skip("Run scripts.create_test_accounts first")
    desk = Desk(auth_ids[login])
    yield desk
    if desk.made:
        archive = "update members set archived_at = now() where gym_id = :gym and id = any(:ids)"
        desk.run(lambda ctx: ctx.run(archive, ids=desk.made))


def messages(conn, member, *statuses) -> list:
    return conn.execute(
        text(
            "select * from outbox where member_id = :id and dedupe_key not like 'receipt:%'"
            " and (:any or status = any(:s))"
        ),
        {"id": member, "any": not statuses, "s": list(statuses)},
    ).all()


def queue(conn, count=1, phone=None) -> list:
    """Waiting messages written straight into the outbox of the test gym."""
    return list(
        conn.execute(
            text(
                "insert into outbox (gym_id, template_id, to_phone, purpose, params, dedupe_key,"
                " send_after)"
                " select g.id, t.id, coalesce(:phone, '+92314' || lpad(n::text, 7, '0')),"
                " 'receipt', jsonb_build_object('values', jsonb_build_array('a','b','c','d','e')),"
                " 'test:' || gen_random_uuid(), now() - interval '10 years'"
                " from gyms g join message_templates t on t.gym_id = g.id"
                " and t.purpose = 'receipt', generate_series(1, :n) n"
                " where g.slug = 'test-messages' returning id"
            ),
            {"n": count, "phone": phone},
        ).scalars()
    )


def one(conn, message):
    return conn.execute(text("select * from outbox where id = :id"), {"id": message}).one()


def test_expiry_reminders_go_once_and_only_to_the_right_people(worker, desk):
    soon = {"started": 10, "ends": 2}
    due, no_consent, other_day, renewed = desk.members(
        soon, soon | {"consent": False}, {"started": 10, "ends": 5}, soon
    )
    desk.renew(renewed)
    reminders.queue_reminders()
    [message] = messages(worker, due)
    assert message.purpose == "before_expiry"
    assert message.params["values"][:3] == ["Test Person", "Monthly", "Test Messages"]
    for nobody in (no_consent, other_day, renewed):
        assert messages(worker, nobody) == []
    reminders.queue_reminders()
    assert len(messages(worker, due)) == 1


def test_renewing_or_freezing_cancels_a_waiting_reminder(worker, desk):
    renews, freezes, waits = desk.members(*[{"started": 10, "ends": 2}] * 3)
    reminders.queue_reminders()
    desk.renew(renews)
    days = fees.NewFreeze(starts_on=today(), ends_on=today())
    desk.run(lambda ctx: fees.freeze_membership(ctx, freezes, days))
    reminders.cancel_stale()
    assert len(messages(worker, renews, "cancelled")) == 1
    assert len(messages(worker, freezes, "cancelled")) == 1
    assert len(messages(worker, waits, "queued")) == 1


def test_dues_reminders_tell_unpaid_from_part_paid(worker, desk):
    unpaid, part = desk.members(*[{"started": 3, "ends": 27}] * 2)
    desk.pay(part, 1000)
    reminders.queue_reminders()
    [first], [second] = messages(worker, unpaid), messages(worker, part)
    assert (first.purpose, first.params["values"][1]) == ("overdue", "3,000")
    assert (second.purpose, second.params["values"][1]) == ("partial_dues", "2,000")
    desk.pay(unpaid, 3000)
    reminders.cancel_stale()
    assert len(messages(worker, unpaid, "cancelled")) == 1


def test_sending_and_delivery(worker, desk):
    [message] = queue(worker)
    sender.send_waiting()
    row = one(worker, message)
    assert (row.status, row.attempts, row.is_free_reply) == ("sent", 1, False)
    sender.practise_delivery()
    assert one(worker, message).status == "delivered"


@pytest.mark.parametrize(
    ("error", "statuses"),
    [
        (meta.SendError("busy", retry=True), ["queued", "queued", "queued", "failed"]),
        (meta.SendError("not on WhatsApp"), ["failed"]),
        (ValueError("a bug"), ["failed"]),
    ],
)
def test_failures_are_retried_then_shown(worker, desk, monkeypatch, error, statuses):
    def send(*_):
        raise error

    monkeypatch.setattr(meta.Practice, "send", send)
    [message] = queue(worker)
    waits = []
    for status in statuses:
        sender.send_waiting()
        row = one(worker, message)
        assert row.status == status
        if status == "queued":
            now = worker.execute(text("select now()")).scalar()
            waits.append(round((row.send_after - now).total_seconds() / 60))
            assert sender.send_waiting() == 0 or one(worker, message).attempts == row.attempts
        worker.execute(
            text("update outbox set send_after = now() - interval '10 years' where id = :id"),
            {"id": message},
        )
    assert waits == [1, 5, 30][: len(waits)]
    assert one(worker, message).last_error


def test_a_bad_token_stops_the_gym_and_keeps_the_message(worker, desk, monkeypatch):
    def send(*_):
        raise meta.SendError("expired", bad_token=True)

    monkeypatch.setattr(meta.Practice, "send", send)
    [message] = queue(worker)
    sender.send_waiting()
    status = "select status from whatsapp_accounts where phone_number_id = '90001'"
    assert worker.execute(text(status)).scalar() == "error"
    assert one(worker, message).status == "queued"
    sender.send_waiting()
    assert one(worker, message).attempts == 1


def test_a_new_number_reaches_at_most_250_people_a_day(worker, desk):
    # Messages that other test runs really sent today would count too.
    worker.execute(
        text(
            "update outbox set sent_at = sent_at - interval '2 days'"
            " where sent_at > now() - interval '1 day'"
            " and gym_id = (select id from gyms where slug = 'test-messages')"
        )
    )
    already = queue(worker, 246)
    worker.execute(
        text(
            "update outbox set status = 'sent', sent_at = now(), is_free_reply = false"
            " where id = any(:ids)"
        ),
        {"ids": already},
    )
    worker.execute(
        text(
            "update outbox set status = 'cancelled' where status in ('queued', 'held')"
            " and gym_id = (select id from gyms where slug = 'test-messages')"
        )
    )
    more = [queue(worker, phone=f"+92315000000{n}")[0] for n in range(8)]
    sent_before = worker.execute(
        text(
            "select count(distinct to_phone) from outbox where not is_free_reply"
            " and sent_at > now() - interval '24 hours'"
            " and gym_id = (select id from gyms where slug = 'test-messages')"
        )
    ).scalar()
    sender.send_waiting()
    sent = [one(worker, message).status for message in more].count("sent")
    assert sent_before == 246
    assert sent == 250 - sent_before


def test_someone_who_stopped_gets_no_waiting_message(worker, desk):
    """The sender itself checks, also before the clean-up has run."""
    stays, stops = desk.members(*[{"started": 10, "ends": 2}] * 2)
    reminders.queue_reminders()
    everything = "update outbox set send_after = now() - interval '10 years' where member_id = :id"
    for member in (stays, stops):
        worker.execute(text(everything), {"id": member})
    stop = "update members set whatsapp_opted_out_at = now() where gym_id = :gym and id = :id"
    desk.run(lambda ctx: ctx.run(stop, id=stops))
    sender.send_waiting()
    assert messages(worker, stays)[0].status == "sent"
    assert messages(worker, stops)[0].status == "queued"
    reminders.cancel_stale()
    assert messages(worker, stops)[0].status == "cancelled"


def test_only_some_failed_messages_can_go_again(desk):
    """Really saved, because the worker writes them and the desk reads them, and cancelled at the
    end. That a message of an earlier day is refused needs an old row, which no role may write."""
    member, stopped = desk.members(*[{"started": 10, "ends": 20}] * 2)
    stop = "update members set whatsapp_opted_out_at = now() where gym_id = :gym and id = :id"
    made = []

    def fail(member, purpose="receipt"):
        with worker_db.begin() as conn:
            message = conn.execute(
                text(
                    "insert into outbox (gym_id, member_id, to_phone, purpose, params, dedupe_key)"
                    " select gym_id, id, phone, :purpose, '{}', 'test:' || gen_random_uuid()"
                    " from members where id = :member returning id"
                ),
                {"member": member, "purpose": purpose},
            ).scalar()
            failed = text("update outbox set status = 'failed' where id = :id")
            conn.execute(failed, {"id": message})
        made.append(message)
        return message

    def failed():
        return desk.run(lambda ctx: whatsapp.list_messages(ctx, "failed", 1))

    try:
        before = failed()
        fresh, theirs, test = fail(member), fail(stopped), fail(member, "test")
        desk.run(lambda ctx: ctx.run(stop, id=stopped))
        shown = failed()
        assert shown.total == before.total + 2 and shown.failed == before.failed + 2  # no test
        can = {item.id: item.can_retry for item in shown.items}
        assert (can[fresh], can[theirs]) == (True, False) and test not in can
        for message in (theirs, test):
            with pytest.raises(AppError, match="cannot be sent again"):
                desk.run(lambda ctx, id=message: whatsapp.retry(ctx, id))
        with pytest.raises(AppError) as unknown:
            desk.run(lambda ctx: whatsapp.retry(ctx, uuid4()))
        assert unknown.value.status == 404

        def again(ctx):
            whatsapp.retry(ctx, fresh)
            find = "select status from outbox where gym_id = :gym and id = :id"
            assert ctx.value(find, id=fresh) == "queued"
            raise KeyError("undo")  # so that no real worker sends it

        with pytest.raises(KeyError):
            desk.run(again)
    finally:
        with worker_db.begin() as conn:
            conn.execute(
                text("update outbox set status = 'cancelled' where id = any(:ids)"), {"ids": made}
            )


def test_the_worker_asks_meta_about_waiting_templates(worker, desk, monkeypatch):
    changed = "update message_templates t set status = :status from gyms g where g.id = t.gym_id"
    here = " and g.slug = 'test-messages' and t.purpose = :purpose"
    read = "select t.status, t.rejection_reason, t.name from message_templates t join gyms g"
    read += " on g.id = t.gym_id where true" + here

    def row(purpose):
        return worker.execute(text(read), {"purpose": purpose}).one()

    for purpose in ("welcome", "overdue", "receipt"):
        worker.execute(text(changed + here), {"status": "pending", "purpose": purpose})
    assert sender.check_templates() == 0  # practice mode asks nobody
    answers = {
        row("welcome").name: {"status": "APPROVED", "rejected_reason": "NONE"},
        row("overdue").name: {"status": "REJECTED", "rejected_reason": "INVALID_FORMAT"},
        row("receipt").name: {"status": "PENDING"},
    }

    class Meta:
        def list_templates(self, waba_id):
            return answers

    monkeypatch.setattr(meta, "practising", lambda: False)
    monkeypatch.setattr(meta, "connect", lambda token: Meta())
    monkeypatch.setattr(sender, "decrypt", lambda secret: "token")
    assert sender.check_templates() >= 2
    assert row("welcome")[:2] == ("approved", None)
    assert row("overdue")[:2] == ("rejected", "INVALID_FORMAT")
    assert row("receipt").status == "pending"
