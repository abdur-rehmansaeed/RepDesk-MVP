"""Every endpoint, checked automatically: who it is for, and that other gyms are refused.

A new endpoint fails these tests until it is added to ACCESS.
"""

from uuid import uuid4

import pytest
from fastapi.routing import APIRoute

from app.core import permissions
from app.core.config import settings
from app.main import app

PUBLIC = {
    ("GET", "/health"),
    ("POST", "/auth/sign-in"),
    ("GET", "/public/logos/{slug}"),
    ("GET", "/public/signup/{code}"),
    ("POST", "/public/signup/{code}"),
    ("GET", "/webhooks/whatsapp/{connection_id}"),
    ("POST", "/webhooks/whatsapp/{connection_id}"),
}
ANY_LOGIN = {("GET", "/auth/me"), ("PUT", "/auth/me"), ("POST", "/auth/change-password")}

ALL = {"owner", "staff", "coach", "member"}
DESK = {"owner", "staff"}
TRAINERS = {"owner", "staff", "coach"}
COACH = {"coach"}
REQUESTER = {"owner", "staff", "member"}
CHAT = {"owner", "member"}
OWNER = {"owner"}
MEMBER = {"member"}
G = "/gyms/{slug}"

# (method, path): the gym roles that may use it.
ACCESS: dict[tuple[str, str], set[str]] = {
    ("GET", f"{G}/profile"): ALL,
    ("PUT", f"{G}/profile"): OWNER,
    ("PUT", f"{G}/logo"): OWNER,
    ("GET", f"{G}/settings"): DESK,
    ("PUT", f"{G}/settings"): OWNER,
    ("GET", f"{G}/activity"): OWNER,
    ("GET", f"{G}/plans"): DESK,
    ("POST", f"{G}/plans"): OWNER,
    ("PUT", f"{G}/plans/{{plan_id}}"): OWNER,
    ("POST", f"{G}/plans/{{plan_id}}/archive"): OWNER,
    ("GET", f"{G}/staff"): OWNER,
    ("POST", f"{G}/staff"): OWNER,
    ("PUT", f"{G}/staff/{{user_id}}"): OWNER,
    ("POST", f"{G}/staff/{{user_id}}/reset-password"): OWNER,
    ("GET", f"{G}/coaches"): ALL,
    ("POST", f"{G}/coaches"): OWNER,
    ("PUT", f"{G}/coaches/{{coach_id}}"): OWNER,
    ("GET", f"{G}/members"): DESK,
    ("POST", f"{G}/members"): DESK,
    ("GET", f"{G}/members/export"): OWNER,
    ("GET", f"{G}/members/{{member_id}}"): DESK,
    ("PUT", f"{G}/members/{{member_id}}"): DESK,
    ("POST", f"{G}/members/{{member_id}}/login"): DESK,
    ("POST", f"{G}/members/{{member_id}}/archive"): DESK,
    ("POST", f"{G}/members/{{member_id}}/erase"): OWNER,
    ("GET", f"{G}/check-ins"): DESK,
    ("POST", f"{G}/members/{{member_id}}/check-ins"): DESK,
    ("PUT", f"{G}/check-ins/{{check_in_id}}/exercise"): DESK,
    ("POST", f"{G}/check-ins/{{check_in_id}}/undo"): DESK,
    ("GET", f"{G}/me"): MEMBER,
    ("GET", f"{G}/members/{{member_id}}/renewal"): DESK,
    ("POST", f"{G}/members/{{member_id}}/memberships"): DESK,
    ("POST", f"{G}/members/{{member_id}}/payments"): DESK,
    ("POST", f"{G}/members/{{member_id}}/charges"): DESK,
    ("POST", f"{G}/payments/{{payment_id}}/void"): OWNER,
    ("POST", f"{G}/charges/{{charge_id}}/discount"): OWNER,
    ("POST", f"{G}/charges/{{charge_id}}/void"): OWNER,
    ("POST", f"{G}/memberships/{{membership_id}}/cancel"): OWNER,
    ("GET", f"{G}/memberships/{{membership_id}}/freeze"): DESK,
    ("POST", f"{G}/memberships/{{membership_id}}/freeze"): DESK,
    ("POST", f"{G}/freezes/{{freeze_id}}/end"): DESK,
    ("GET", f"{G}/receipts/{{payment_id}}"): DESK,
    ("GET", f"{G}/me/receipts/{{payment_id}}"): MEMBER,
    ("GET", f"{G}/cash"): DESK,
    ("GET", f"{G}/dashboard"): DESK,
    ("GET", f"{G}/analytics"): OWNER,
    ("GET", f"{G}/chat"): CHAT,
    ("POST", f"{G}/chat"): CHAT,
    ("POST", f"{G}/chat/new"): CHAT,
    ("GET", f"{G}/documents"): OWNER,
    ("POST", f"{G}/documents"): OWNER,
    ("POST", f"{G}/documents/upload"): OWNER,
    ("GET", f"{G}/documents/{{document_id}}"): OWNER,
    ("PUT", f"{G}/documents/{{document_id}}"): OWNER,
    ("DELETE", f"{G}/documents/{{document_id}}"): OWNER,
    ("POST", f"{G}/documents/{{document_id}}/retry"): OWNER,
    ("GET", f"{G}/coaches/{{coach_id}}/week"): TRAINERS,
    ("PUT", f"{G}/coaches/{{coach_id}}/week"): TRAINERS,
    ("POST", f"{G}/coaches/{{coach_id}}/time-off"): TRAINERS,
    ("DELETE", f"{G}/coaches/{{coach_id}}/time-off/{{time_off_id}}"): TRAINERS,
    ("GET", f"{G}/assignments"): TRAINERS,
    ("POST", f"{G}/assignments"): DESK,
    ("POST", f"{G}/assignments/{{assignment_id}}/end"): DESK,
    ("GET", f"{G}/booking/options"): ALL,
    ("POST", f"{G}/booking/check"): ALL,
    ("POST", f"{G}/booking"): ALL,
    ("GET", f"{G}/bookings"): ALL,
    ("GET", f"{G}/sessions"): ALL,
    ("GET", f"{G}/clients"): COACH,
    ("POST", f"{G}/sessions/{{session_id}}/cancel"): ALL,
    ("POST", f"{G}/sessions/{{session_id}}/conducted"): TRAINERS,
    ("POST", f"{G}/sessions/{{session_id}}/missed"): TRAINERS,
    ("POST", f"{G}/sessions/{{session_id}}/reschedule"): ALL,
    ("GET", f"{G}/sessions/open"): ALL,
    ("GET", f"{G}/sessions/{{session_id}}/cancel"): ALL,
    ("GET", f"{G}/bookings/{{series_id}}/cancel"): ALL,
    ("POST", f"{G}/session-requests/{{request_id}}"): ALL,
    ("GET", f"{G}/coaches/left"): DESK,
    ("GET", f"{G}/members/{{member_id}}/coach"): DESK,
    ("POST", f"{G}/members/{{member_id}}/coach"): DESK,
    ("POST", f"{G}/bookings/{{series_id}}/cancel"): ALL,
    ("GET", f"{G}/training-requests"): ALL,
    ("POST", f"{G}/training-requests"): REQUESTER,
    ("POST", f"{G}/training-requests/{{request_id}}/approve"): OWNER,
    ("POST", f"{G}/training-requests/{{request_id}}/reject"): OWNER,
    ("POST", f"{G}/training-requests/{{request_id}}/withdraw"): MEMBER,
    ("GET", f"{G}/poster"): DESK,
    ("GET", f"{G}/signups"): DESK,
    ("POST", f"{G}/signups/{{request_id}}/approve"): DESK,
    ("POST", f"{G}/signups/{{request_id}}/reject"): DESK,
    ("GET", f"{G}/messages"): DESK,
    ("POST", f"{G}/messages/{{message_id}}/retry"): DESK,
    ("POST", f"{G}/members/{{member_id}}/remind"): DESK,
    ("GET", f"{G}/reminders"): DESK,
    ("POST", f"{G}/reminders"): OWNER,
    ("PUT", f"{G}/reminders/{{rule_id}}"): OWNER,
    ("DELETE", f"{G}/reminders/{{rule_id}}"): OWNER,
    ("GET", f"{G}/imports"): OWNER,
    ("GET", f"{G}/imports/{{batch_id}}"): OWNER,
    ("POST", f"{G}/imports/{{batch_id}}/confirm"): OWNER,
}


def routes() -> dict[tuple[str, str], APIRoute]:
    found = {}
    for item in app.routes:
        # Included routers are kept as one entry that holds the original router.
        inside = item.original_router.routes if hasattr(item, "original_router") else [item]
        for route in inside:
            if isinstance(route, APIRoute):
                found |= {(method, route.path): route for method in route.methods}
    return found


def test_this_file_sees_every_endpoint():
    """Compares with the API's own list, so the tests below can never quietly check nothing."""
    listed = {
        (method.upper(), path)
        for path, methods in app.openapi()["paths"].items()
        for method in methods
    }
    assert routes().keys() == listed


def dependencies(route: APIRoute) -> list:
    found, waiting = [], list(route.dependant.dependencies)
    while waiting:
        item = waiting.pop()
        found.append(item.call)
        waiting += item.dependencies
    return found


def allowed_roles(route: APIRoute) -> set[str] | None:
    for call in dependencies(route):
        if getattr(call, "__qualname__", "").startswith(("gym_user.", "gym_visits.")):
            cells = dict(zip(call.__code__.co_freevars, call.__closure__, strict=True))
            return set(cells["roles"].cell_contents)
    return None


def test_every_endpoint_has_the_intended_access():
    for key, route in routes().items():
        if key in PUBLIC | ANY_LOGIN:
            continue
        if key[1].startswith("/admin"):
            assert permissions.superadmin_context in dependencies(route), key
        else:
            assert allowed_roles(route) == ACCESS.get(key), key
    assert ACCESS.keys() <= routes().keys()


def fill(path: str, slug: str) -> str:
    path = path.replace("{slug}", slug)
    while "{" in path:
        path = path[: path.index("{")] + str(uuid4()) + path[path.index("}") + 1 :]
    return path


@pytest.mark.parametrize("part", range(10))
def test_other_gyms_and_wrong_roles_are_refused(api, part):
    gym_routes = sorted(k for k in routes() if k[1].startswith(G))[part::10]
    for method, path in gym_routes:
        allowed = ACCESS[(method, path)]
        for role in sorted(ALL):
            if role in allowed:
                api.call(method, role + "_b", fill(path, "iron-house"), 403)
            else:
                api.call(method, role, fill(path, "iron-house"), 403)
        api.call(method, "superadmin", fill(path, "iron-house"), 403)
        api.call(method, None, fill(path, "iron-house"), 401)


def test_superadmin_endpoints_need_the_superadmin_and_a_code(api):
    for method, path in sorted(k for k in routes() if k[1].startswith("/admin")):
        api.call(method, "owner", fill(path, ""), 403)
        response = api.call(method, "superadmin!", fill(path, ""), 403)
        assert response["code"] == "needs_mfa"


def test_superadmin_needs_no_code_when_the_step_is_off(api, monkeypatch):
    monkeypatch.setattr(settings, "superadmin_mfa", False)
    assert not api.get("superadmin!", "/auth/me")["needs_mfa"]
    assert api.get("superadmin!", "/admin/gyms")
    for method, path in sorted(k for k in routes() if k[1].startswith("/admin")):
        api.call(method, None, fill(path, ""), 401)
        for role in sorted(ALL):
            api.call(method, role, fill(path, ""), 403)
        # Made-up ids and empty forms are refused, but never for a missing code.
        headers = {"Authorization": "Bearer superadmin!"}
        response = api.client.request(method, fill(path, ""), headers=headers)
        assert response.status_code in (200, 404, 422), (method, path, response.text)
