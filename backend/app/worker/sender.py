"""Sends queued WhatsApp messages with retries. Built in Stage 8."""

import logging

logger = logging.getLogger(__name__)


def start() -> None:
    logger.info("sender ready (no work yet)")
