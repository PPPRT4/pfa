"""Use the application's HTTP capture and real SQL-backed worker on synthetic data."""
import argparse
from datetime import datetime
import json
import time
import uuid

from .stack import CANARY, NOTES, OUT, authenticated_post, isolated, usage, write

CACHE = OUT / "ingestion"
ALL = NOTES + [dict(id="control", content=CANARY, date="2025-01-01")]


def capture(client, account, note):
    from backend.database import SessionLocal
    from backend.models import Note
    from backend.ingestion import process_next
    from ai import notes_ai

    uid = account[0]
    key = str(uuid.uuid5(uuid.NAMESPACE_URL, "yasmine-v1/" + note["id"]))
    start = time.monotonic()
    response = authenticated_post(client, account, "/add-note", dict(content=note["content"], request_id=key))
    nid = response.raise_for_status().json()["data"]["id"]
    with SessionLocal.begin() as db:
        row = db.get(Note, nid)
        row.created_at = datetime.fromisoformat(note["date"] + "T12:00:00+01:00")
    record = dict(**note, sql_id=nid, usage=[])
    with usage(record["usage"]):
        while True:
            worked = process_next()
            with SessionLocal() as db:
                row = db.get(Note, nid)
                if row.processing_status in ("completed", "failed"):
                    record.update(status=row.processing_status, attempts=row.attempts, analysis=row.analysis)
                    break
            if not worked:
                time.sleep(1)
    record["seconds"] = round(time.monotonic()-start, 4)
    if record["status"] == "completed":
        ids = [a["id"] for a in record["analysis"]["atoms"]]
        vectors = notes_ai.collection(uid).get(ids=ids, include=["embeddings"])
        by_id = dict(zip(vectors["ids"], vectors["embeddings"]))
        record["vectors"] = [by_id[i].tolist() for i in ids]
    return record


def ingest(limit, retry):
    with isolated() as (client, accounts):
        for i, note in enumerate(ALL[:limit], 1):
            path = CACHE / (note["id"]+".json")
            if path.exists():
                prior = json.loads(path.read_text())
                if prior["content"] != note["content"]:
                    raise ValueError("Changed note. Use a new dataset version.")
                if not retry or prior["status"] == "completed":
                    continue
            result = capture(client, accounts[int(note["id"] == "control")], note)
            if path.exists():
                result["usage"] = prior["usage"] + result["usage"]
                result["seconds"] += prior["seconds"]
                result["attempts"] += prior["attempts"]
            write(path, result)
            print(i, note["id"], result["status"], result["seconds"], flush=True)
            if any(c.get("http") in (401, 402, 403) for c in result["usage"][-1:]):
                raise SystemExit("Check provider access before resuming")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--live", action="store_true", required=True)
    parser.add_argument("--limit", type=int, default=len(ALL))
    parser.add_argument("--retry-failed", action="store_true")
    args = parser.parse_args()
    ingest(args.limit, args.retry_failed)
