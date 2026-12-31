"""The worker's jobs. Each one is safe to repeat: it only does what is still missing."""

import logging

from sqlalchemy import text

from app.worker import db, reminders, sender
from app.worker.documents import process_documents

logger = logging.getLogger(__name__)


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
    update_calendar,
    expire_signups,
    reminders.cancel_stale,
    reminders.queue_reminders,
]
EVERY_QUARTER = [sender.check_templates]  # of an hour


def run(jobs: list) -> None:
    for job in jobs:
        try:
            count = job()
            if count:
                logger.info("job done", extra={"job": job.__name__, "count": count})
        except Exception:
            # One failing job must not stop the others. It is tried again soon.
            logger.exception("job failed", extra={"job": job.__name__})
