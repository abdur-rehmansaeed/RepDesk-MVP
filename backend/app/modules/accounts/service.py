"""Creates logins and temporary passwords, the same way for every role."""

from collections.abc import Iterator
from contextlib import contextmanager
from uuid import UUID, uuid4

from app.core import auth
from app.core.errors import AppError
from app.core.tenancy import Context


@contextmanager
def new_login(login: str) -> Iterator[tuple[UUID, str]]:
    """Creates a login and removes it again if saving the account then fails."""
    password = auth.new_temp_password()
    auth_id = auth.create_login(login, password)
    try:
        yield auth_id, password
    except Exception:
        auth.delete_login(auth_id)
        raise


def create_account(
    ctx: Context, gym_id: UUID, role: str, full_name: str, login: str
) -> tuple[UUID, str]:
    """Adds a person to a gym. Returns their user id and the temporary password, shown once."""
    if ctx.value("select exists (select 1 from users where :login in (email, phone))", login=login):
        kind = "email" if "@" in login else "phone number"
        raise AppError(409, f"This {kind} already has a login.")
    user_id = uuid4()
    with new_login(login) as (auth_id, password):
        ctx.run(
            "insert into users (id, auth_user_id, full_name, email, phone, must_change_password,"
            " temp_password_expires_at)"
            " values (:id, :auth, :name, :email, :phone, true, now() + interval '72 hours')",
            id=user_id,
            auth=auth_id,
            name=full_name,
            email=login if "@" in login else None,
            phone=None if "@" in login else login,
        )
        ctx.run(
            "insert into gym_users (gym_id, user_id, role) values (:gym_id, :user, :role)",
            gym_id=gym_id,
            user=user_id,
            role=role,
        )
        ctx.audit("login_created", role, user_id)
    return user_id, password


def reset_password(ctx: Context, user_id: UUID) -> str:
    """Gives someone a new temporary password. The database checks who may reset whom."""
    login = ctx.one(
        "select u.email, u.phone, u.auth_user_id, gu.role from users u"
        " join gym_users gu on gu.user_id = u.id where u.id = :id",
        id=user_id,
    )
    if login["auth_user_id"]:
        password = auth.new_temp_password()
        auth_id = ctx.value("select app.issue_temp_password(:id)", id=user_id)
        ctx.audit("password_reset", login["role"], user_id)
        auth.set_password(auth_id, password)
        return password
    with new_login(login["email"] or login["phone"]) as (auth_id, password):
        ctx.run("select app.issue_temp_password(:id, :auth)", id=user_id, auth=auth_id)
        ctx.audit("password_reset", login["role"], user_id)
    return password
