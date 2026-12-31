"""Supabase Auth: checks sign-in tokens and manages logins. Nothing else talks to it."""

import secrets
from contextlib import suppress
from functools import lru_cache
from typing import Annotated
from uuid import UUID

import httpx2
import jwt
from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.core.config import settings
from app.core.errors import AppError

bearer = HTTPBearer(auto_error=False)


@lru_cache
def jwks() -> jwt.PyJWKClient:
    return jwt.PyJWKClient(f"{settings.supabase_url.rstrip('/')}/auth/v1/.well-known/jwks.json")


def read_token(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
) -> dict:
    """The verified contents of the caller's sign-in token."""
    if not credentials:
        raise AppError(401, "Please sign in.")
    token = credentials.credentials
    try:
        claims = jwt.decode(
            token,
            jwks().get_signing_key_from_jwt(token).key,
            algorithms=["ES256"],
            audience="authenticated",
            issuer=f"{settings.supabase_url.rstrip('/')}/auth/v1",
            options={"require": ["exp", "sub"]},
            leeway=10,
        )
    except jwt.PyJWKClientConnectionError as error:
        raise AppError(503, "Sign-in is not available right now. Try again.") from error
    except jwt.PyJWTError as error:
        raise AppError(401, "Your session has ended. Please sign in again.") from error
    return {**claims, "raw": token}


Token = Annotated[dict, Depends(read_token)]


@lru_cache
def client() -> httpx2.Client:
    return httpx2.Client(base_url=f"{settings.supabase_url.rstrip('/')}/auth/v1", timeout=15)


def call(method: str, path: str, key: str, token: str | None = None, **kwargs) -> httpx2.Response:
    headers = {"apikey": key} | ({"Authorization": f"Bearer {token}"} if token else {})
    try:
        return client().request(method, path, headers=headers, **kwargs)
    except httpx2.HTTPError as error:
        raise AppError(503, "Sign-in is not available right now. Try again.") from error


def login_field(login: str) -> dict:
    return {"email": login} if "@" in login else {"phone": login}


def sign_in(login: str, password: str) -> dict | None:
    """The session, or None if the login or password is wrong."""
    response = call(
        "POST",
        "/token?grant_type=password",
        settings.supabase_publishable_key,
        json=login_field(login) | {"password": password},
    )
    if response.status_code == 200:
        return response.json()
    if response.status_code == 429:
        raise AppError(429, "Too many sign-ins right now. Try again in a few minutes.")
    if response.status_code >= 500:
        raise AppError(503, "Sign-in is not available right now. Try again.")
    return None


def sign_out_others(token: str) -> None:
    """Ends the person's other sessions. A failure is not shown: the password did change."""
    with suppress(AppError):
        call("POST", "/logout?scope=others", settings.supabase_publishable_key, token)


def admin(method: str, path: str, **kwargs) -> dict:
    response = call(
        method, f"/admin{path}", settings.supabase_secret_key.get_secret_value(), **kwargs
    )
    if response.status_code < 300:
        return response.json() if response.content else {}
    code = response.json().get("error_code", "") if response.content else ""
    if code in ("phone_exists", "email_exists"):
        raise AppError(409, f"This {code.split('_')[0]} already has a login.")
    raise AppError(502, "The login could not be saved. Try again.")


def create_login(login: str, password: str) -> UUID:
    """Creates a confirmed login. No email or SMS is sent."""
    body = login_field(login) | {"password": password}
    body |= {"email_confirm": True} if "@" in login else {"phone_confirm": True}
    return UUID(admin("POST", "/users", json=body)["id"])


def set_password(auth_id: UUID, password: str) -> None:
    admin("PUT", f"/users/{auth_id}", json={"password": password})


def set_phone(auth_id: UUID, phone: str) -> None:
    admin("PUT", f"/users/{auth_id}", json={"phone": phone, "phone_confirm": True})


def set_email(auth_id: UUID, email: str) -> None:
    admin("PUT", f"/users/{auth_id}", json={"email": email, "email_confirm": True})


def delete_login(auth_id: UUID) -> None:
    admin("DELETE", f"/users/{auth_id}")


def new_temp_password() -> str:
    """Easy to read aloud: no letters or digits that look alike."""
    letters, digits = "abcdefghjkmnpqrstuvwxyz", "23456789"
    word = lambda pool, n: "".join(secrets.choice(pool) for _ in range(n))  # noqa: E731
    return f"{word(letters, 4)}-{word(digits, 4)}-{word(letters, 4)}"
