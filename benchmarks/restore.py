"""Replay the actual saved analysis and vectors without another provider call."""
import argparse
from datetime import datetime
import json
import os
from urllib.parse import urlsplit
import uuid

import httpx

from .ingest import ALL, CACHE
from .stack import NOTES


def checkpoint(note):
    row = json.loads((CACHE / (note["id"]+".json")).read_text())
    if row["id"] != note["id"] or row["content"] != note["content"] or row["status"] != "completed":
        raise ValueError(f"Missing or invalid ingestion for {note['id']}")
    from ai.providers import setting
    models = {"completions": setting("WIRO_MODEL"), "embeddings": setting("VOYAGE_MODEL")}
    if any(e["model"] != models[e["stage"]] for e in row["usage"]):
        raise ValueError("Saved ingestion used different models")
    return row


def restore(user_id, notes):
    from ai import neo4j, notes_ai
    from ai.memory import Analysis
    from backend.database import SessionLocal
    from backend.models import Note

    mapping = {}
    for note in notes:
        record = checkpoint(note)
        key = str(uuid.uuid5(uuid.NAMESPACE_URL, "yasmine-v1/" + note["id"]))
        with SessionLocal.begin() as db:
            row = db.query(Note).filter_by(user_id=user_id, request_id=key).first()
            if row:
                if row.content != note["content"] or row.processing_status != "completed":
                    raise ValueError(f"Existing note changed: {note['id']}")
                mapping[row.id] = note["id"]
                continue
            payload = record["analysis"]
            vectors = record["vectors"]
            if len(vectors) != len(payload["atoms"]) or any(len(v) != 1024 for v in vectors):
                raise ValueError("Inconsistent embedding checkpoint")
            for atom in payload["atoms"]:
                atom.pop("id")
                for entity in atom["entities"]:
                    entity.pop("key")
            validated = Analysis.model_validate(payload)
            row = Note(user_id=user_id, request_id=key, content=note["content"], title=validated.title,
                       topic=validated.topic, processing_status="completed", revision=1,
                       created_at=datetime.fromisoformat(note["date"]+"T12:00:00+01:00"))
            db.add(row)
            db.flush()
            row.analysis = validated.for_note(row.content, row.id, 1)
            notes_ai.upsert_note(user_id, row.id, 1, row.analysis, vectors)
            neo4j.replace_note(user_id, row.id, row.analysis)
            mapping[row.id] = note["id"]
    return mapping


def restore_isolated(accounts):
    mapping = restore(accounts[0][0], NOTES)
    restore(accounts[1][0], ALL[-1:])
    return mapping


def publish_local():
    from .account import BASE, login
    from backend.database import engine, SessionLocal
    from backend.models import User
    from ai import neo4j, notes_ai

    local = {"localhost", "127.0.0.1"}
    graph = urlsplit(neo4j.normalize_uri(os.getenv("NEO4J_URI")))
    if (engine.url.host not in local or engine.url.database != "pfa_db"
            or engine.url.port not in (None, 5432) or engine.url.query
            or graph.hostname not in local or graph.port != 7687):
        raise RuntimeError("Expected the local app stack")
    session = login()
    uid = session["user_id"]
    with SessionLocal() as db:
        db.query(User).filter_by(id=uid, email="yasmine.benchmark@example.com",
                                 username="Yasmine (Benchmark)").one()
    ready = [note for note in NOTES if (CACHE / (note["id"]+".json")).exists()
             and json.loads((CACHE / (note["id"]+".json")).read_text())["status"] == "completed"]
    mapping = restore(uid, ready)
    with httpx.Client(base_url=BASE, trust_env=False, timeout=30,
                      headers={"Authorization": "Bearer " + session["access_token"]}) as client:
        notes = client.get("/notes").raise_for_status().json()
        graph = client.get("/graph").raise_for_status().json()
    visible = {n["id"]: n for n in notes if n["id"] in mapping}
    indexed = {n["noteId"] for n in graph["nodes"] if "noteId" in n}
    if visible.keys() != mapping.keys() or not indexed.issuperset(mapping):
        raise RuntimeError("Some benchmark notes are missing from the local app")
    expected = {a["id"] for n in visible.values() for a in n["aiResult"]["atoms"]}
    if expected and set(notes_ai.collection(uid).get(ids=sorted(expected), include=[])["ids"]) != expected:
        raise RuntimeError("Missing local vectors")
    print("Verified in Yasmine's local account:", len(visible), "notes,",
          len(expected), "vectors and", len(graph["links"]), "graph links")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--publish-local", action="store_true", required=True)
    parser.parse_args()
    publish_local()
