"""Opt-in smoke test with disposable Docker databases and synthetic provider responses."""
import concurrent.futures
import os
import secrets
import subprocess
import sys
import time
import uuid
from contextlib import ExitStack

import chromadb
from fastapi.testclient import TestClient
from sqlalchemy import text


def docker(*args):
    return subprocess.check_output(["docker", *args], text=True).strip()


def start(stack, image, port, *params):
    cid = docker("run", "--pull=never", "--rm", "-d", "-p", f"127.0.0.1::{port}", *params, image)
    stack.callback(docker, "stop", "-t", "2", cid)
    return docker("port", cid, str(port)).split(":")[-1]


def wait_for(check):
    for _ in range(60):
        try:
            check()
            return
        except Exception:
            time.sleep(1)
    check()


def check():
    from backend.main import app
    from backend import ingestion, retrieval
    from backend.database import engine
    from ai import notes_ai as vec, neo4j as graph
    from ai.memory import Analysis

    wait_for(lambda: engine.connect().close())
    subprocess.run([sys.executable, "-m", "alembic", "upgrade", "head"], cwd="backend", check=True)
    wait_for(graph.get_driver().verify_connectivity)
    with engine.begin() as conn:
        conn.execute(text("insert into notes (title,content) values ('private','legacy')"))
    db = chromadb.EphemeralClient()
    vec.client = lambda: db
    vec.embed = lambda texts, kind: [[1., 2., 3.] for _ in texts]

    def analyze(content, nid, rev):
        atoms = []
        for sentence in content.split("; "):
            source, target = sentence.split(" uses ")
            atoms.append(dict(text=sentence, type="Fact", evidence=sentence, entities=[
                dict(name=source, type="Project"), dict(name=target, type="Technology")],
                relationships=[dict(source=source, target=target, type="USES")]))
        return Analysis(title=content, topic="Idea", summary=content, atoms=atoms).for_note(content, nid, rev)

    ingestion.analyze_note = analyze
    c = TestClient(app)  # Manual processing below, no lifespan worker.

    def login(name):
        data = {"username": name, "email": name+"@example.com", "password": "testlocal"}
        assert c.post("/register", json=data).is_success
        return {"Authorization": "Bearer "+c.post("/login", json=data).json()["access_token"]}

    def add(h, content, key=None):
        res = c.post("/add-note", headers=h, json={"content": content, "request_id": key or str(uuid.uuid4())})
        assert res.is_success, res.text
        return res.json()["data"]["id"]

    def drain():
        while ingestion.process_next():
            pass
        for h in (alice, bob):
            notes = c.get("/notes", headers=h).json()
            assert all(n["processingStatus"] == "completed" for n in notes), notes

    alice, bob = login("alice"), login("bob")
    assert c.get("/notes", headers=alice).json() == []
    key = str(uuid.uuid4())
    with concurrent.futures.ThreadPoolExecutor(2) as pool:
        ids = list(pool.map(lambda _: add(alice, "Atlas uses FastAPI; Atlas uses SQL", key), range(2)))
    assert ids[0] == ids[1]
    path = "/notes/"+str(ids[0])
    second = add(alice, "ATLAS uses FastAPI")
    add(bob, "Atlas uses Chroma")
    drain()
    assert vec.collection(1).count() == 3
    assert graph.expand(1, [f"{ids[0]}:1:0"]) == [f"{second}:1:0", f"{ids[0]}:1:1"]
    names = graph.match_entities(1, "What uses SQL?")
    assert names == [{"key": "sql", "type": "Technology"}]
    assert graph.match_entities(2, "What uses SQL?") == []
    linked = graph.expand(1, [], entities=names)
    assert linked[0] == f"{ids[0]}:1:1" and f"{second}:1:0" in linked
    assert graph.expand(1, linked, entities=names) == []
    assert graph.expand(1, [], entities=names, limit=1) == linked[:1]
    data = c.get("/graph", headers=alice).json()
    assert len(data["nodes"]) == 5, data
    assert len([e for e in data["links"] if e["kind"] == "USES"]) == 2
    real_search = vec.search_atoms
    vec.search_atoms = lambda uid, qs, **kwargs: {f"{ids[0]}:1:1": 0.1}
    docs = retrieval.retrieve(1, ["SQL"])
    assert len(docs) == 2 and docs[1]["id"] == second and docs[1]["content"] == "ATLAS uses FastAPI"
    assert len(docs[0]["matches"]) == 2
    vec.search_atoms = lambda uid, qs, **kwargs: {}
    assert {n["id"] for n in retrieval.retrieve(1, ["SQL"])} == {ids[0], second}
    assert retrieval.retrieve(2, ["SQL"]) == []
    vec.search_atoms = real_search
    assert c.put(path, headers=alice, json={"content": "Atlas uses Neo4j"}).is_success
    drain()
    assert set(vec.search_atoms(1, ["Atlas"])) == {f"{ids[0]}:2:0", f"{second}:1:0"}
    assert c.delete(path, headers=alice).is_success
    drain()
    assert vec.collection(1).count() == 1
    assert "FastAPI" in str(c.get("/graph", headers=alice).json())
    assert c.delete(f"/notes/{second}", headers=alice).is_success
    drain()
    with graph.get_driver().session() as session:
        assert session.run("MATCH (n {user_id:1}) RETURN count(n)").single()[0] == 0
    assert vec.collection(1).count() == 0 and vec.collection(2).count() == 1
    assert "Chroma" in str(c.get("/graph", headers=bob).json())
    print("Migration, duplicate submission, graph expansion, edits, cleanup and isolation passed.")


if __name__ == "__main__":
    with ExitStack() as stack:
        pg = start(stack, "postgres:15", 5432, "-e", "POSTGRES_PASSWORD=testlocal")
        neo = start(stack, "neo4j:5.26-community", 7687, "-e", "NEO4J_AUTH=neo4j/testlocal")
        os.environ.update(DATABASE_URL=f"postgresql://postgres:testlocal@127.0.0.1:{pg}/postgres",
                          SECRET_KEY=secrets.token_urlsafe(48), NEO4J_USERNAME="neo4j",
                          NEO4J_PASSWORD="testlocal", NEO4J_URI=f"bolt://127.0.0.1:{neo}",
                          LANGCHAIN_TRACING_V2="false", LANGSMITH_TRACING="false",
                          ANONYMIZED_TELEMETRY="false")
        check()
