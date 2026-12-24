"""Turns documents into searchable pieces, and finds the pieces that fit a question."""

import io
import re
import time
import zipfile
from uuid import UUID

import docx
import pypdf
from sqlalchemy import Connection, text

from app.core.errors import AppError
from app.core.tenancy import Context
from app.modules.assistant import ai

PIECE = 1200  # characters
MAX_TEXT = 400_000
MAX_PAGES = 300
MAX_SECONDS = 15
MAX_UNZIPPED = 60_000_000


def read_file(name: str, data: bytes) -> str:
    kind = name.lower().rsplit(".", 1)[-1]
    try:
        if kind == "pdf":
            pages = pypdf.PdfReader(io.BytesIO(data)).pages
            if len(pages) > MAX_PAGES:
                raise AppError(422, f"This PDF has more than {MAX_PAGES} pages.")
            found = read_pages(pages)
        elif kind == "docx":
            with zipfile.ZipFile(io.BytesIO(data)) as inside:
                if sum(item.file_size for item in inside.infolist()) > MAX_UNZIPPED:
                    raise AppError(422, "This file is too large when opened.")
            document = docx.Document(io.BytesIO(data))
            rows = [[c.text for c in row.cells] for t in document.tables for row in t.rows]
            lines = [p.text for p in document.paragraphs] + [" | ".join(row) for row in rows]
            found = "\n\n".join(lines)
        elif kind == "txt":
            found = data.decode("utf-8-sig")
        else:
            raise AppError(422, "Use a PDF, Word (.docx) or text (.txt) file.")
    except AppError:
        raise
    except Exception as error:  # each library raises its own errors for damaged files
        raise AppError(422, "This file could not be read. Is it damaged or locked?") from error
    found = found.replace("\x00", "").strip()
    if not found:
        raise AppError(422, "No text was found. A scanned document must be typed in.")
    if len(found) > MAX_TEXT:
        raise AppError(422, "This document is too long. Split it into smaller ones.")
    return found


def read_pages(pages) -> str:
    """Stops early, so a small file made to be slow cannot keep the server busy."""
    found, started = "", time.monotonic()
    for page in pages:
        found += page.extract_text() + "\n\n"
        if len(found) > MAX_TEXT:
            break  # refused as too long
        if time.monotonic() - started > MAX_SECONDS:
            raise AppError(422, "This PDF takes too long to read. Paste its text instead.")
    return found


def split(body: str) -> list[str]:
    """Pieces of about PIECE characters, cut between paragraphs or sentences where possible."""
    pieces, current = [], ""
    for part in re.split(r"\n\s*\n|(?<=[.!?])\s+", body):
        if current and len(current) + len(part) >= PIECE:
            pieces.append(current)
            current = ""
        while len(part) > PIECE:  # one endless sentence
            pieces.append(part[:PIECE])
            part = part[PIECE:]
        current = f"{current}\n{part}".strip()
    return [piece for piece in [*pieces, current] if piece.strip()]


def save_pieces(conn: Connection, document: dict, embedded: list[tuple[str, list[float]]]) -> None:
    ids = {"gym": document["gym_id"], "id": document["id"]}
    conn.execute(text("delete from chunks where gym_id = :gym and document_id = :id"), ids)
    conn.execute(
        text(
            "insert into chunks (gym_id, document_id, position, content, model_name, embedding)"
            " values (:gym, :id, :position, :content, :model, cast(:vector as extensions.vector))"
        ),
        [
            ids
            | {"position": n, "content": content, "vector": str(vector)}
            | {"model": ai.embedding_model().name}
            for n, (content, vector) in enumerate(embedded)
        ],
    )


def embed(document: dict) -> list[tuple[str, list[float]]]:
    pieces = split(document["body"])
    vectors = ai.embedding_model().documents(document["title"], pieces)
    return list(zip(pieces, vectors, strict=True))


def search(ctx: Context, gym_id: UUID, vector: list[float]) -> list[dict]:
    """The five closest pieces of this gym's documents. Row security limits it to the gym too."""
    # Without this, other gyms' pieces could use up the index results before the filter.
    ctx.run("select set_config('hnsw.iterative_scan', 'strict_order', true)")
    return ctx.all(
        "select d.title, c.content from chunks c"
        " join documents d on d.gym_id = c.gym_id and d.id = c.document_id"
        " where c.gym_id = :gym_id and c.embedding is not null"
        " order by c.embedding operator(extensions.<=>) cast(:vector as extensions.vector) limit 5",
        gym_id=gym_id,
        vector=str(vector),
    )
