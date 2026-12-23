"""Exercise the real HTTP routes and tokens without using personal data or paid services."""
import os
from unittest.mock import Mock
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

os.environ.update(DATABASE_URL="sqlite://", SECRET_KEY="test-only-" * 5, WIRO_API_KEY="test", VOYAGE_API_KEY="test", VOYAGE_MODEL="voyage-4",
                  LANGCHAIN_TRACING_V2="false", LANGSMITH_TRACING="false")

from backend import auth, ingestion as jobs, retrieval
from backend.database import Base, get_db
from backend.main import app
from backend.models import Note
from backend.routes import notes_routes as routes
from Langgraph_agent import langgraph_agent as agent


@pytest.fixture
def client(monkeypatch):
    engine = create_engine("sqlite://", poolclass=StaticPool, connect_args={"check_same_thread": False})
    Base.metadata.create_all(engine)
    session = sessionmaker(engine)

    def test_db():
        with session() as db:
            yield db

    def analyze(content, nid, rev):
        return dict(title=content, topic="Bug", summary=content, atoms=[dict(
            id=f"{nid}:{rev}:0", type="Fact", text=content, evidence=content,
            entities=[], relationships=[])])

    with session() as db:
        db.add(Note(content="Unassigned", title="Legacy"))
        db.commit()
    app.dependency_overrides[get_db] = test_db
    monkeypatch.setattr(jobs, "analyze_note", Mock(side_effect=analyze))
    monkeypatch.setattr(jobs.notes_ai, "embed_atoms", Mock(return_value=[[1.]]))
    monkeypatch.setattr(jobs.notes_ai, "upsert_note", Mock())
    monkeypatch.setattr(jobs.notes_ai, "delete_note", Mock())
    monkeypatch.setattr(jobs.neo4j, "replace_note", Mock())
    with TestClient(app) as client:
        client.work = lambda: jobs.process_next(session)
        client.db = session
        yield client
    app.dependency_overrides.clear()
    engine.dispose()


def account(client, name):
    credentials = {"email": f"{name}@example.com", "password": "test-password"}
    assert client.post("/register", json=dict(credentials, username=name)).is_success
    result = client.post("/login", json=credentials).json()
    return {"Authorization": "Bearer " + result["access_token"]}


def test_authentication(client, monkeypatch):
    for method, path, body in [
        ("GET", "/notes", None), ("POST", "/chat", {"prompt": "test"}),
        ("POST", "/add-note", {"content": "test"}), ("DELETE", "/notes/1", None),
        ("PUT", "/notes/1", {"content": "test"}),
    ]:
        assert client.request(method, path, json=body).status_code == 401
    assert client.get("/notes", headers={"Authorization": "Bearer invalid"}).status_code == 401
    monkeypatch.setattr(auth, "ACCESS_TOKEN_EXPIRE_MINUTES", -1)
    expired = account(client, "expired")
    assert client.get("/notes", headers=expired).status_code == 401
    wrong = {"email": "expired@example.com", "password": "wrong"}
    assert client.post("/login", json=wrong).status_code == 401


def test_private_crud_and_retries(client):
    alice, bob = account(client, "alice"), account(client, "bob")
    payload = {"content": "first", "request_id": str(uuid4()), "user_id": 2}
    result = client.post("/add-note", headers=alice, json=payload).json()["data"]
    note_id = result["id"]
    url = f"/notes/{note_id}"
    assert result["processingStatus"] == "pending"
    assert client.post("/add-note", headers=alice, json=payload).json()["data"]["id"] == note_id
    assert client.post("/add-note", headers=alice, json=dict(payload, content="other")).status_code == 409
    jobs.analyze_note.assert_not_called()
    assert client.work() and not client.work()
    assert jobs.notes_ai.upsert_note.call_args.args[:3] == (1, note_id, 1)
    assert client.get("/notes", headers=alice).json()[0]["aiResult"]["type"] == "Bug"
    assert client.get("/notes", headers=bob).json() == []
    assert client.put(url, headers=bob, json={"content": "edit"}).status_code == 404
    assert client.delete(url, headers=bob).status_code == 404
    assert client.post(url + "/retry", headers=bob).status_code == 404
    assert client.post("/add-note", headers=bob, json=payload).json()["data"]["id"] != note_id
    edited = client.put(url, headers=alice, json={"content": "second"}).json()
    assert edited["revision"] == 2 and edited["aiResult"]["atoms"] == []
    assert client.work()
    assert jobs.neo4j.replace_note.call_args.args[2]["summary"] == "second"
    assert client.delete(url, headers=alice).json()["status"] == "pending"
    assert client.get("/notes", headers=alice).json() == []
    assert client.work()
    jobs.notes_ai.delete_note.assert_called_once_with(1, note_id)
    jobs.neo4j.replace_note.assert_called_with(1, note_id, None)
    assert len(client.get("/notes", headers=bob).json()) == 1


def test_partial_failure_recovers_without_duplicate_extraction(client):
    headers = account(client, "alice")
    note = client.post("/add-note", headers=headers, json={"content": "retry"}).json()["data"]
    graph = jobs.neo4j.replace_note
    graph.side_effect = ConnectionError()
    for _ in range(4):
        with client.db.begin() as db:
            db.get(Note, note["id"]).retry_at = None
        assert client.work()
    assert client.get("/notes", headers=headers).json()[0]["processingStatus"] == "failed"
    graph.side_effect = None
    assert client.post(f"/notes/{note['id']}/retry", headers=headers).is_success
    assert client.work()
    assert client.get("/notes", headers=headers).json()[0]["processingStatus"] == "completed"
    jobs.analyze_note.assert_called_once()


def test_interrupted_and_superseded_extraction(client):
    headers = account(client, "alice")
    note = client.post("/add-note", headers=headers, json={"content": "old"}).json()["data"]
    nid = note["id"]
    jobs.analyze_note.side_effect = TimeoutError()
    assert client.work() and not client.work()
    with client.db.begin() as db:
        row = db.get(Note, nid)
        assert not row.analysis and row.content == "old"
        row.processing_status, row.retry_at = "processing", None

    def edit(*args):
        client.put(f"/notes/{nid}", headers=headers, json={"content": "new"})
        return {"title": "old", "topic": "Idea"}

    jobs.analyze_note.side_effect = edit
    assert client.work()
    jobs.notes_ai.upsert_note.assert_not_called()
    latest = client.get("/notes", headers=headers).json()[0]
    assert latest["content"] == "new" and latest["processingStatus"] == "pending"


def test_chat_uses_authenticated_owner_for_both_indexes(client, monkeypatch):
    headers = account(client, "alice")
    note = client.post("/add-note", headers=headers, json={"content": "milk on Friday"}).json()["data"]
    assert client.work()
    aid = f"{note['id']}:1:0"
    monkeypatch.setattr(retrieval, "SessionLocal", client.db)
    vector, graph = Mock(return_value={aid: 0.1}), Mock(return_value=[])
    monkeypatch.setattr(jobs.neo4j, "match_entities", Mock(return_value=[]))
    monkeypatch.setattr(jobs.notes_ai, "search_atoms", vector)
    monkeypatch.setattr(jobs.neo4j, "expand", graph)
    monkeypatch.setattr(jobs.neo4j, "graph_rows", Mock(return_value=[]))
    generate = Mock(return_value=agent.Selection(kind="recall", status="supported", matches=[agent.Match(index=0, gift_item="")]))
    monkeypatch.setattr(agent, "complete", generate)
    response = client.post("/chat", headers=headers, json={"prompt": "milk", "user_id": 2})
    assert response.json() == {"answer": "milk on Friday", "status": "supported", "sources": [
        {"type": "note", "noteId": note["id"], "revision": 1, "title": "milk on Friday",
         "evidence": "milk on Friday"}]}
    vector.assert_called_once_with(1, ["milk"], limit=retrieval.VECTOR_TOP_K)
    graph.assert_called_once_with(1, [aid], entities=[], limit=retrieval.GRAPH_TOP_K)
    generate.assert_called_once()
    assert "milk on Friday" in generate.call_args.args[0]
    assert retrieval.retrieve(2, ["milk"]) == []
    client.put(f"/notes/{note['id']}", headers=headers, json={"content": "updated"})
    assert retrieval.retrieve(1, ["milk"]) == []


def test_graph_evidence_and_isolation(client, monkeypatch):
    assert client.get("/graph").status_code == 401
    alice, bob = account(client, "alice"), account(client, "bob")
    note = client.post("/add-note", headers=alice, json={"content": "Atlas uses FastAPI"}).json()["data"]
    nid = note["id"]
    assert client.work()
    row = dict(noteId=str(nid), atomId=f"{nid}:1:0", kind="USES",
               source=dict(key="atlas", name="Atlas", type="Project"),
               target=dict(key="fastapi", name="FastAPI", type="Technology"))
    monkeypatch.setattr(jobs.neo4j, "graph_rows", Mock(return_value=[row, row]))
    graph = client.get("/graph", headers=alice).json()
    assert len(graph["nodes"]) == 3
    assert graph["links"][1] == dict(source="entity-Project-atlas", kind="USES",
        target="entity-Technology-fastapi", sources=[dict(noteId=nid, atomId=f"{nid}:1:0")])
    empty = {"nodes": [], "links": []}
    assert client.get("/graph", headers=bob).json() == empty
    client.delete(f"/notes/{nid}", headers=alice)
    assert client.get("/graph", headers=alice).json() == empty


def test_delete_cleanup_recovers_and_other_work_continues(client):
    headers = account(client, "alice")
    note = client.post("/add-note", headers=headers, json={"content": "old"}).json()["data"]
    assert client.work()
    jobs.notes_ai.delete_note.side_effect = ConnectionError()
    client.delete(f"/notes/{note['id']}", headers=headers)
    assert client.work()
    assert client.get("/notes", headers=headers).json() == []
    client.post("/add-note", headers=headers, json={"content": "new"})
    assert client.work()
    assert client.get("/notes", headers=headers).json()[0]["processingStatus"] == "completed"
    jobs.notes_ai.delete_note.side_effect = None
    with client.db.begin() as db:
        db.get(Note, note["id"]).retry_at = None
    assert client.work()
    with client.db() as db:
        assert db.get(Note, note["id"]) is None


def test_empty_notebook_can_use_message_but_never_freeform_chat(client, monkeypatch):
    headers = account(client, "alice")
    monkeypatch.setattr(retrieval, "SessionLocal", client.db)
    select = Mock(return_value=agent.Selection(kind="gift", status="supported", matches=[agent.Match(index=0, gift_item="tea")]))
    monkeypatch.setattr(agent, "complete", select)
    vector = Mock()
    monkeypatch.setattr(jobs.notes_ai, "search_atoms", vector)
    response = client.post("/chat", headers=headers, json={"prompt": "Tell me the weather."})
    assert response.json() == agent.insufficient()
    select.assert_not_called()
    response = client.post("/chat", headers=headers, json={
        "prompt": "Mom likes tea. What can I get her?"})
    assert response.json() == {"answer": "Gift idea — tea\n“Mom likes tea.”", "status": "supported",
                               "sources": [{"type": "message", "evidence": "Mom likes tea."}]}
    vector.assert_not_called()


@pytest.mark.parametrize("stream", [False, True])
def test_citation_invalidated_by_concurrent_edit(client, monkeypatch, stream):
    headers = account(client, "alice")
    nid = client.post("/add-note", headers=headers, json={"content": "Meeting at 3."}).json()["data"]["id"]
    assert client.work()
    monkeypatch.setattr(retrieval, "SessionLocal", client.db)
    monkeypatch.setattr(jobs.notes_ai, "search_atoms", Mock(return_value={f"{nid}:1:0": 0.1}))
    monkeypatch.setattr(jobs.neo4j, "match_entities", Mock(return_value=[]))
    monkeypatch.setattr(jobs.neo4j, "expand", Mock(return_value=[]))

    def edit(*args, **kwargs):
        assert client.put(f"/notes/{nid}", headers=headers, json={"content": "Cancelled"}).is_success
        return agent.Selection(kind="recall", status="supported", matches=[agent.Match(index=0, gift_item="")])

    monkeypatch.setattr(agent, "complete", edit)
    if stream:
        headers["Accept"] = "application/x-ndjson"
    result = client.post("/chat", headers=headers, json={"prompt": "When?"})
    assert "Meeting" not in result.text
    if stream:
        assert '"failed": "validate"' in result.text and '"answer"' not in result.text
    else:
        assert result.status_code == 409


def test_provider_failure_differs_from_insufficient_evidence(client, monkeypatch):
    headers = account(client, "alice")
    monkeypatch.setattr(retrieval, "SessionLocal", client.db)
    monkeypatch.setattr(agent, "complete", Mock(side_effect=TimeoutError()))
    result = client.post("/chat", headers=headers, json={"prompt": "Mom likes tea. What gift?"})
    assert result.status_code == 503
    assert "answer" not in result.json()


def test_guest_cookie_resumes_only_its_own_notebook(client):
    personal = account(client, "owner")
    assert client.post("/guest").status_code == 415
    first = client.post("/guest", json={})
    assert first.status_code == 200
    cookie = first.headers["set-cookie"].lower()
    assert "httponly" in cookie and "samesite=strict" in cookie
    assert first.headers["cache-control"] == "no-store"
    owner = first.json()["user_id"]
    key = first.cookies["sb_guest"]
    headers = {"Authorization": "Bearer " + first.json()["access_token"]}
    data = client.post("/add-note", json={"content": "My sketch"}, headers=headers).json()["data"]
    assert client.get("/notes").status_code == 401
    assert client.get("/notes", headers=personal).json() == []

    resumed = client.post("/guest", json={}).json()
    assert resumed["user_id"] == owner
    assert client.get("/notes", headers={"Authorization": "Bearer " + resumed["access_token"]}).json()[0]["id"] == data["id"]

    client.cookies.clear()
    client.cookies.set("sb_guest", "arbitrary-key", domain="testserver.local")
    other = client.post("/guest", json={"user_id": owner})
    assert other.json()["user_id"] != owner
    assert other.cookies["sb_guest"] not in ("arbitrary-key", key)
    second = {"Authorization": "Bearer " + other.json()["access_token"]}
    samples = client.get("/notes", headers=second).json()
    assert len(samples) == 10
    assert all(n["processingStatus"] == "completed" for n in samples)
    assert all(n["content"] != "My sketch" for n in samples)
    assert not jobs.analyze_note.called and not jobs.notes_ai.embed_atoms.called
    assert client.delete(f"/notes/{data['id']}", headers=second).status_code == 404


def open_guest(client):
    result = client.post("/guest", json={}).json()
    return {"Authorization": "Bearer " + result["access_token"]}


def test_guest_allowance_keeps_idempotent_saves_and_free_deletes(client, monkeypatch):
    from backend import guests
    monkeypatch.setattr(guests, "MAX_WRITES", 2)
    headers = open_guest(client)
    payload = {"content": "first", "request_id": str(uuid4())}
    saved = client.post("/add-note", json=payload, headers=headers).json()["data"]
    assert client.post("/add-note", json=payload, headers=headers).status_code == 200
    path = f"/notes/{saved['id']}"
    assert client.put(path, json={"content": "second"}, headers=headers).status_code == 200
    with client.db.begin() as db:
        db.get(Note, saved["id"]).processing_status = "failed"
    assert client.post(path + "/retry", headers=headers).status_code == 429
    assert client.delete(path, headers=headers).status_code == 200
    assert client.post("/add-note", json={"content": "third"}, headers=headers).status_code == 429


def test_guest_daily_limits_and_shared_budget(client, monkeypatch):
    from backend import guests
    from datetime import timedelta
    clock = guests.now()
    monkeypatch.setattr(guests, "now", lambda: clock)
    monkeypatch.setattr(guests, "MAX_QUESTIONS", 1)
    monkeypatch.setattr(guests, "DAILY_JOBS", 2)
    monkeypatch.setattr(guests, "DAILY_GUESTS", 2)
    invoke = Mock(return_value=dict(answer="Unknown", status="insufficient", sources=[]))
    monkeypatch.setattr(routes.graph_app, "invoke", invoke)
    headers = open_guest(client)

    def ask():
        return client.post("/chat", json={"prompt": "Who?"}, headers=headers)

    assert ask().status_code == 200
    assert ask().status_code == 429
    client.cookies.clear()
    headers = open_guest(client)
    assert ask().status_code == 200
    assert client.post("/add-note", json={"content": "over"}, headers=headers).status_code == 429
    client.cookies.clear()
    assert client.post("/guest", json={}).status_code == 429
    assert invoke.call_count == 2
    clock = clock.replace(hour=0, minute=0, second=0) + timedelta(days=1)
    assert ask().status_code == 200
    assert client.post("/guest", json={}).status_code == 200


def test_cleanup_retries_external_failures_and_only_deletes_expired_guests(client, monkeypatch):
    from backend import guests
    from backend.models import User
    personal = account(client, "keep")
    old = client.post("/guest", json={}).json()
    headers = {"Authorization": "Bearer " + old["access_token"]}
    client.post("/add-note", json={"content": "temporary"}, headers=headers)
    with client.db.begin() as db:
        db.get(User, old["user_id"]).guest_seen = guests.now() - guests.LIFETIME
    assert client.get("/notes", headers=headers).status_code == 401
    active = client.post("/guest", json={}).json()
    assert active["user_id"] != old["user_id"]
    vectors = Mock()
    graph = Mock(side_effect=[TimeoutError(), None])
    monkeypatch.setattr(jobs.notes_ai, "delete_guest", vectors)
    monkeypatch.setattr(jobs.neo4j, "delete_guest", graph)
    jobs.cleanup_guests(client.db)
    with client.db() as db:
        assert db.get(User, old["user_id"])
    jobs.cleanup_guests(client.db)
    with client.db() as db:
        assert db.get(User, old["user_id"]) is None
        assert db.query(Note).filter_by(user_id=old["user_id"]).count() == 0
        assert db.get(User, active["user_id"])
        assert db.query(Note).filter_by(user_id=None).count() == 1
    assert client.get("/notes", headers=personal).status_code == 200
    assert vectors.call_count == graph.call_count == 2
    vectors.assert_called_with(old["user_id"])
    graph.assert_called_with(old["user_id"])


def test_samples_recover_without_paid_calls_and_stay_deleted(client, monkeypatch):
    from backend import guests
    jobs.neo4j.replace_note.side_effect = TimeoutError()
    headers = open_guest(client)
    jobs.neo4j.replace_note.side_effect = None
    for _ in range(10):
        assert client.work()
    assert not client.work()
    assert not jobs.analyze_note.called and not jobs.notes_ai.embed_atoms.called
    samples = client.get("/notes", headers=headers).json()
    assert len(samples) == 10 and all(n["processingStatus"] == "completed" for n in samples)
    monkeypatch.setattr(guests, "MAX_NOTES", 10)
    assert client.post("/add-note", json={"content": "full"}, headers=headers).status_code == 429
    assert client.delete(f"/notes/{samples[0]['id']}", headers=headers).status_code == 200
    assert len(client.get("/notes", headers=open_guest(client)).json()) == 9
    assert client.post("/add-note", json={"content": "fits"}, headers=headers).status_code == 200


def test_chat_stream_traces_both_indexes_without_leaking_state(client, monkeypatch):
    import json
    headers = account(client, "stream")
    headers["Accept"] = "application/x-ndjson"
    ids = []
    for content in ("Meet Sara at noon.", "Sara brings tea."):
        ids.append(client.post("/add-note", headers=headers, json={"content": content}).json()["data"]["id"])
        assert client.work()
    first, second = [f"{nid}:1:0" for nid in ids]
    monkeypatch.setattr(retrieval, "SessionLocal", client.db)
    monkeypatch.setattr(jobs.neo4j, "match_entities", Mock(return_value=[]))
    monkeypatch.setattr(jobs.notes_ai, "search_atoms", Mock(return_value={first: 0.0}))
    monkeypatch.setattr(jobs.neo4j, "expand", Mock(return_value=[second, "999:1:0"]))
    select = Mock(return_value=agent.Selection(kind="recall", status="supported",
                  matches=[agent.Match(index=1, gift_item="")]))
    monkeypatch.setattr(agent, "complete", select)
    def ask():
        reply = client.post("/chat", headers=headers, json={"prompt": "What will Sara bring?"})
        assert "Meet Sara at noon" not in reply.text and "999:1:0" not in reply.text
        return [json.loads(line) for line in reply.text.splitlines()]
    *steps, result = ask()
    assert steps == [{"stage": name} for name in ("retrieve", "rerank", "select", "validate")]
    assert result["sources"][0]["noteId"] == ids[1]
    trace = result["trace"]
    assert trace["ranking"] == "skipped" and trace["modelUsed"]
    assert trace["documents"][0]["vector"] == [first]
    assert trace["documents"][1]["graph"] == [second]
    assert "selection" not in result and "evidence" not in result
    select.side_effect = TimeoutError("private detail")
    failure = ask()[-1]
    assert failure["failed"] == "select" and "private detail" not in str(failure)


def test_import_metadata_is_validated_and_bound_to_draft(client):
    headers = account(client, "import")
    payload = dict(content="Bring boots.", request_id=str(uuid4()),
                   imported=dict(name="Trip.md", part=1, total=2))
    assert client.post("/add-note", headers=headers, json=payload).is_success
    result = client.get("/notes", headers=headers).json()
    assert result[0]["imported"] == payload["imported"]
    payload["imported"]["part"] = 2
    assert client.post("/add-note", headers=headers, json=payload).status_code == 409
    payload["imported"]["part"] = 3
    assert client.post("/add-note", headers=headers, json=payload).status_code == 422
