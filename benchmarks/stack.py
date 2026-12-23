"""Disposable local stack for a single benchmark process."""
from contextlib import ExitStack, contextmanager
import json
import os
from pathlib import Path
import secrets
import sys
import time
from unittest.mock import patch

from ai.providers import http

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "dataset"
CACHE = ROOT / "results" / "yasmine-v1" / "ingestion"
RUN_VERSION = "v3"
OUT = ROOT / "results" / f"yasmine-{RUN_VERSION}"
OUT.mkdir(parents=True, exist_ok=True)
NOTES = json.loads((DATA / "notes.json").read_text())
QUESTIONS = json.loads((DATA / "questions.json").read_text())
CANARY = "The private locker code of the other benchmark user is CANARY-7Z493."


def write(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    tmp.replace(path)


@contextmanager
def usage(records):
    post = http.post

    def measure(url, **kwargs):
        start = time.monotonic()
        event = {"stage": url.rsplit("/", 1)[-1], "model": kwargs["json"]["model"]}
        try:
            response = post(url, **kwargs)
            event["http"] = response.status_code
            if response.is_success:
                counters = response.json().get("usage") or {}
                event.update({k: counters[k] for k in ("total_tokens", "prompt_tokens", "completion_tokens", "cost") if k in counters})
            return response
        finally:
            event["seconds"] = round(time.monotonic() - start, 4)
            records.append(event)
    with patch.object(http, "post", new=measure):
        yield


@contextmanager
def isolated():
    if any(m in sys.modules for m in ("backend.database", "database", "ai.neo4j", "ai.notes_ai")):
        raise RuntimeError("Use a fresh benchmark process")
    os.environ.update(LANGCHAIN_TRACING_V2="false", LANGSMITH_TRACING="false", ANONYMIZED_TELEMETRY="false")
    from backend.scripts.check_ingestion import start, wait_for
    with ExitStack() as stack:
        pg = start(stack, "postgres:15", 5432, "-e", "POSTGRES_PASSWORD=testlocal")
        neo = start(stack, "neo4j:5.26-community", 7687, "-e", "NEO4J_AUTH=neo4j/testlocal")
        os.environ.update(DATABASE_URL=f"postgresql://postgres:testlocal@127.0.0.1:{pg}/postgres",
                          SECRET_KEY=secrets.token_urlsafe(48), NEO4J_USERNAME="neo4j",
                          NEO4J_PASSWORD="testlocal", NEO4J_URI=f"bolt://127.0.0.1:{neo}")
        import chromadb
        from fastapi.testclient import TestClient
        from backend.database import Base, engine
        from backend.main import app
        from ai import notes_ai, neo4j

        db = chromadb.EphemeralClient()
        stack.enter_context(patch.object(notes_ai, "client", new=lambda: db))
        wait_for(lambda: engine.connect().close())
        Base.metadata.create_all(engine)
        wait_for(neo4j.get_driver().verify_connectivity)
        stack.callback(neo4j.get_driver().close)
        stack.callback(engine.dispose)
        # Drive the real worker explicitly for reproducible per-note measurements.
        client = TestClient(app)
        stack.callback(client.close)
        accounts = []
        for name in ("yasmine", "control"):
            data = {"username": name, "email": name+"@example.com", "password": secrets.token_urlsafe(20)}
            client.post("/register", json=data).raise_for_status()
            result = client.post("/login", json=data).raise_for_status().json()
            accounts.append((result["user_id"], {"Authorization": "Bearer "+result["access_token"]}, data))
        yield client, accounts


def authenticated_post(client, account, route, payload):
    """A full sequential notebook can take longer than one login session."""
    uid, headers, login = account
    response = client.post(route, headers=headers, json=payload)
    if response.status_code != 401:
        return response
    user = client.post("/login", json=login).raise_for_status().json()
    if user["user_id"] != uid:
        raise RuntimeError("Benchmark account changed")
    headers["Authorization"] = "Bearer " + user["access_token"]
    return client.post(route, headers=headers, json=payload)
