"""Makes new and changed documents searchable for the assistant."""

import logging

from sqlalchemy import text

from app.core.errors import AppError
from app.modules.assistant import ai, knowledge
from app.worker import db

logger = logging.getLogger(__name__)

# "processing" for ten minutes means the worker was stopped half way, so it starts again.
CLAIM = """
    update documents set status = 'processing' where id = (
      select id from documents
      where (status = 'uploaded'
          and (last_error is null or updated_at < now() - interval '1 minute'))
        or (status = 'processing' and updated_at < now() - interval '10 minutes')
      order by updated_at limit 1 for update skip locked
    ) returning id, gym_id, title, body, updated_at
"""
FINISH = (
    "update documents set status = :status, last_error = :error"
    " where gym_id = :gym and id = :id and updated_at = :seen"
)


def process_documents() -> int:
    """One document at a time. If the owner changes it meanwhile, the result is thrown away."""
    with db.begin() as conn:
        document = conn.execute(text(CLAIM)).mappings().first()
    if not document:
        return 0
    known = {k: document[k] for k in ("id",)} | {"gym": document["gym_id"]}
    known["seen"] = document["updated_at"]
    try:
        embedded = knowledge.embed(document)
        status, error = "ready", None
    except ai.AIUnavailable:
        embedded, status, error = [], "uploaded", "The AI service is busy. Trying again."
    except AppError as problem:
        embedded, status, error = [], "failed", problem.message
    except Exception:
        logger.exception("document failed", extra={"document_id": str(document["id"])})
        embedded, status, error = [], "failed", "This document could not be processed."
    with db.begin() as conn:
        done = conn.execute(text(FINISH), known | {"status": status, "error": error}).rowcount
        if done and embedded:
            knowledge.save_pieces(conn, document, embedded)
    return 1
