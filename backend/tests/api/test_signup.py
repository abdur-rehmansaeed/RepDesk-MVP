from datetime import timedelta
from uuid import uuid4

import pytest
from sqlalchemy import text

from app.core.config import settings
from app.core.values import today
from app.worker import scheduler
from tests.seed import GYM_A, SLUG_A, SLUG_B, seed_id

G = f"/gyms/{SLUG_A}"


@pytest.fixture
def signup(api):
    """Sends the public form of the first gym and returns the waiting request."""
    link = api.get("owner", f"{G}/poster")["link"]
    assert link.startswith(f"{settings.web_url}/join/")
    code = link.rsplit("/", 1)[1]
    page = api.get(None, f"/public/signup/{code}")

    def send(expect=204, **changes):
        phone = f"0315{uuid4().int % 10**7:07}"
        body = {"full_name": f"Visitor {phone}", "phone": phone, "consent": True}
        body |= {"plan_id": page["plans"][0]["id"], "starts_on": str(today())} | changes
        answer = api.post(None, f"/public/signup/{code}", body, expect)
        if expect != 204:
            return answer
        found = [r for r in requests(api) if r["full_name"] == body["full_name"]]
        return found[-1]

    send.code, send.page = code, page
    return send


def requests(api) -> list[dict]:
    return api.get("staff", f"{G}/signups")


def approve(api, request, expect=200, person="staff", **body):
    seen = {"created_at": request["created_at"]}
    body = {"kind": "new", "amount_received": 100} | seen | body
    return api.post(person, f"{G}/signups/{request['id']}/approve", body, expect)


def test_page_shows_only_the_gym_and_its_plans(api, signup):
    assert signup.page["gym"] == GYM_A and signup.page["plans"]
    assert set(signup.page) == {
        "gym", "slug", "has_logo", "address", "phone", "whatsapp", "plans"
    }  # fmt: skip
    api.get(None, "/public/signup/doesnotexist", 404)
    api.as_user("superadmin")
    api.sql("update gyms set status = 'suspended' where id = :id", id=seed_id(f"{GYM_A}:gym"))
    api.get(None, f"/public/signup/{signup.code}", 404)


def test_wrong_forms_are_refused(api, signup):
    signup(422, consent=False)
    signup(422, phone="12345")
    signup(422, starts_on=str(today() - timedelta(days=1)))
    other = api.get("owner_b", f"/gyms/{SLUG_B}/plans")[0]["id"]
    signup(404, plan_id=other)


def test_same_form_twice_is_one_request_and_a_number_is_limited(api, signup):
    first = signup()
    form = {"full_name": first["full_name"], "phone": first["phone"]}
    signup(**form)
    assert [r["full_name"] for r in requests(api)].count(first["full_name"]) == 1
    signup(**form)
    signup(429, **form)


def test_nothing_exists_before_approval_then_everything_does(api, signup):
    request = signup(plan_id=signup.page["plans"][-1]["id"])
    total = request["fee"] + request["admission_fee"]
    assert request["quoted_fee"] == total
    assert api.value("select 1 from members where phone = :p", p=request["phone"]) is None
    assert request["phone"] not in api.auth.logins

    assert "at least part" in approve(api, request, 422, amount_received=0)["message"]
    approve(api, request, 403, discount=100, discount_reason="friend")
    saved = approve(api, request, amount_received=500)
    assert saved["login"]["temp_password"] and saved["payment_id"]
    member = api.get("staff", f"{G}/members/{saved['member_id']}")
    assert (member["full_name"], member["balance"]) == (request["full_name"], total - 500)
    assert member["has_login"] and member["can_message"] and member["status"] != "none"
    approve(api, request, 409)
    assert request["id"] not in {r["id"] for r in requests(api)}


def test_owner_can_discount_while_approving(api, signup):
    request = signup()
    body = {"discount": request["fee"], "discount_reason": "Staff family"}
    paid = request["admission_fee"]
    saved = approve(api, request, person="owner", amount_received=paid, **body)
    assert api.get("staff", f"{G}/members/{saved['member_id']}")["balance"] == 0


def test_known_number_is_flagged_and_staff_choose(api, signup):
    member = api.member(phone="0316 7654321")
    request = signup(phone="0316 7654321")
    assert [m["id"] for m in request["same_phone"]] == [member]
    approve(api, request, 409)
    approve(api, request, 404, kind="renew", member_id=api.member())
    saved = approve(api, request, kind="renew", member_id=member)
    assert saved["member_id"] == member and saved["login"] is None

    family = signup(phone="0316 7654321")
    saved = approve(api, family, kind="family")
    assert saved["member_id"] != member and saved["login"] is None


def test_reject_and_other_gym(api, signup):
    request = signup()
    path = f"/gyms/{SLUG_B}/signups/{request['id']}"
    body = {"kind": "new", "amount_received": 100, "created_at": request["created_at"]}
    api.post("staff_b", f"{path}/approve", body, 404)
    api.post("staff_b", f"{path}/reject", {}, 404)
    assert request["id"] not in {r["id"] for r in api.get("staff_b", f"/gyms/{SLUG_B}/signups")}
    api.post("staff", f"{G}/signups/{request['id']}/reject", {"reason": "Not serious"}, 204)
    approve(api, request, 409)


def test_old_requests_expire(worker):
    pending = "select count(*) from signup_requests where status = 'pending' and expires_at < now()"
    scheduler.expire_signups()
    assert worker.execute(text(pending)).scalar() == 0


def two_plans(api, signup) -> list[dict]:
    """The gym's own plan and a longer one."""
    longer = {"name": "Test Three", "duration_value": 3, "duration_unit": "month"}
    longer |= {"fee": 11000, "admission_fee": 500, "includes_pt": False}
    made = api.post("owner", f"{G}/plans", longer, 201)
    return [signup.page["plans"][0], longer | made]


def test_a_newer_request_replaces_the_one_that_waits(api, signup):
    plans = two_plans(api, signup)
    old = signup(plan_id=plans[0]["id"])
    form = {"full_name": old["full_name"].upper(), "phone": old["phone"]}
    later = str(today() + timedelta(days=3))
    new = signup(plan_id=plans[1]["id"], starts_on=later, **form)
    assert new["id"] == old["id"] and new["plan_name"] == plans[1]["name"]
    assert new["starts_on"] == later
    assert new["quoted_fee"] == plans[1]["fee"] + plans[1]["admission_fee"]
    assert new["created_at"] > old["created_at"] and new["expires_at"] > old["expires_at"]
    assert [r["phone"] for r in requests(api)].count(old["phone"]) == 1
    # The desk still had the first choice on its screen.
    assert "just changed" in approve(api, old, 409)["message"]
    saved = approve(api, new)
    member = api.get("staff", f"{G}/members/{saved['member_id']}")
    assert member["plan_name"] == plans[1]["name"]
    # A retry after the answer was lost says where to find the password.
    assert "Reset password" in approve(api, new, 409)["message"]
    # After the approval, the same form is a new request.
    api.auth.member_ready = True
    signup(**form | {"full_name": old["full_name"]})
    assert [r["phone"] for r in requests(api)].count(old["phone"]) == 1


def test_an_archived_plan_can_be_replaced_while_approving(api, signup):
    first, second = two_plans(api, signup)
    request = signup(plan_id=first["id"])
    assert request["plan_archived"] is False
    api.as_user("owner")
    api.sql("update plans set archived_at = now() where id = :id", id=first["id"])
    [request] = [r for r in requests(api) if r["id"] == request["id"]]
    assert request["plan_archived"] is True
    approve(api, request, 404)
    saved = approve(api, request, plan_id=second["id"])
    assert api.get("staff", f"{G}/members/{saved['member_id']}")["plan_name"] == second["name"]


def test_a_broken_link_gets_a_plain_answer(api):
    for code in ("ABC", "wrong_code!", "x" * 60, "doesnotexist"):
        message = api.get(None, f"/public/signup/{code}", 404)["message"]
        assert message == "This link does not work. Please ask at the desk."
