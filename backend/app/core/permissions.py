"""Who may call an endpoint. Each endpoint names one of the types at the bottom."""

from collections.abc import Callable, Iterator
from contextlib import AbstractContextManager, contextmanager
from typing import Annotated
from uuid import UUID

from fastapi import Depends

from app.core.auth import Token
from app.core.config import settings
from app.core.errors import AppError
from app.core.tenancy import Context, open_context


def check_account(person: dict) -> None:
    """Everyone must pass this before doing anything except choosing their own password."""
    if person["must_change_password"]:
        raise AppError(403, "Set your own password first.", code="must_change_password")


def needs_mfa(token: dict, person: dict) -> bool:
    return settings.superadmin_mfa and person["is_superadmin"] and token.get("aal") != "aal2"


def check_access(person: dict) -> None:
    if person["temp_password_expired"]:
        raise AppError(
            403, "This temporary password has expired. Ask for a new one.", code="temp_expired"
        )
    if person["is_superadmin"]:
        return
    if not person["gym_id"] or not person["is_active"]:
        raise AppError(403, "Your access has been turned off. Contact your gym.", code="no_access")
    if person["gym_status"] != "active":
        raise AppError(403, "This gym's account is paused.", code="gym_paused")


@contextmanager
def gym_access(token: dict, slug: str, *roles: str) -> Iterator[Context]:
    with open_context(token, slug) as ctx:
        check_access(ctx.person)
        check_account(ctx.person)
        if not ctx.person["gym_matches"] or ctx.role not in roles:
            raise AppError(403, "You do not have access to this page.")
        yield ctx


def gym_user(*roles: str):
    def dependency(slug: str, token: Token) -> Iterator[Context]:
        with gym_access(token, slug, *roles) as ctx:
            yield ctx

    # "function" commits before the reply is sent, so a failed save is never shown as a success.
    return Depends(dependency, scope="function")


def gym_visits(*roles: str):
    """For slow work: checks access, lets go of the database, and gives a way to open it again."""

    def dependency(slug: str, token: Token) -> Callable[[], AbstractContextManager[Context]]:
        with gym_access(token, slug, *roles):
            pass
        return lambda: gym_access(token, slug, *roles)

    return Depends(dependency)


def superadmin_context(token: Token, gym_id: UUID | None = None) -> Iterator[Context]:
    with open_context(token, gym_id=gym_id) as ctx:
        if not ctx.person["is_superadmin"]:
            raise AppError(403, "You do not have access to this page.")
        if needs_mfa(token, ctx.person):
            raise AppError(403, "Enter your authenticator code first.", code="needs_mfa")
        check_account(ctx.person)
        if gym_id and not ctx.person["gym_id"]:
            raise AppError(404, "This gym was not found.")
        yield ctx


def support_context(
    ctx: Annotated[Context, Depends(superadmin_context, scope="function")],
) -> Context:
    if not ctx.person["support_open"]:
        raise AppError(403, "Open support access for this gym first.", code="needs_support")
    return ctx


Owner = Annotated[Context, gym_user("owner")]
Desk = Annotated[Context, gym_user("owner", "staff")]
Coach = Annotated[Context, gym_user("coach")]
Trainers = Annotated[Context, gym_user("owner", "staff", "coach")]
Member = Annotated[Context, gym_user("member")]
Requester = Annotated[Context, gym_user("owner", "staff", "member")]
Chatter = Annotated[Context, gym_user("owner", "member")]
ChatVisits = Annotated[Callable[[], AbstractContextManager[Context]], gym_visits("owner", "member")]
OwnerVisits = Annotated[Callable[[], AbstractContextManager[Context]], gym_visits("owner")]
Anyone = Annotated[Context, gym_user("owner", "staff", "coach", "member")]
Superadmin = Annotated[Context, Depends(superadmin_context, scope="function")]
Support = Annotated[Context, Depends(support_context, scope="function")]
