"""Turns every failure into one plain sentence for the user, and logs the rest."""

import logging

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy.exc import DBAPIError

logger = logging.getLogger("app.errors")


class AppError(Exception):
    """A failure the user can understand. The message is shown to them as it is."""

    def __init__(self, status: int, message: str, **extra):
        super().__init__(message)
        self.status, self.message, self.extra = status, message, extra


# Database rules a user can run into, by constraint name.
CONSTRAINTS = {
    "users_phone_key": "This phone number already has a login.",
    "users_email_key": "This email already has a login.",
    "plans_active_name": "There is already an active plan with this name.",
    "memberships_no_overlap": "These dates overlap another membership.",
    "freezes_no_overlap": "These dates overlap another freeze.",
    "sessions_coach_no_overlap": "The coach was just booked at this time. Pick another slot.",
    "sessions_member_no_overlap": "The member already has a session at this time.",
    "gym_users_one_active_owner": "This gym already has an owner.",
    "whatsapp_number_live_once": "This number is already connected to another gym.",
    "reminder_rules_gym_id_trigger_offset_days_key": "There is already a rule for that day.",
    "payments_gym_id_idempotency_key_key": "This payment was already recorded.",
}


def database_error(error: DBAPIError) -> AppError | None:
    diag = getattr(error.orig, "diag", None)
    state, name = getattr(error.orig, "sqlstate", None), getattr(diag, "constraint_name", None)
    if name in CONSTRAINTS:
        return AppError(409, CONSTRAINTS[name])
    if state == "42501":
        return AppError(403, "You are not allowed to do this.")
    if state == "23001" and diag:  # raised on purpose by our own database rules
        message = diag.message_primary
        return AppError(409, message[0].upper() + message[1:] + ".")
    if state in ("40001", "40P01"):
        return AppError(409, "Someone else changed this at the same moment. Try again.")
    return None


def reply(error: AppError) -> JSONResponse:
    return JSONResponse({"message": error.message, **error.extra}, error.status)


def field_name(location: tuple) -> str:
    names = [str(part) for part in location[1:] if not isinstance(part, int)]
    return names[-1].replace("_", " ").capitalize() if names else "The form"


def install(app: FastAPI) -> None:
    @app.exception_handler(AppError)
    def app_error(_: Request, error: AppError):
        return reply(error)

    @app.exception_handler(RequestValidationError)
    def invalid(_: Request, error: RequestValidationError):
        first = error.errors()[0]
        reason = first["msg"].removeprefix("Value error, ")
        # Our own checks are full sentences already.
        ours = first["type"] == "value_error"
        return JSONResponse(
            {"message": reason if ours else f"{field_name(first['loc'])}: {reason}"}, 422
        )

    @app.exception_handler(DBAPIError)
    def database(request: Request, error: DBAPIError):
        known = database_error(error)
        if known:
            return reply(known)
        # Only the code and rule: the full text can hold personal details.
        diag = getattr(error.orig, "diag", None)
        logger.error(
            "database error",
            extra={
                "path": request.scope.get("route").path if request.scope.get("route") else None,
                "sqlstate": getattr(error.orig, "sqlstate", None),
                "constraint": getattr(diag, "constraint_name", None),
                "detail": getattr(diag, "message_primary", type(error.orig).__name__),
            },
        )
        return reply(AppError(500, "Something went wrong. Please try again."))
