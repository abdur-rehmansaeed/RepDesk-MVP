import io
from contextlib import contextmanager
from uuid import uuid4

import docx
import pytest
from sqlalchemy import text

from app.core import limits
from app.core.errors import AppError
from app.modules.assistant import ai, knowledge, tools
from app.modules.assistant import router as assistant
from app.worker import documents
from tests.seed import GYM_A, GYM_B, SLUG_A, SLUG_B, seed_id

A, B = f"/gyms/{SLUG_A}", f"/gyms/{SLUG_B}"


class FakeModel(ai.Gemini):
    """Asks for the given tools once, then repeats what they answered."""

    def __init__(self):
        self.name, self.calls, self.seen, self.offered = "fake", [], [], []

    def reply(self, rules, turns, tools, until):
        self.rules, self.offered = rules, [tool.name for tool in tools]
        self.seen.append(turns)
        calls, self.calls = self.calls, []
        return ai.Reply("The answer", 100, 20, calls, {"role": "model", "parts": []})

    def embed(self, texts, until=None):
        return [[float("towel" in t.lower()), 0.1] + [0.0] * 766 for t in texts]


@pytest.fixture
def model(monkeypatch):
    fake = FakeModel()
    monkeypatch.setattr(ai, "provider", lambda: fake)
    monkeypatch.setattr(limits, "hit", lambda *all: True)
    return fake


def ask(api, model, person, *calls, slug=A, expect=200, **body):
    model.calls = [ai.Call("1", name, args) for name, args in calls]
    model.seen = []
    answer = api.post(person, f"{slug}/chat", {"text": "A question"} | body, expect)
    if calls and expect == 200:
        parts = model.seen[-1][-1]["parts"]
        return [part["functionResponse"]["response"] for part in parts]
    return answer


def test_chat_is_kept_private_and_continues(api, model):
    first = ask(api, model, "member")
    assert first["text"] == "The answer"
    ask(api, model, "member", thread_id=first["thread_id"])
    assert len(model.seen[0]) == 3  # the earlier question and answer, and the new question
    mine = api.get("member", f"{A}/chat")
    assert mine["thread_id"] == first["thread_id"] and len(mine["messages"]) == 4
    assert [m["role"] for m in mine["messages"][:2]] == ["user", "assistant"]
    assert api.get("owner", f"{A}/chat")["thread_id"] != first["thread_id"]
    ask(api, model, "owner", thread_id=first["thread_id"], expect=404)
    ask(api, model, "member_b", slug=B, thread_id=first["thread_id"], expect=404)


def test_member_tools_answer_only_about_that_member(api, model):
    [account, refused, cash] = ask(
        api,
        model,
        "member",
        ("my_account", {"member_id": str(seed_id(f"{GYM_B}:member"))}),
        ("list_members", {}),
        ("cash", {"first_day": "2026-12-01", "last_day": "2026-12-23"}),
    )
    me = api.get("member", f"{A}/me")
    assert account["result"]["full_name"] == me["full_name"]
    assert refused == cash == {"error": "There is no such tool."}
    assert not {"list_members", "member_details", "cash", "gym_numbers"} & set(model.offered)


def test_owner_tools_stay_in_the_gym(api, model):
    other = str(seed_id(f"{GYM_B}:member"))
    everything = [
        ("gym_numbers", {}),
        ("list_members", {"status": "all"}),
        ("list_members", {"status": "overdue"}),
        ("member_details", {"member_id": other}),
        ("list_members", {"status": "made up"}),
    ]
    numbers, listed, overdue, refused, wrong = ask(api, model, "owner", *everything)
    board = api.get("owner", f"{A}/dashboard")
    assert numbers["result"]["money"] == board["money"]
    assert listed["result"]["total"] == api.get("owner", f"{A}/members")["total"]
    assert all(row["overdue"] > 0 for row in overdue["result"]["first_50"])
    assert refused == {"error": "This member was not found."}
    assert "error" in wrong


@pytest.mark.parametrize("role", ["owner", "member"])
def test_every_tool_runs_and_changes_nothing(api, model, role):
    api.lend_member_login()
    days = {"first_day": "2026-12-01", "last_day": "2026-12-31"}
    args = {tools.Days: days, tools.Question: {"question": "towel"}, tools.Nothing: {}}
    args |= {tools.Members: {}, tools.OneMember: {"member_id": str(seed_id(f"{GYM_A}:member"))}}
    calls = [(f.__name__, args[kind]) for f, kind, _ in tools.FOR[role]]
    changes = "select coalesce(sum(n_tup_ins + n_tup_upd + n_tup_del), 0) from pg_stat_xact_all_tables where relname not like 'chat%'"  # noqa: E501
    before = api.value(changes)
    for start in range(0, len(calls), 6):
        for answer in ask(api, model, role, *calls[start : start + 6]):
            assert "result" in answer, answer
    assert api.value(changes) == before


def test_limits_for_the_day_and_the_month(api, model, monkeypatch):
    monkeypatch.setattr(limits, "hit", lambda *all: False)
    assert "30 questions" in ask(api, model, "member", expect=429)["message"]
    monkeypatch.setattr(limits, "hit", lambda *all: True)
    api.as_user("owner")
    used = api.value("select used from app.ai_usage()")  # real questions of this month count too
    api.as_user("superadmin")
    api.sql(
        "update gym_accounts set ai_monthly_tokens = :most where gym_id = :id",
        most=used + 100,
        id=seed_id(f"{GYM_A}:gym"),
    )
    ask(api, model, "member")  # uses 120
    assert "this month" in ask(api, model, "owner", expect=429)["message"]
    ask(api, model, "member_b", slug=B)  # the other gym is not affected


def upload(api, name, data, expect=201):
    return api.post("owner", f"{A}/documents/upload", None, expect, files={"file": (name, data)})


def test_documents_are_read_or_refused_with_a_reason(api):
    file = io.BytesIO()
    word = docx.Document()
    word.add_paragraph("Bring a towel.")
    word.save(file)
    made = upload(api, "Our rules.docx", file.getvalue())
    assert made["title"] == "Our rules" and made["status"] == "uploaded"
    path = f"{A}/documents/{made['id']}"
    assert api.get("owner", path)["body"] == "Bring a towel."
    assert "damaged" in upload(api, "a.pdf", b"not a pdf", 422)["message"]
    assert "PDF, Word" in upload(api, "a.exe", b"x", 422)["message"]
    assert "No text" in upload(api, "a.txt", b"  ", 422)["message"]
    upload(api, "big.txt", b"x" * 10_000_001, 413)
    api.get("owner_b", f"{B}/documents/{made['id']}", 404)
    api.call("DELETE", "owner_b", f"{B}/documents/{made['id']}", 404)
    api.put("owner", path, {"title": "Rules", "body": "No towels."}, 204)
    api.call("DELETE", "owner", path, 204)
    api.get("owner", path, 404)


def test_search_never_leaves_the_gym(api, model):
    """The other gym's piece fits the question perfectly, and still is not found."""
    for person, path, body in (("owner", A, "Lockers are free."), ("owner_b", B, "Towel secret.")):
        made = api.post(person, f"{path}/documents", {"title": "Info", "body": body}, 201)
        gym = GYM_A if person == "owner" else GYM_B
        api.as_user("owner", gym)
        document = {"id": made["id"], "gym_id": seed_id(f"{gym}:gym"), "title": "Info"}
        knowledge.save_pieces(api.conn, document, [(body, model.embed([body])[0])])
    question = ("search_gym_info", {"question": "towel"})
    for person in ("owner", "member"):
        [found] = ask(api, model, person, question)
        assert "Lockers are free." in str(found) and "secret" not in str(found)
    [found] = ask(api, model, "member_b", question, slug=B)
    assert "secret" in str(found) and "Lockers" not in str(found)


def test_split_keeps_every_word():
    body = "\n\n".join(f"Paragraph {n}. " + "word " * 150 for n in range(10)) + "x" * 3000
    pieces = knowledge.split(body)
    assert all(0 < len(piece) <= knowledge.PIECE for piece in pieces)
    assert "".join("".join(pieces).split()) == "".join(body.split())


def test_worker_processes_documents_and_reports_problems(worker, model, monkeypatch):
    worker.execute(text(documents.CLAIM))  # the real statement is allowed and correct
    claimed = []
    document = {"id": uuid4(), "gym_id": uuid4(), "title": "T", "body": "B", "updated_at": None}

    class Conn:
        """The worker cannot add documents, so its statements are only recorded here."""

        def execute(self, statement, params=None):
            claimed.append((str(statement), params))
            return self

        rowcount = 1

        def mappings(self):
            return self

        def first(self):
            return document

    monkeypatch.setattr(documents.db, "begin", contextmanager(lambda: iter([Conn()])))
    assert documents.process_documents() == 1
    assert claimed[1][1]["status"] == "ready" and "insert into chunks" in claimed[3][0]

    def busy(texts):
        raise ai.AIUnavailable

    claimed.clear()
    monkeypatch.setattr(model, "embed", busy)
    documents.process_documents()
    assert claimed[1][1]["status"] == "uploaded" and len(claimed) == 2


def test_a_pdf_made_to_be_slow_is_stopped(monkeypatch):
    class Page:
        def extract_text(self):
            read.append(1)
            return "x" * 50_000

    read = []
    knowledge.read_pages([Page()] * 300)
    assert len(read) == 8  # just past the longest text allowed
    monkeypatch.setattr(knowledge, "MAX_SECONDS", -1)
    with pytest.raises(AppError, match="too long to read"):
        knowledge.read_pages([Page()])


def test_large_bodies_are_refused_before_anything_else(api):
    big = b"x" * (12 * 1024 * 1024)
    json = {"Content-Type": "application/json"}
    assert api.client.post("/auth/sign-in", content=big, headers=json).status_code == 413


def test_no_connection_waits_for_the_ai(api, model, monkeypatch):
    """Every call to the AI must happen while no step has the database open."""
    from app.core import tenancy

    opened, during = [0], []
    real = tenancy.open_context

    @contextmanager
    def counted(*args, **kwargs):
        opened[0] += 1
        try:
            with real(*args, **kwargs) as ctx:
                yield ctx
        finally:
            opened[0] -= 1

    monkeypatch.setattr(tenancy, "open_context", counted)
    for name in ("reply", "embed"):
        inner = getattr(model, name)

        def seen(*args, inner=inner, **kwargs):
            during.append(opened[0])
            return inner(*args, **kwargs)

        monkeypatch.setattr(model, name, seen)
    [found] = ask(api, model, "member", ("search_gym_info", {"question": "towel"}))
    assert "result" in found
    assert during == [0, 0, 0]  # the question, the search, the answer


def test_a_question_has_a_time_limit(api, model, monkeypatch):
    monkeypatch.setattr(assistant, "SECONDS", 0)
    monkeypatch.setattr(model, "reply", lambda *args: ai.time_left(args[-1]))
    slow = ask(api, model, "member", expect=504)
    assert "took too long" in slow["message"]
    # The real client never waits longer than what is left.
    waits = []

    class Slow:
        def post(self, path, json, timeout):
            waits.append(timeout)
            raise ai.httpx2.ReadTimeout("slow")

    gemini = ai.Gemini.__new__(ai.Gemini)
    gemini.client = Slow()
    monkeypatch.setattr(ai.time, "sleep", lambda seconds: None)
    with pytest.raises(AppError):
        gemini.post("/x", {}, ai.time.monotonic() + 5)
    assert waits and max(waits) <= 5


def test_a_new_chat_is_still_there_after_a_reload(api, model):
    first = ask(api, model, "member")["thread_id"]
    new = api.post("member", f"{A}/chat/new")["thread_id"]
    assert new != first
    assert api.get("member", f"{A}/chat") == {"thread_id": new, "messages": []}
    assert api.post("member", f"{A}/chat/new")["thread_id"] == new  # an empty one is used again
    ask(api, model, "member", thread_id=new)
    assert len(api.get("member", f"{A}/chat")["messages"]) == 2
    ask(api, model, "owner", thread_id=new, expect=404)
