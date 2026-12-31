"""Sends waiting WhatsApp messages, retries failures and never sends one twice on purpose."""

import logging
from datetime import timedelta

from sqlalchemy import text

from app.core.secrets import decrypt
from app.modules.whatsapp import meta
from app.modules.whatsapp.messages import fill
from app.worker import db

logger = logging.getLogger(__name__)

RETRY_AFTER = [timedelta(minutes=1), timedelta(minutes=5), timedelta(minutes=30)]
REMINDERS = ("before_expiry", "on_expiry", "after_expiry", "overdue", "partial_dues")

# window: the person wrote in the last 24 hours, so an ordinary message is allowed and free.
# Templates can start chats with a limited number of different people a day: 250 until Meta raises
# it. Marking the rows first, and skipping locked ones, stops two workers sending the same message.
CLAIM = """
    with waiting as (
      select o.id, o.gym_id, o.to_phone, o.template_id, o.send_after, w.id as account_id,
        case when w.messaging_limit ~ '^TIER_[0-9]+K$'
               then substring(w.messaging_limit from '[0-9]+')::int * 1000
             when w.messaging_limit ~ 'UNLIMITED' then 10000000 else 250 end as most,
        exists (select 1 from inbound_messages i where i.gym_id = o.gym_id and i.account_id = w.id
          and i.from_phone = o.to_phone and i.received_at > now() - interval '23 hours 55 minutes')
          as window_open
      from outbox o
      join gyms g on g.id = o.gym_id and g.status = 'active'
      join gym_settings s on s.gym_id = o.gym_id
      join whatsapp_accounts w
        on w.gym_id = o.gym_id and w.disconnected_at is null and w.status = 'connected'
      left join message_templates t on t.gym_id = o.gym_id and t.id = o.template_id
      where o.status = 'queued' and o.send_after <= now()
        and not exists (select 1 from members m where m.gym_id = o.gym_id and m.id = o.member_id
          and (m.whatsapp_opted_out_at is not null or m.archived_at is not null))
        and (o.purpose <> all(:reminders)
          or (now() at time zone 'Asia/Karachi')::time between s.send_from and s.send_until)
        and (t.id is null or t.status = 'approved'
          or exists (select 1 from inbound_messages i where i.gym_id = o.gym_id
            and i.from_phone = o.to_phone
            and i.received_at > now() - interval '23 hours 55 minutes'))
    ), ranked as (
      select waiting.*, dense_rank() over (partition by gym_id, window_open order by to_phone)
        as person,
        (select count(distinct x.to_phone) from outbox x where x.gym_id = waiting.gym_id
          and not x.is_free_reply and x.sent_at > now() - interval '24 hours') as used
      from waiting
    ), picked as (
      select o.id, r.window_open, r.account_id from ranked r join outbox o on o.id = r.id
      where r.window_open or r.person <= r.most - r.used
      order by r.send_after limit 20 for update of o skip locked
    )
    update outbox o set status = 'sending', attempts = o.attempts + 1, is_free_reply = p.window_open
    from picked p
    join whatsapp_accounts w on w.id = p.account_id, outbox self
    left join message_templates t on t.gym_id = self.gym_id and t.id = self.template_id
    where o.id = p.id and self.id = p.id and o.status = 'queued'
    returning o.id, o.to_phone, o.params, o.attempts, o.is_free_reply, w.id as account_id,
      w.phone_number_id, w.access_token_encrypted, t.name as template, t.body
"""

# If the worker stopped mid-send we cannot know whether the message left, so it is not sent again.
STUCK = """
    update outbox set status = 'failed',
      last_error = 'Stopped while sending. It may have been sent.'
    where status = 'sending' and updated_at < now() - interval '10 minutes'
"""


def send(row) -> str:
    client = meta.connect(decrypt(row.access_token_encrypted))
    values = row.params.get("values", [])
    if row.is_free_reply:
        words = row.params.get("text") or fill(row.body, values)
        return client.send_text(row.phone_number_id, row.to_phone, words)
    if not row.template:
        raise meta.SendError("The 24 hours for a free reply are over.")
    return client.send_template(row.phone_number_id, row.to_phone, row.template, values)


def result(row) -> dict:
    """What to save after trying to send this message."""
    done = {"id": row.id, "status": "sent", "wa_id": None, "error": None, "wait": None}
    try:
        return done | {"wa_id": send(row)}
    except meta.SendError as error:
        failed = done | {"error": error.message[:300], "status": "failed"}
        if error.bad_token:
            # Not this message's fault: it waits until the token is replaced.
            return failed | {"status": "queued", "account": row.account_id}
        if error.retry and row.attempts <= len(RETRY_AFTER):
            return failed | {"status": "queued", "wait": RETRY_AFTER[row.attempts - 1]}
        return failed
    except Exception:
        logger.exception("message could not be prepared", extra={"message_id": row.id})
        return done | {"status": "failed", "error": "This message could not be prepared."}


def send_waiting() -> int:
    """Sends up to 20 messages. Returns how many were tried."""
    with db.begin() as conn:
        conn.execute(text(STUCK))
        rows = conn.execute(text(CLAIM), {"reminders": list(REMINDERS)}).all()
    for row in rows:
        saved = result(row)
        with db.begin() as conn:
            conn.execute(
                text(
                    "update outbox set status = :status, wa_message_id = :wa_id,"
                    " last_error = :error,"
                    " sent_at = case when :status = 'sent' then now() end,"
                    " send_after = coalesce(now() + cast(:wait as interval), send_after)"
                    " where id = :id"
                ),
                {key: saved[key] for key in ("id", "status", "wa_id", "error", "wait")},
            )
            if saved.get("account"):
                conn.execute(
                    text("update whatsapp_accounts set status = 'error' where id = :id"),
                    {"id": saved["account"]},
                )
    return len(rows)


def check_templates() -> int:
    """Asks Meta about templates that still wait for approval, with no connection held meanwhile."""
    if meta.practising():
        return 0
    with db.begin() as conn:
        accounts = conn.execute(
            text(
                "select w.gym_id, w.waba_id, w.access_token_encrypted from whatsapp_accounts w"
                " where w.disconnected_at is null and w.status = 'connected' and exists (select 1"
                " from message_templates t where t.gym_id = w.gym_id and t.status = 'pending')"
            )
        ).all()
    changed = 0
    for account in accounts:
        try:
            found = meta.connect(decrypt(account.access_token_encrypted)).list_templates(
                account.waba_id
            )
        except meta.SendError as error:
            logger.warning("templates not checked", extra={"detail": error.message[:200]})
            continue
        with db.begin() as conn:
            for name, template in found.items():
                status, reason = meta.verdict(template)
                changed += conn.execute(
                    text(
                        "update message_templates set status = :status, rejection_reason = :reason"
                        " where gym_id = :gym and name = :name and status = 'pending'"
                        " and status <> :status"
                    ),
                    {"gym": account.gym_id, "name": name, "status": status, "reason": reason},
                ).rowcount
    return changed


def practise_delivery() -> int:
    """In practice mode nobody reports delivery, so sent messages are marked delivered here."""
    if not meta.practising():
        return 0
    with db.begin() as conn:
        return conn.execute(
            text(
                "select app.record_status(w.id, o.wa_message_id, 'delivered', now(), null)"
                " from outbox o join whatsapp_accounts w"
                " on w.gym_id = o.gym_id and w.disconnected_at is null"
                " where o.status = 'sent' and o.wa_message_id like 'practice-%'"
            )
        ).rowcount
