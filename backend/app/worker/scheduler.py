"""The worker's jobs. Each one is safe to repeat: it only does what is still missing."""

import logging

from sqlalchemy import text

from app.worker import db, reminders, sender
from app.worker.documents import process_documents

logger = logging.getLogger(__name__)


def create_invoices() -> int:
    """This month's fee for each active gym, starting the month after the gym was created."""
    with db.begin() as conn:
        return conn.execute(
            text(
                "insert into saas_invoices (gym_id, period_month, amount, due_on)"
                " select g.id, m.first_day, a.monthly_fee, m.first_day + a.due_day - 1"
                " from gyms g join gym_accounts a on a.gym_id = g.id,"
                " lateral (select date_trunc('month', app.today())::date as first_day) m"
                " where g.status = 'active' and a.monthly_fee > 0"
                " and app.local_day(g.created_at) < m.first_day"
                " on conflict (gym_id, period_month) do nothing"
            )
        ).rowcount


def expire_signups() -> int:
    with db.begin() as conn:
        return conn.execute(
            text(
                "update signup_requests set status = 'expired'"
                " where status = 'pending' and expires_at < now()"
            )
        ).rowcount


def update_calendar() -> int:
    with db.begin() as conn:
        tidied = conn.execute(text("select app.tidy_sessions()")).scalar()
        return tidied + conn.execute(text("select app.fill_assignments()")).scalar()


OFTEN = [sender.send_waiting, sender.practise_delivery, process_documents]
EVERY_MINUTE = [
    create_invoices,
    update_calendar,
    expire_signups,
    reminders.cancel_stale,
    reminders.queue_reminders,
]


def run(jobs: list) -> None:
    for job in jobs:
        try:
            count = job()
            if count:
                logger.info("job done", extra={"job": job.__name__, "count": count})
        except Exception:
            # One failing job must not stop the others. It is tried again soon.
            logger.exception("job failed", extra={"job": job.__name__})
