"""Reads a gym's own Excel or CSV file and checks every row. Nothing here touches the database."""

import csv
import io
import re
import zipfile
from datetime import date, datetime, timedelta

from openpyxl import Workbook, load_workbook

from app.core.errors import AppError
from app.core.values import last_day, normalise_phone, today

MAX_BYTES = 5 * 1024 * 1024
MAX_ROWS = 5000
MAX_COLUMNS = 40

# Our columns, the title used in the template, and names we recognise in other files.
FIELDS = {
    "full_name": ("Name", "name full member customer client"),
    "phone": ("WhatsApp number", "phone mobile whatsapp contact cell number"),
    "joined_on": ("Joined on", "join joined admission registration"),
    "plan": ("Plan", "plan package"),
    "starts_on": ("Membership start", "start starts from"),
    "expires_on": ("Membership expiry", "expiry expires end ends valid till due"),
    "dues": ("Dues (Rs)", "dues balance outstanding remaining pending arrears"),
    "paid_amount": ("Last payment (Rs)", "paid payment received"),
    "paid_on": ("Last payment date", ""),
}
REQUIRED = ("full_name", "phone")
DATE_ORDERS = {"dmy": (2, 1, 0), "mdy": (2, 0, 1), "ymd": (0, 1, 2)}
MONTHS = "jan feb mar apr may jun jul aug sep oct nov dec".split()


def template() -> bytes:
    book = Workbook()
    sheet = book.active
    sheet.title = "Members"
    sheet.append([title for title, _ in FIELDS.values()])
    for index, (title, _) in enumerate(FIELDS.values(), 1):
        sheet.column_dimensions[sheet.cell(1, index).column_letter].width = len(title) + 6
    out = io.BytesIO()
    book.save(out)
    return out.getvalue()


def cell_text(value) -> str:
    if value is None:
        return ""
    if isinstance(value, datetime | date):
        return value.strftime("%Y-%m-%d")
    if isinstance(value, float) and value.is_integer():
        value = int(value)
    return str(value).strip()[:200]


def read_file(name: str, data: bytes) -> tuple[list[str], list[dict]]:
    """The column names, and each row as {column: text} with its row number in the file."""
    if len(data) > MAX_BYTES:
        raise AppError(413, "The file can be 5 MB at most.")
    try:
        if name.lower().endswith(".xlsx"):
            lines = read_excel(data)
        elif name.lower().endswith(".csv"):
            lines = read_csv(data)
        else:
            raise AppError(422, "Use an Excel (.xlsx) or CSV file.")
        lines = [(n, [cell_text(v) for v in line]) for n, line in lines]
    except AppError:
        raise
    except Exception as error:
        raise AppError(422, "This file could not be read. Save it again and retry.") from error

    lines = [(n, line) for n, line in lines if any(line)]
    if len(lines) < 2:
        raise AppError(422, "The file needs a row of column names and at least one member.")
    if len(lines) - 1 > MAX_ROWS:
        raise AppError(422, "The file can have 5,000 rows at most. Split it into parts.")
    headers = lines[0][1]
    while headers and not headers[-1]:
        headers.pop()
    if len(headers) > MAX_COLUMNS:
        raise AppError(422, "The file has too many columns.")
    headers = [title or f"Column {i}" for i, title in enumerate(headers, 1)]
    if len(set(headers)) != len(headers):
        raise AppError(422, "Two columns have the same name. Rename one and retry.")
    return headers, [
        {"row_number": n, "raw": dict(zip(headers, line + [""] * len(headers), strict=False))}
        for n, line in lines[1:]
    ]


def read_excel(data: bytes) -> list:
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        # A small file can unpack to something huge.
        if sum(item.file_size for item in archive.infolist()) > 100 * 1024 * 1024:
            raise AppError(413, "This file is too large when opened.")
    sheet = load_workbook(io.BytesIO(data), read_only=True, data_only=True).worksheets[0]
    rows = sheet.iter_rows(values_only=True, max_col=MAX_COLUMNS + 1, max_row=MAX_ROWS * 2)
    return list(enumerate(rows, 1))


def read_csv(data: bytes) -> list:
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = data.decode("cp1252")
    first = text.split("\n", 1)[0]
    delimiter = max(",;\t", key=first.count)
    return list(enumerate(csv.reader(io.StringIO(text, newline=""), delimiter=delimiter), 1))


def guess_columns(headers: list[str]) -> dict[str, str]:
    """Matches titles we know. The person importing sees and can change every match."""
    found: dict[str, str] = {}
    for field, (title, _) in FIELDS.items():
        for header in headers:
            if header.lower() == title.lower():
                found[field] = header
    for field, (_, known) in FIELDS.items():
        if field in found:
            continue
        for header in headers:
            words = set(re.findall(r"[a-z]+", header.lower()))
            if header not in found.values() and words & set(known.split()):
                found[field] = header
                break
    return found


def read_date(value: str, order: str | None) -> date:
    """Raises ValueError with the reason. An unclear date is never guessed."""
    text = value.strip().lower()
    named = re.fullmatch(r"(\d{1,2})[\s\-/.]*([a-z]{3,9})\.?[\s\-/.,]*(\d{4})", text)
    if named and named[2][:3] in MONTHS:
        year, month, day = int(named[3]), MONTHS.index(named[2][:3]) + 1, int(named[1])
    else:
        # Excel files saved as CSV sometimes add a midnight time.
        parts = re.fullmatch(
            r"(\d{1,4})[\-/. ](\d{1,2})[\-/. ](\d{1,4})(?:[ t]00:00(?::00)?)?", text
        )
        if not parts:
            raise ValueError(f"'{value}' is not a date")
        numbers = [int(part) for part in parts.groups()]
        if len(parts[1]) == 4:
            year, month, day = numbers
        elif order:
            year, month, day = (numbers[place] for place in DATE_ORDERS[order])
            if len(parts.group(DATE_ORDERS[order][0] + 1)) <= 2:
                year += 2000
        elif len(parts[3]) == 4 and numbers[0] > 12:
            day, month, year = numbers
        elif len(parts[3]) == 4 and numbers[1] > 12:
            month, day, year = numbers
        elif len(parts[3]) == 4 and numbers[0] == numbers[1]:
            day, month, year = numbers
        else:
            raise ValueError(f"'{value}' is unclear: choose the file's date format")
    try:
        result = date(year, month, day)
    except ValueError:
        raise ValueError(f"'{value}' is not a real date") from None
    if not date(1990, 1, 1) <= result <= today() + timedelta(days=366 * 5):
        raise ValueError(f"'{value}' looks wrong: check the year")
    return result


def read_amount(value: str) -> int:
    text = re.sub(r"^(rs\.?|pkr)\s*|\s*(/-|rs\.?|pkr)$", "", value.strip().lower())
    match = re.fullmatch(r"(\d[\d,]*)(?:\.0+)?", text)
    if text in ("", "-", "nil", "none"):
        return 0
    if not match:
        raise ValueError(f"'{value}' is not an amount in whole rupees")
    amount = int(match[1].replace(",", ""))
    if amount > 10_000_000:
        raise ValueError(f"'{value}' is too large")
    return amount


def first_day(expires_on: date, value: int, unit: str) -> date:
    """The start date that makes a plan end on this expiry."""
    start = expires_on - timedelta(days=(value if unit == "day" else value * 31))
    while last_day(start, value, unit) < expires_on:
        start += timedelta(days=1)
    return start


def check_row(raw: dict, columns: dict, order: str | None, plans: dict) -> tuple[dict, list[str]]:
    """The row in our own format, and every reason it cannot be imported."""
    row: dict = {}
    errors: list[str] = []

    def text(field: str) -> str:
        return raw.get(columns.get(field, ""), "").strip()

    def read(field: str, reader):
        try:
            return reader(text(field)) if text(field) else None
        except ValueError as error:
            errors.append(f"{FIELDS[field][0]}: {error}")
            return None

    row["full_name"] = text("full_name")[:100]
    if not row["full_name"]:
        errors.append("Name is missing")
    row["phone"] = normalise_phone(text("phone"))
    if not row["phone"]:
        shown = text("phone")
        errors.append(
            f"'{shown}' is not a Pakistani mobile number" if shown else "WhatsApp number is missing"
        )
    for field in ("joined_on", "starts_on", "expires_on", "paid_on"):
        row[field] = read(field, lambda value: read_date(value, order))
    for field in ("dues", "paid_amount"):
        row[field] = read(field, read_amount) or 0

    plan = plans.get(text("plan").lower())
    row["plan_id"] = plan and plan["id"]
    if text("plan") and not plan:
        errors.append(f"Plan '{text('plan')}' is not matched to one of your plans")
    if plan and not row["expires_on"] and not text("expires_on"):
        errors.append("Membership expiry is missing")
    if (row["expires_on"] or row["starts_on"]) and not text("plan"):
        errors.append("Plan is missing")
    if plan and row["expires_on"] and not text("starts_on"):
        row["starts_on"] = first_day(
            row["expires_on"], plan["duration_value"], plan["duration_unit"]
        )
    if row["starts_on"] and row["expires_on"] and row["expires_on"] < row["starts_on"]:
        errors.append("Membership expiry is before its start")
    if row["paid_amount"] and not text("paid_on"):
        errors.append("Last payment date is missing")
    if row["paid_on"] and row["paid_on"] > today():
        errors.append("Last payment date is in the future")
    row["joined_on"] = row["joined_on"] or row["starts_on"] or today()
    return row, errors
