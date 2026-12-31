import io
from datetime import date, timedelta

import pytest
from openpyxl import Workbook

from app.core.values import last_day, today
from app.modules.members.imports import first_day, guess_columns, read_amount, read_date
from tests.seed import GYM_A, GYM_B, seed_id

GYM = seed_id(f"{GYM_A}:gym")
PATH = f"/admin/gyms/{GYM}/imports"
HEADERS = ["Name", "Mobile", "Package", "Valid till", "Balance", "Last payment (Rs)"]
HEADERS += ["Last payment date"]


@pytest.mark.parametrize(
    ("text", "order", "result"),
    [
        ("2026-03-04", None, date(2026, 3, 4)),
        ("2026-03-04 00:00:00", None, date(2026, 3, 4)),
        ("25/12/2026", None, date(2026, 12, 25)),
        ("12/25/2026", None, date(2026, 12, 25)),
        ("4 Mar 2026", None, date(2026, 3, 4)),
        ("04-March-2026", None, date(2026, 3, 4)),
        ("3/4/2026", "dmy", date(2026, 4, 3)),
        ("3/4/2026", "mdy", date(2026, 3, 4)),
        ("3.4.26", "dmy", date(2026, 4, 3)),
        ("3/4/2026", None, "unclear"),
        ("3/4/26", None, "unclear"),
        ("31/02/2026", "dmy", "not a real date"),
        ("04/03/0026", "dmy", "check the year"),
        ("next week", None, "not a date"),
    ],
)
def test_dates_are_read_or_flagged_but_never_guessed(text, order, result):
    if isinstance(result, date):
        assert read_date(text, order) == result
    else:
        with pytest.raises(ValueError, match=result):
            read_date(text, order)


def test_amounts_columns_and_start_dates():
    texts = ["1500", "Rs 1,500", "1,500/-", "1500.00", "-", ""]
    assert [read_amount(t) for t in texts] == [1500] * 4 + [0, 0]
    for bad in ("12.50", "abc", "-500"):
        with pytest.raises(ValueError, match="whole rupees"):
            read_amount(bad)
    found = guess_columns(["Sr", "Member Name", "Cell No", "Expiry Date", "Remaining"])
    assert found == {
        "full_name": "Member Name",
        "phone": "Cell No",
        "expires_on": "Expiry Date",
        "dues": "Remaining",
    }
    for start in (date(2026, 1, 1), date(2026, 1, 15), date(2028, 2, 29)):
        assert first_day(last_day(start, 1, "month"), 1, "month") == start


def excel(rows: list[list], headers=HEADERS) -> bytes:
    book = Workbook()
    for row in [headers, *rows]:
        book.active.append(row)
    out = io.BytesIO()
    book.save(out)
    return out.getvalue()


def upload(api, data: bytes, name: str = "old.xlsx", expect: int = 201):
    path = f"/admin/gyms/{GYM}/support"
    api.post("superadmin", path, {"open": True}, 204)
    return api.call("POST", "superadmin", PATH, expect, files={"file": (name, data)})


def preview(api, batch: str, **changes) -> dict:
    detail = api.get("superadmin", f"{PATH}/{batch}")
    body = {"columns": detail["mapping"]["columns"]} | changes
    return api.put("superadmin", f"{PATH}/{batch}/mapping", body)


def rows() -> list[list]:
    end = today() + timedelta(days=12)
    ago = today() - timedelta(days=18)
    return [
        ["Ali", 3115550001, "Monthly", end, 1500, 2500, ago],
        ["Bilal", "0311-5550002", "Monthly", end, None, None, None],
        ["Brother of Bilal", "0311 5550002", "Monthly", end, None, None, None],
        ["Demo again", "0300 0000001", None, None, None, None, None],
        ["", "123", "Gold", "3/4/2026", "12.5", None, None],
        ["Dues only", "+92 311 5550003", None, None, "Rs 700", None, None],
    ]


def test_preview_explains_every_problem_and_saves_nothing(api):
    before = api.get("staff", "/gyms/iron-house/members")["total"]
    detail = preview(api, upload(api, excel(rows()))["id"])
    assert detail["counts"] == {"valid": 3, "duplicate": 2, "error": 1}
    assert detail["unmatched_plans"] == ["Gold"]
    # What the gym can compare with its own figures.
    assert (detail["members"], detail["total_dues"]) == (3, 2200)
    problems = {row["row_number"]: row["errors"] for row in detail["problems"]}
    assert problems[4] == ["Same number as row 3"]
    assert problems[5] == ["This number already belongs to a member"]
    assert len(problems[6]) == 5
    assert api.get("staff", "/gyms/iron-house/members")["total"] == before


def test_import_totals_match_then_owner_confirms(api):
    batch = upload(api, excel(rows()))["id"]
    detail = preview(api, batch)
    by_row = {row["row_number"]: row for row in detail["problems"]}
    api.put("superadmin", f"{PATH}/{batch}/rows/{by_row[4]['id']}", {"action": "keep"})
    api.put("superadmin", f"{PATH}/{batch}/rows/{by_row[5]['id']}", {"action": "skip"})
    gold = {"name": "Gold", "duration_value": 1, "duration_unit": "month", "fee": 5000}
    api.post("superadmin", f"{PATH}/{batch}/plans", gold, 201)
    values = {"Name": "Fixed", "Mobile": "03115550009", "Valid till": "2027-01-01", "Balance": "5"}
    fix = {"action": "fix", "values": values}
    detail = api.put("superadmin", f"{PATH}/{batch}/rows/{by_row[6]['id']}", fix)
    assert detail["counts"] == {"valid": 5, "skipped": 1}

    cash = api.get("owner", "/gyms/iron-house/cash")["total"]
    done = api.post("superadmin", f"{PATH}/{batch}/run")
    assert (done["status"], done["members"], done["total_dues"]) == ("imported", 5, 2205)
    api.post("superadmin", f"{PATH}/{batch}/run", expect=409)
    assert api.get("owner", "/gyms/iron-house/cash")["total"] == cash

    found = api.get("staff", "/gyms/iron-house/members", params={"q": "03115550001"})["items"][0]
    assert (found["full_name"], found["balance"], found["plan_name"]) == ("Ali", 1500, "Monthly")
    profile = api.get("staff", f"/gyms/iron-house/members/{found['id']}")
    assert profile["payments"][0]["imported"] and not profile["has_login"]
    receipt = f"/gyms/iron-house/receipts/{profile['payments'][0]['id']}"
    assert api.get("staff", receipt)["imported"]
    # No message was written, and past payments took receipt numbers.
    api.as_user("owner")
    assert api.value("select count(*) from outbox where member_id = :id", id=found["id"]) == 0

    api.get("owner_b", f"/gyms/lahore-fitness/imports/{batch}", 404)
    review = api.get("owner", f"/gyms/iron-house/imports/{batch}")
    assert sum(row["dues"] for row in review["rows"]) == 2205
    api.post("owner", f"/gyms/iron-house/imports/{batch}/confirm", {"members_agreed": True}, 204)
    api.post("owner", f"/gyms/iron-house/imports/{batch}/confirm", {"members_agreed": True}, 404)


def test_undo_until_a_record_is_used(api):
    batch = upload(api, excel(rows()))["id"]
    preview(api, batch)
    api.post("superadmin", f"{PATH}/{batch}/run")
    before = api.get("staff", "/gyms/iron-house/members")["total"]
    api.post("superadmin", f"{PATH}/{batch}/undo", expect=204)
    assert api.get("staff", "/gyms/iron-house/members")["total"] == before - 3

    # The same file can be uploaded again, and its mapping is remembered.
    again = upload(api, excel(rows()))["id"]
    assert preview(api, again)["counts"]["valid"] == 3
    api.post("superadmin", f"{PATH}/{again}/run")
    found = api.get("staff", "/gyms/iron-house/members", params={"q": "03115550001"})["items"][0]
    body = {"key": "11111111-1111-4111-8111-111111111113", "amount": 100}
    api.post("staff", f"/gyms/iron-house/members/{found['id']}/payments", body, 201)
    refused = api.post("superadmin", f"{PATH}/{again}/undo", expect=409)
    assert "nothing was undone" in refused["message"].lower()
    assert refused["message"].endswith(f": {found['full_name']}.")  # only the one in the way


def test_csv_wrong_files_and_support_access(api):
    text = "Name;Phone\nÉmile;0311 5550011\n".encode("cp1252")
    assert preview(api, upload(api, text, "a.csv")["id"])["counts"] == {"valid": 1}
    upload(api, b"not a zip", "a.xlsx", 422)
    upload(api, b"Name,Phone\n", "a.csv", 422)
    upload(api, b"x", "a.exe", 422)
    upload(api, b"Name,Phone\n" + b"A,0311\n" * 5001, "a.csv", 422)
    api.post("superadmin", f"/admin/gyms/{GYM}/support", {"open": False}, 204)
    api.get("superadmin", PATH, 403)
    other = f"/admin/gyms/{seed_id(f'{GYM_B}:gym')}/imports"
    api.get("superadmin", other, 403)


def test_a_thousand_rows_import_quickly(api):
    import time

    end = str(today() + timedelta(days=9))
    lines = [f"P{n},0312{n:07},Monthly,{end},{n}" for n in range(1000)]
    data = ("Name,Phone,Plan,Expiry,Dues\n" + "\n".join(lines)).encode()
    start = time.monotonic()
    batch = upload(api, data, "big.csv")["id"]
    assert preview(api, batch)["counts"] == {"valid": 1000}
    done = api.post("superadmin", f"{PATH}/{batch}/run")
    assert (done["members"], done["total_dues"]) == (1000, sum(range(1000)))
    assert time.monotonic() - start < 60
