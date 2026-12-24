"""Shared input types and the gym's calendar."""

import calendar
import re
from datetime import date, datetime, time, timedelta
from typing import Annotated
from zoneinfo import ZoneInfo

from pydantic import AfterValidator, BeforeValidator, Field, StringConstraints

from app.core.config import settings

TZ = ZoneInfo(settings.app_timezone)

Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]
Reason = Annotated[str, StringConstraints(strip_whitespace=True, min_length=3, max_length=300)]
Note = Annotated[str, StringConstraints(strip_whitespace=True, max_length=500)]
Rupees = Annotated[int, Field(ge=0, le=10_000_000)]


def normalise_phone(value: str) -> str | None:
    """A Pakistani mobile number as +923XXXXXXXXX, or None."""
    digits = re.sub(r"[\s\-().]", "", str(value))
    match = re.fullmatch(r"(?:\+?92|0092|0)?(3\d{9})", digits)
    return f"+92{match[1]}" if match else None


def check_phone(value: str) -> str:
    phone = normalise_phone(value)
    if not phone:
        raise ValueError("Enter a Pakistani mobile number, such as 0300 1234567.")
    return phone


def check_email(value: str) -> str:
    email = value.strip().lower()
    if len(email) > 254 or not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email):
        raise ValueError("Enter a valid email address.")
    return email


Phone = Annotated[str, BeforeValidator(check_phone)]
Email = Annotated[str, AfterValidator(check_email)]


def now() -> datetime:
    return datetime.now(TZ)


def today() -> date:
    return now().date()


def at(day: date, clock: time) -> datetime:
    return datetime.combine(day, clock, TZ)


def last_day(starts_on: date, value: int, unit: str) -> date:
    """The last day a plan covers. One month from 1 January ends on 31 January."""
    if unit == "day":
        return starts_on + timedelta(days=value - 1)
    months = starts_on.month - 1 + value
    year, month = starts_on.year + months // 12, months % 12 + 1
    days = calendar.monthrange(year, month)[1]
    if starts_on.day > days:  # 31 January plus one month: the whole of February
        return date(year, month, days)
    return date(year, month, starts_on.day) - timedelta(days=1)
