"""Run in a fresh process with disposable data and live AI providers."""
import argparse
import json
import os
import secrets
import time
from contextlib import ExitStack
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

import httpx
from ai.providers import http

from .cases import CASES, FACTS, analysis

PROFILES = {"small": (15, 5, 5), "balanced": (50, 30, 10), "large": (100, 50, 15)}
POST = http.post


def metered_post(usage):
    """Measure provider responses without storing credentials, headers or requests."""
    def post(url, **kwargs):
        response = POST(url, **kwargs)
        if response.is_success:
            counters = response.json().get("usage") or {}
            kind = url.rsplit("/", 1)[-1]
            usage[kind] = {k: counters[k] for k in ("total_tokens", "cost") if k in counters}
        return response
    return post


def prepare(stack):
    from backend.scripts.check_ingestion import start, wait_for

    pg = start(stack, "postgres:15", 5432, "-e", "POSTGRES_PASSWORD=testlocal")
    neo = start(stack, "neo4j:5.26-community", 7687, "-e", "NEO4J_AUTH=neo4j/testlocal")
    os.environ.update(DATABASE_URL=f"postgresql://postgres:testlocal@127.0.0.1:{pg}/postgres",
                      SECRET_KEY=secrets.token_urlsafe(48), NEO4J_USERNAME="neo4j",
                      NEO4J_PASSWORD="testlocal", NEO4J_URI=f"bolt://127.0.0.1:{neo}")
    import chromadb
    from backend.database import Base, SessionLocal, engine
    from backend.models import Note, User
    from ai import neo4j, notes_ai, providers

    if str(engine.url.port) != pg or engine.url.host != "127.0.0.1" or neo4j.get_driver.cache_info().currsize:
        raise RuntimeError("Run the benchmark in a fresh process")
    db = chromadb.EphemeralClient()
    stack.enter_context(patch.object(notes_ai, "client", new=lambda: db))
    wait_for(lambda: engine.connect().close())
    Base.metadata.create_all(engine)
    wait_for(neo4j.get_driver().verify_connectivity)
    stack.callback(neo4j.get_driver().close)
    stack.callback(engine.dispose)
    setup = {}
    models = {key: providers.setting(key) for key in ("VOYAGE_MODEL", "VOYAGE_RERANK_MODEL", "WIRO_MODEL")}
    with patch.object(http, "post", new=metered_post(setup)):
        vectors = notes_ai.embed([record[0] for record in FACTS.values()], "document")
    with SessionLocal.begin() as sql:
        sql.add(User(id=1, username="Test", email="synthetic@example.com", hashed_password="disabled"))
        sql.flush()
        for (nid, record), vector in zip(FACTS.items(), vectors):
            payload = analysis(nid, record)
            sql.add(Note(id=nid, user_id=1, title=payload["title"], content=record[0],
                         analysis=payload, revision=1, processing_status="completed"))
            notes_ai.upsert_note(1, nid, 1, payload, [vector])
            neo4j.replace_note(1, nid, payload)
    return {"models": models, "setup_usage": setup}


def measure(case, profile, retrieval_only):
    from backend import retrieval
    from ai import notes_ai
    from Langgraph_agent import langgraph_agent as agent

    vector, graph, k = PROFILES[profile]
    row = dict(case=case.name, profile=profile, usage={})
    start = time.perf_counter()
    with patch.object(http, "post", new=metered_post(row["usage"])):
        stage = "retrieve"
        try:
            docs = retrieval.retrieve(1, [case.question], vector_limit=vector, graph_limit=graph)
            retrieved = time.perf_counter()
            row["retrieve_s"] = round(retrieved - start, 4)
            row["candidates"] = [d["id"] for d in docs]
            row["vector_ids"] = [d["id"] for d in docs if any(
                m["distance"] is not None for m in d["matches"])]
            stage = "rerank"
            ranked = notes_ai.rerank(case.question, docs, limit=k, strict=True)
            reranked = time.perf_counter()
            row["rerank_s"] = round(reranked - retrieved, 4)
            row["ranked"] = [d["id"] for d in ranked]
            if not retrieval_only:
                stage = "answer"
                selection = agent.select_evidence({"query": case.question, "docs": ranked})
                row.update(agent.validate(selection))
                row["answer_s"] = round(time.perf_counter() - reranked, 4)
        except Exception as exc:
            row["error"] = f"{stage}: {type(exc).__name__}"
            if isinstance(exc, httpx.HTTPStatusError):
                row["error"] += f" {exc.response.status_code}"
        row["total_s"] = round(time.perf_counter() - start, 4)
    return row


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--live", action="store_true", help="Allow billable Voyage and Wiro calls")
    parser.add_argument("--retrieval-only", action="store_true", help="Skip Wiro answers")
    parser.add_argument("--profiles", nargs="+", choices=PROFILES, default=list(PROFILES))
    parser.add_argument("--limit", type=int, default=len(CASES), choices=range(1, len(CASES)+1))
    parser.add_argument("--out", type=Path, default=Path("benchmarks/results/latest.json"))
    args = parser.parse_args()
    if not args.live:
        parser.error("Pass --live to use the configured providers with synthetic data.")
    os.environ.update(LANGCHAIN_TRACING_V2="false", LANGSMITH_TRACING="false", ANONYMIZED_TELEMETRY="false")
    profiles = list(dict.fromkeys(args.profiles))
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with ExitStack() as stack:
        run = prepare(stack)
        run.update(started=datetime.now(timezone.utc).isoformat(), notes=len(FACTS),
                   profiles={p: PROFILES[p] for p in profiles}, retrieval_only=args.retrieval_only, rows=[])
        print("Synthetic notes ready.", flush=True)
        for i, case in enumerate(CASES[:args.limit]):
            offset = i % len(profiles)
            for profile in profiles[offset:] + profiles[:offset]:
                row = measure(case, profile, args.retrieval_only)
                run["rows"].append(row)
                args.out.write_text(json.dumps(run, ensure_ascii=False, indent=2)+"\n", encoding="utf-8")
                print(len(run["rows"]), case.name, profile, row.get("error") or row.get("status", "ranked"),
                      row["total_s"], flush=True)
                if len(run["rows"]) >= 3 and all("error" in r for r in run["rows"][-3:]):
                    raise SystemExit("Three consecutive errors. Inspect the partial output.")
    print("Saved", args.out)
    if any("error" in row for row in run["rows"]):
        raise SystemExit("Incomplete run. See errors in the report.")


if __name__ == "__main__":
    main()
