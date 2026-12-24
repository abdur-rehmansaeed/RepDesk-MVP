"""Signing in, and choosing your own password."""

import re
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Request
from pydantic import AfterValidator, BaseModel, StringConstraints

from app.core import auth, limits
from app.core.auth import Token
from app.core.errors import AppError
from app.core.permissions import check_access
from app.core.tenancy import Context, open_context
from app.core.values import normalise_phone

router = APIRouter(prefix="/auth", tags=["accounts"])

QUARTER_HOUR = 15 * 60


def check_password(value: str) -> str:
    if len(value) < 8 or not re.search(r"[A-Za-z]", value) or not re.search(r"\d", value):
        raise ValueError("Use at least 8 characters, with a letter and a number.")
    if len(value.encode()) > 72:
        raise ValueError("This password is too long.")
    return value


class SignIn(BaseModel):
    login: Annotated[str, StringConstraints(strip_whitespace=True, min_length=3, max_length=254)]
    password: Annotated[str, StringConstraints(min_length=1, max_length=200)]


class ChangePassword(BaseModel):
    current_password: Annotated[str, StringConstraints(min_length=1, max_length=200)]
    new_password: Annotated[str, AfterValidator(check_password)]


class Me(BaseModel):
    user_id: UUID
    full_name: str
    email: str | None
    phone: str | None
    is_superadmin: bool
    must_change_password: bool
    role: str | None
    gym_name: str | None
    gym_slug: str | None
    needs_mfa: bool


class Session(BaseModel):
    access_token: str
    refresh_token: str
    me: Me


def describe(token: dict, person: dict) -> Me:
    return Me(**person, needs_mfa=person["is_superadmin"] and token.get("aal") != "aal2")


def checked_sign_in(login: str, password: str, address: str) -> dict:
    """Signs in, allowing 5 wrong passwords per account and 20 per address in 15 minutes."""
    if not limits.hit(
        ("login-address", address, 20, QUARTER_HOUR), ("login-account", login, 5, QUARTER_HOUR)
    ):
        raise AppError(429, "Too many attempts. Try again in 15 minutes.")
    session = auth.sign_in(login, password)
    if not session:
        raise AppError(401, "The phone number, email or password is wrong.")
    return session


def forget_attempt(ctx: Context, login: str, address: str) -> None:
    """A right password does not count towards the limits."""
    ctx.run(
        "select app.rate_undo(:address), app.rate_undo(:login, true)",
        address=limits.bucket("login-address", address),
        login=limits.bucket("login-account", login),
    )


@router.post("/sign-in")
def sign_in(body: SignIn, request: Request) -> Session:
    login = body.login.lower() if "@" in body.login else normalise_phone(body.login)
    if not login:
        raise AppError(401, "The phone number, email or password is wrong.")
    session = checked_sign_in(login, body.password, request.client.host)
    token = {"sub": session["user"]["id"]}
    with open_context(token) as ctx:
        check_access(ctx.person)
        forget_attempt(ctx, login, request.client.host)
        ctx.run("update users set last_sign_in_at = now() where id = :id", id=ctx.user_id)
        me = describe(token, ctx.person)
    return Session(
        access_token=session["access_token"], refresh_token=session["refresh_token"], me=me
    )


@router.get("/me")
def read_me(token: Token) -> Me:
    with open_context(token) as ctx:
        check_access(ctx.person)
        return describe(token, ctx.person)


@router.post("/change-password", status_code=204)
def change_password(body: ChangePassword, token: Token, request: Request) -> None:
    if body.new_password == body.current_password:
        raise AppError(422, "Choose a password that is different from the current one.")
    with open_context(token) as ctx:
        check_access(ctx.person)
        if ctx.person["is_superadmin"] and token.get("aal") != "aal2":
            raise AppError(403, "Enter your authenticator code first.", code="needs_mfa")
        login = ctx.person["email"] or ctx.person["phone"]
    try:
        checked_sign_in(login, body.current_password, request.client.host)
    except AppError as error:
        if error.status == 401:
            raise AppError(422, "The current password is wrong.") from error
        raise
    with open_context(token) as ctx:
        forget_attempt(ctx, login, request.client.host)
        ctx.run(
            "update users set must_change_password = false, temp_password_expires_at = null"
            " where id = :id",
            id=ctx.user_id,
        )
        ctx.audit("password_changed", "user", ctx.user_id)
        auth.set_password(UUID(token["sub"]), body.new_password)
    auth.sign_out_others(token["raw"])
