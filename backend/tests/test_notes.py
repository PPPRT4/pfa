"""Exercise the real HTTP routes and tokens without using personal data or paid services."""
import os
from unittest.mock import Mock
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

os.environ.update(DATABASE_URL="sqlite://", SECRET_KEY="test-only-" * 5, GROQ_API_KEY="test",
                  LANGCHAIN_TRACING_V2="false", LANGSMITH_TRACING="false")

from backend import auth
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

    def analyze(content):
        return dict(title=content, topic="Bug", atomic_note=content, entities=["test"], relations=[])

    with session() as db:
        db.add(Note(content="Unassigned", title="Legacy"))
        db.commit()
    app.dependency_overrides[get_db] = test_db
    monkeypatch.setattr(routes, "analyze_note", analyze)
    monkeypatch.setattr(routes.notes_ai, "upsert_note", Mock())
    monkeypatch.setattr(routes.notes_ai, "delete_note", Mock())
    monkeypatch.setattr(routes.neo4j, "replace_note", Mock())
    with TestClient(app) as client:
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
    assert result["aiResult"]["type"] == "Bug"
    assert client.post("/add-note", headers=alice, json=payload).json()["data"]["id"] == note_id
    assert client.post("/add-note", headers=alice, json=dict(payload, content="other")).status_code == 409
    routes.notes_ai.upsert_note.assert_called_once_with(1, note_id, "first", "Bug")
    assert len(client.get("/notes", headers=alice).json()) == 1
    assert client.get("/notes", headers=bob).json() == []
    assert client.put(url, headers=bob, json={"content": "edit"}).status_code == 404
    assert client.delete(url, headers=bob).status_code == 404
    assert client.post("/add-note", headers=bob, json=payload).json()["data"]["id"] != note_id
    edited = client.put(url, headers=alice, json={"content": "second"}).json()
    assert edited["aiResult"]["summary"] == "second"
    routes.notes_ai.upsert_note.assert_called_with(1, note_id, "second", "Bug")
    assert routes.neo4j.replace_note.call_args.args[2]["atomic_note"] == "second"
    assert client.delete(url, headers=alice).json()["status"] == "deleted"
    routes.notes_ai.delete_note.assert_called_once_with(1, note_id)
    routes.neo4j.replace_note.assert_called_with(1, note_id, None)
    assert client.get("/notes", headers=alice).json() == []
    assert len(client.get("/notes", headers=bob).json()) == 1


def test_partial_failure_recovers_without_duplicates_or_stale_chat(client):
    headers = account(client, "alice")
    payload = {"content": "retry", "request_id": str(uuid4())}
    graph = routes.neo4j.replace_note
    graph.side_effect = ConnectionError()
    note = client.post("/add-note", headers=headers, json=payload).json()["data"]
    assert note["apiStatus"] == "pending"
    assert client.post("/chat", headers=headers, json={"prompt": "hello"}).status_code == 503
    graph.side_effect = None
    retry = client.post("/add-note", headers=headers, json=payload).json()["data"]
    assert retry["id"] == note["id"] and retry["apiStatus"] == "success"
    assert len(client.get("/notes", headers=headers).json()) == 1
    url = f"/notes/{note['id']}"
    routes.notes_ai.upsert_note.side_effect = ConnectionError()
    assert client.put(url, headers=headers, json={"content": "updated"}).json()["apiStatus"] == "pending"
    routes.notes_ai.upsert_note.side_effect = None
    assert client.get("/notes", headers=headers).json()[0]["apiStatus"] == "success"
    assert graph.call_args.args[2]["atomic_note"] == "updated"
    graph.side_effect = ConnectionError()
    assert client.delete(url, headers=headers).json()["status"] == "pending"
    assert client.get("/notes", headers=headers).json() == []
    graph.side_effect = None
    assert client.get("/notes", headers=headers).json() == []
    graph.assert_called_with(1, note["id"], None)


def test_chat_uses_authenticated_owner_for_both_indexes(client, monkeypatch):
    headers = account(client, "alice")
    vector, graph = Mock(return_value=[]), Mock(return_value=[])
    monkeypatch.setattr(agent, "chercher_notes", vector)
    monkeypatch.setattr(agent, "search_graph", graph)
    monkeypatch.setattr(agent, "safe_generate", Mock(side_effect=[
        '["milk"]', "SEARCH", "answer", '{"supported":true}'
    ]))
    response = client.post("/chat", headers=headers, json={"prompt": "milk", "user_id": 2})
    assert response.json() == {"answer": "answer"}
    vector.assert_called_once_with("milk", user_id=1)
    graph.assert_called_once_with("milk", user_id=1)
