"""Finds due reminders and writes them to the outbox. Built in Stage 8."""

import logging

logger = logging.getLogger(__name__)


def start() -> None:
    logger.info("scheduler ready (no work yet)")
