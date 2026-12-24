"""The information an owner gives the assistant. The worker makes it searchable."""

from datetime import datetime
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, UploadFile
from pydantic import BaseModel, StringConstraints

from app.core import limits
from app.core.errors import AppError
from app.core.permissions import Owner, OwnerVisits
from app.modules.assistant import knowledge

router = APIRouter(prefix="/gyms/{slug}/documents", tags=["assistant documents"])

MAX_BYTES = 10_000_000
MAX_DOCUMENTS = 100
DAILY_CHANGES = 100


class NewDocument(BaseModel):
    title: Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=120)]
    body: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=1, max_length=knowledge.MAX_TEXT)
    ]


class Document(BaseModel):
    id: UUID
    title: str
    status: str
    last_error: str | None
    updated_at: datetime


class DocumentText(Document):
    body: str


def count_change(ctx: Owner) -> None:
    """Every change is read by the AI again, which costs money."""
    if not limits.hit(("documents", str(ctx.gym_id), DAILY_CHANGES, 86400)):
        raise AppError(429, f"You can change {DAILY_CHANGES} documents a day. Continue tomorrow.")


def add(ctx: Owner, title: str, body: str) -> Document:
    if ctx.value("select count(*) from documents where gym_id = :gym") >= MAX_DOCUMENTS:
        raise AppError(409, f"A gym can have {MAX_DOCUMENTS} documents. Delete one first.")
    count_change(ctx)
    row = ctx.one(
        "insert into documents (gym_id, title, body) values (:gym, :title, :body) returning *",
        title=title,
        body=body,
    )
    ctx.audit("document_added", "document", row["id"])
    return row


@router.get("")
def list_documents(ctx: Owner) -> list[Document]:
    return ctx.all(
        "select id, title, status, last_error, updated_at from documents where gym_id = :gym"
        " order by lower(title)"
    )


@router.post("", status_code=201)
def type_document(ctx: Owner, body: NewDocument) -> Document:
    return add(ctx, body.title, body.body.replace("\x00", ""))


@router.post("/upload", status_code=201)
def upload_document(visit: OwnerVisits, file: UploadFile) -> Document:
    """Keeps the text only, not the file."""
    data = file.file.read(MAX_BYTES + 1)
    if len(data) > MAX_BYTES:
        raise AppError(413, "The file is larger than 10 MB.")
    name = (file.filename or "document").strip()
    # Reading can take seconds, so the database is not held open meanwhile.
    body = knowledge.read_file(name, data)
    with visit() as ctx:
        return add(ctx, name.rsplit(".", 1)[0][:120] or "Document", body)


@router.get("/{document_id}")
def read_document(ctx: Owner, document_id: UUID) -> DocumentText:
    return ctx.one("select * from documents where gym_id = :gym and id = :id", id=document_id)


@router.put("/{document_id}", status_code=204)
def edit_document(ctx: Owner, document_id: UUID, body: NewDocument) -> None:
    count_change(ctx)
    ctx.one(
        "update documents set title = :title, body = :body, status = 'uploaded', last_error = null"
        " where gym_id = :gym and id = :id returning id",
        id=document_id,
        title=body.title,
        body=body.body.replace("\x00", ""),
    )
    ctx.audit("document_changed", "document", document_id)


@router.post("/{document_id}/retry", status_code=204)
def retry_document(ctx: Owner, document_id: UUID) -> None:
    ctx.one(
        "update documents set status = 'uploaded', last_error = null"
        " where gym_id = :gym and id = :id and status = 'failed' returning id",
        id=document_id,
    )


@router.delete("/{document_id}", status_code=204)
def delete_document(ctx: Owner, document_id: UUID) -> None:
    ctx.one("delete from documents where gym_id = :gym and id = :id returning id", id=document_id)
    ctx.audit("document_deleted", "document", document_id)
