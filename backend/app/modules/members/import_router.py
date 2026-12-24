"""Bringing a gym's existing members in, with support access. The owner reviews and confirms."""

from datetime import date, datetime
from typing import Annotated, Literal
from uuid import UUID, uuid4

from fastapi import APIRouter, Response, UploadFile
from pydantic import BaseModel, Field

from app.core.errors import AppError
from app.core.permissions import Owner, Superadmin, Support
from app.core.tenancy import Context
from app.modules.members import imports
from app.modules.plans.router import PlanBody, add_plan

router = APIRouter(tags=["import"])

SUPPORT = "/admin/gyms/{gym_id}/imports"
Text = Annotated[str, Field(max_length=200)]


class Mapping(BaseModel):
    columns: dict[Text, Text]
    date_format: Literal["dmy", "mdy", "ymd"] | None = None
    plans: dict[Text, UUID] = {}  # a plan name in the file, and which of the gym's plans it is


class ImportRow(BaseModel):
    id: UUID
    row_number: int
    raw: dict[str, str]
    status: str
    errors: list[str]


class PlanName(BaseModel):
    id: UUID
    name: str


class Batch(BaseModel):
    id: UUID
    file_name: str
    status: str
    created_at: datetime
    confirmed_at: datetime | None
    members: int
    total_dues: int


class BatchDetail(Batch):
    headers: list[str]
    fields: dict[str, str]
    mapping: dict
    counts: dict[str, int]
    unmatched_plans: list[str]
    plans: list[PlanName]
    sample: list[dict[str, str]]
    problems: list[ImportRow]


class Confirm(BaseModel):
    members_agreed: bool  # to WhatsApp messages from the gym


class FixRow(BaseModel):
    action: Literal["fix", "skip", "keep"]
    values: dict[Text, Text] = {}


class ImportedMember(BaseModel):
    full_name: str
    phone: str | None
    plan_name: str | None
    expires_on: date | None
    dues: int


class Review(Batch):
    rows: list[ImportedMember]


BATCHES = """
    select b.*,
      (select count(*) from import_rows r where r.gym_id = b.gym_id and r.batch_id = b.id
        and r.status = 'imported') as members,
      (select coalesce(sum(c.amount), 0) from charges c where c.gym_id = b.gym_id
        and c.import_batch_id = b.id and c.kind = 'opening_balance') as total_dues
    from import_batches b where b.gym_id = :gym
"""


@router.get("/admin/import-template")
def import_template(_: Superadmin) -> Response:
    kind = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    return Response(imports.template(), media_type=kind)


@router.get(SUPPORT)
def list_imports(ctx: Support) -> list[Batch]:
    return ctx.all(f"{BATCHES} order by b.created_at desc")


@router.post(SUPPORT, status_code=201)
def upload(ctx: Support, file: UploadFile) -> dict[str, UUID]:
    data = file.file.read(imports.MAX_BYTES + 1)
    headers, rows = imports.read_file(file.filename or "", data)
    # The gym's last mapping is offered again when the same columns come back.
    last = ctx.value(
        "select mapping from import_batches where gym_id = :gym and mapping -> 'headers' = :headers"
        " order by created_at desc limit 1",
        headers={"list": headers},
    )
    mapping = last or {"columns": imports.guess_columns(headers), "plans": {}}
    batch_id = uuid4()
    ctx.run(
        "insert into import_batches (id, gym_id, file_name, mapping)"
        " values (:id, :gym, :name, :mapping)",
        id=batch_id,
        name=(file.filename or "file")[-100:],
        mapping=mapping | {"headers": {"list": headers}, "keep": []},
    )
    ctx.run(
        "insert into import_rows (gym_id, batch_id, row_number, raw, status)"
        " select :gym, :batch, r.row_number, r.raw, 'error'"
        " from jsonb_to_recordset(cast(:rows as jsonb) -> 'rows')"
        " as r (row_number int, raw jsonb)",
        batch=batch_id,
        rows={"rows": rows},
    )
    ctx.audit("import_uploaded", "import", batch_id, rows=len(rows))
    return {"id": batch_id}


def lock(ctx: Context, batch_id: UUID) -> dict:
    batch = ctx.one(
        "select * from import_batches where gym_id = :gym and id = :id for update", id=batch_id
    )
    if batch["status"] not in ("uploaded", "previewed"):
        raise AppError(409, "This file was already imported.")
    return batch


def gym_plans(ctx: Context) -> list[dict]:
    return ctx.all(
        "select id, name, duration_value, duration_unit from plans"
        " where gym_id = :gym and archived_at is null order by name"
    )


def plan_lookup(plans: list[dict], mapping: dict) -> dict:
    """Plan names in the file, in lower case, to the gym's plans."""
    by_id = {str(plan["id"]): plan for plan in plans}
    chosen = {
        name.lower(): by_id[plan_id]
        for name, plan_id in mapping.get("plans", {}).items()
        if plan_id in by_id
    }
    return {plan["name"].lower(): plan for plan in plans} | chosen


def check(ctx: Context, batch: dict) -> list[dict]:
    """Checks every row again and saves the result. Returns the rows ready to import."""
    mapping = batch["mapping"]
    plans = plan_lookup(gym_plans(ctx), mapping)
    keep = set(mapping.get("keep", []))
    known = {
        row["phone"]
        for row in ctx.all(
            "select phone from members where gym_id = :gym and archived_at is null"
            " and phone is not null"
        )
    }
    seen: dict[str, int] = {}
    ready, results = [], []
    rows = ctx.all(
        "select row_number, raw, status from import_rows where gym_id = :gym and batch_id = :id"
        " order by row_number",
        id=batch["id"],
    )
    for row in rows:
        if row["status"] == "skipped":
            continue
        number = row["row_number"]
        values, errors = imports.check_row(
            row["raw"], mapping["columns"], mapping.get("date_format"), plans
        )
        status = "error" if errors else "valid"
        if not errors and number not in keep:
            if values["phone"] in seen:
                errors = [f"Same number as row {seen[values['phone']]}"]
            elif values["phone"] in known:
                errors = ["This number already belongs to a member"]
            status = "duplicate" if errors else "valid"
        if status == "valid":
            seen.setdefault(values["phone"], number)
            ready.append(values | {"row_number": number})
        results.append({"n": number, "s": status, "e": errors})
    ctx.run(
        "update import_rows t set status = r.s, errors = r.e"
        " from jsonb_to_recordset(cast(:rows as jsonb) -> 'rows') as r (n int, s text, e jsonb)"
        " where t.gym_id = :gym and t.batch_id = :id and t.row_number = r.n",
        id=batch["id"],
        rows={"rows": results},
    )
    return ready


def read_batch(ctx: Context, batch_id: UUID) -> BatchDetail:
    batch = ctx.one(f"{BATCHES} and b.id = :id", id=batch_id)
    rows = ctx.all(
        "select * from import_rows where gym_id = :gym and batch_id = :id order by row_number",
        id=batch_id,
    )
    mapping = batch["mapping"]
    plans = gym_plans(ctx)
    lookup = plan_lookup(plans, mapping)
    column = mapping["columns"].get("plan", "")
    names = {row["raw"].get(column, "").strip() for row in rows if row["status"] != "skipped"}
    counts: dict[str, int] = {}
    for row in rows:
        counts[row["status"]] = counts.get(row["status"], 0) + 1
    if batch["status"] == "previewed":
        dues = mapping["columns"].get("dues", "")
        for row in rows:
            if row["status"] == "valid":
                batch["total_dues"] += imports.read_amount(row["raw"].get(dues, ""))
        batch["members"] = counts.get("valid", 0)
    problems = [r | {"errors": r["errors"] or []} for r in rows if r["errors"]]
    return BatchDetail(
        **batch
        | {
            "headers": mapping["headers"]["list"],
            "fields": {name: title for name, (title, _) in imports.FIELDS.items()},
            "counts": counts,
            "unmatched_plans": sorted(n for n in names if n and n.lower() not in lookup),
            "plans": plans,
            "sample": [row["raw"] for row in rows[:3]],
            "problems": problems[:200],
        }
    )


@router.get(f"{SUPPORT}/{{batch_id}}")
def read_import(ctx: Support, batch_id: UUID) -> BatchDetail:
    return read_batch(ctx, batch_id)


@router.put(f"{SUPPORT}/{{batch_id}}/mapping")
def preview(ctx: Support, batch_id: UUID, body: Mapping) -> BatchDetail:
    """Saves which column is which, then checks every row. Nothing is imported yet."""
    batch = lock(ctx, batch_id)
    headers = batch["mapping"]["headers"]["list"]
    columns = {field: header for field, header in body.columns.items() if header}
    if not columns.keys() <= imports.FIELDS.keys() or not set(columns.values()) <= set(headers):
        raise AppError(422, "Choose columns that are in the file.")
    if len(set(columns.values())) != len(columns):
        raise AppError(422, "Each column can be used once.")
    missing = [imports.FIELDS[f][0] for f in imports.REQUIRED if f not in columns]
    if missing:
        raise AppError(422, f"Choose the column for: {', '.join(missing)}.")
    batch["mapping"] |= {
        "columns": columns,
        "date_format": body.date_format,
        "plans": {name: str(plan) for name, plan in body.plans.items()},
    }
    ctx.run(
        "update import_batches set mapping = :mapping, status = 'previewed'"
        " where gym_id = :gym and id = :id",
        id=batch_id,
        mapping=batch["mapping"],
    )
    check(ctx, batch)
    return read_batch(ctx, batch_id)


@router.post(f"{SUPPORT}/{{batch_id}}/plans", status_code=201)
def add_missing_plan(ctx: Support, batch_id: UUID, body: PlanBody) -> dict[str, UUID]:
    lock(ctx, batch_id)
    return add_plan(ctx, body)


@router.put(f"{SUPPORT}/{{batch_id}}/rows/{{row_id}}")
def fix_row(ctx: Support, batch_id: UUID, row_id: UUID, body: FixRow) -> BatchDetail:
    """Corrects a row, leaves it out, or keeps a duplicate (such as a family sharing a number)."""
    batch = lock(ctx, batch_id)
    row = ctx.one(
        "select row_number, raw from import_rows"
        " where gym_id = :gym and batch_id = :batch and id = :id",
        batch=batch_id,
        id=row_id,
    )
    if body.action == "keep":
        batch["mapping"]["keep"].append(row["row_number"])
        ctx.run(
            "update import_batches set mapping = :mapping where gym_id = :gym and id = :id",
            id=batch_id,
            mapping=batch["mapping"],
        )
    else:
        changes = {k: v for k, v in body.values.items() if k in row["raw"]}
        ctx.run(
            "update import_rows set raw = :raw, status = :status, errors = null"
            " where gym_id = :gym and id = :id",
            id=row_id,
            raw=row["raw"] | changes,
            status="skipped" if body.action == "skip" else "error",
        )
    check(ctx, batch)
    return read_batch(ctx, batch_id)


@router.post(f"{SUPPORT}/{{batch_id}}/run")
def run_import(ctx: Support, batch_id: UUID) -> BatchDetail:
    """Imports every valid row in one step. Sends no messages and creates no logins."""
    batch = lock(ctx, batch_id)
    if batch["status"] != "previewed":
        raise AppError(409, "Preview the file first.")
    ready = check(ctx, batch)
    if not ready:
        raise AppError(409, "There are no valid rows to import.")
    for row in ready:
        for name in ("member", "membership", "history", "payment", "dues_charge"):
            row[name] = str(uuid4())
        for name, value in row.items():
            if isinstance(value, date | UUID):
                row[name] = str(value)
    ctx.run(
        """
        create temporary table import_ready on commit drop as
        select * from jsonb_to_recordset(cast(:rows as jsonb) -> 'rows') as r (
          row_number int, full_name text, phone text, joined_on date, plan_id uuid, starts_on date,
          expires_on date, dues int, paid_amount int, paid_on date, member uuid, membership uuid,
          history uuid, payment uuid, dues_charge uuid)
        """,
        rows={"rows": ready},
    )
    # Inserts only, never updates: that is how an undo knows nobody edited these records since.
    for statement in (
        "insert into members (id, gym_id, branch_id, full_name, phone, joined_on, import_batch_id)"
        " select member, :gym,"
        " (select id from branches where gym_id = :gym order by created_at limit 1),"
        " full_name, phone, joined_on, :id from import_ready",
        "insert into memberships (id, gym_id, member_id, plan_id, starts_on, expires_on,"
        " agreed_fee, import_batch_id)"
        " select r.membership, :gym, r.member, r.plan_id, r.starts_on, r.expires_on, p.fee, :id"
        " from import_ready r join plans p on p.gym_id = :gym and p.id = r.plan_id",
        "insert into charges (id, gym_id, member_id, membership_id, kind, description, amount,"
        " due_on, import_batch_id)"
        " select history, :gym, member, case when plan_id is not null then membership end,"
        " 'membership', 'Paid before RepDesk', paid_amount, paid_on, :id"
        " from import_ready where paid_amount > 0",
        "insert into payments (id, gym_id, branch_id, member_id, amount, received_at,"
        " idempotency_key, import_batch_id)"
        " select payment, :gym,"
        " (select id from branches where gym_id = :gym order by created_at limit 1),"
        " member, paid_amount, paid_on::timestamp at time zone 'Asia/Karachi', payment, :id"
        " from import_ready where paid_amount > 0 order by paid_on, row_number",
        "insert into payment_allocations (gym_id, payment_id, charge_id, amount)"
        " select :gym, payment, history, paid_amount from import_ready where paid_amount > 0",
        "insert into charges (id, gym_id, member_id, kind, amount, due_on, import_batch_id)"
        " select dues_charge, :gym, member, 'opening_balance', dues,"
        " least(coalesce(starts_on, app.today()), app.today()), :id"
        " from import_ready where dues > 0",
        "update import_rows t set status = 'imported', member_id = r.member from import_ready r"
        " where t.gym_id = :gym and t.batch_id = :id and t.row_number = r.row_number",
        "update import_batches set status = 'imported' where gym_id = :gym and id = :id",
    ):
        ctx.run(statement, **({"id": batch_id} if ":id" in statement else {}))
    ctx.run("drop table import_ready")
    ctx.audit("import_done", "import", batch_id, members=len(ready))
    return read_batch(ctx, batch_id)


@router.post(f"{SUPPORT}/{{batch_id}}/undo", status_code=204)
def undo_import(ctx: Support, batch_id: UUID) -> None:
    ctx.run("select app.undo_import(:gym, :id)", id=batch_id)
    ctx.audit("import_undone", "import", batch_id)


@router.get("/gyms/{slug}/imports")
def imports_to_review(ctx: Owner) -> list[Batch]:
    return ctx.all(
        f"{BATCHES} and b.status in ('imported', 'confirmed', 'undone') order by b.created_at desc"
    )


@router.get("/gyms/{slug}/imports/{batch_id}")
def review(ctx: Owner, batch_id: UUID) -> Review:
    batch = ctx.one(f"{BATCHES} and b.id = :id", id=batch_id)
    rows = ctx.all(
        "select m.full_name, m.phone, p.name as plan_name, ms.expires_on,"
        " coalesce(c.amount, 0) as dues"
        " from import_rows r join members m on m.gym_id = r.gym_id and m.id = r.member_id"
        " left join memberships ms on ms.gym_id = r.gym_id and ms.member_id = m.id"
        "   and ms.import_batch_id = r.batch_id"
        " left join plans p on p.gym_id = r.gym_id and p.id = ms.plan_id"
        " left join charges c on c.gym_id = r.gym_id and c.member_id = m.id"
        "   and c.import_batch_id = r.batch_id and c.kind = 'opening_balance'"
        " where r.gym_id = :gym and r.batch_id = :id and r.status = 'imported'"
        " order by r.row_number",
        id=batch_id,
    )
    return Review(**batch, rows=rows)


@router.post("/gyms/{slug}/imports/{batch_id}/confirm", status_code=204)
def confirm(ctx: Owner, batch_id: UUID, body: Confirm) -> None:
    """The owner says the data is right. Reminders for these members start after this."""
    ctx.one(
        "update import_batches set status = 'confirmed', confirmed_at = now(),"
        " confirmed_by = :user, members_agreed = :agreed where gym_id = :gym"
        " and id = :id and status = 'imported'"
        " returning id",
        id=batch_id,
        user=ctx.user_id,
        agreed=body.members_agreed,
    )
    ctx.audit("import_confirmed", "import", batch_id, members_agreed=body.members_agreed)
