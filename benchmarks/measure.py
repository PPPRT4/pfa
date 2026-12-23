"""Observe the production chat graph inside the disposable benchmark only."""
from contextlib import ExitStack
from datetime import datetime, timezone
from functools import wraps
import json
import time
from unittest.mock import patch

from .evaluators.grounding import grounding_scores
from .evaluators.retrieval import retrieval_scores
from .stack import CANARY, NOTES, authenticated_post, usage

ORIGINALS = {n["id"]: n["content"] for n in NOTES}


def measure(client, account, mapping, question):
    from backend import retrieval
    from backend.routes import notes_routes
    from ai import notes_ai, neo4j
    from Langgraph_agent import langgraph_agent as agent

    row = dict(id=question["id"], usage=[], spans=[], vector=[], graph=[], candidates=[], ranked=[])
    foreign = False

    def note_key(nid):
        nonlocal foreign
        if nid not in mapping:
            foreign = True
            return "foreign"
        return mapping[nid]

    def observe(name, fn):
        @wraps(fn)
        def call(*args, **kwargs):
            start = time.perf_counter()
            try:
                result = fn(*args, **kwargs)
            finally:
                row["spans"].append(dict(name=name, offset=round(start-origin, 6),
                                         seconds=round(time.perf_counter()-start, 6)))
            if name == "vector" and question.get("graph_target"):
                # Drop all atoms of the withheld note before SQL hydration and graph expansion.
                result = {a: d for a, d in result.items()
                          if note_key(int(a.split(":")[0])) != question["graph_target"]}
            if name in ("vector", "graph"):
                row[name] = list(dict.fromkeys(note_key(int(a.split(":")[0])) for a in result))
            if name in ("retrieve", "rerank"):
                key = "candidates" if name == "retrieve" else "ranked"
                row[key] = [note_key(doc["id"]) for doc in result]
                if any(doc["content"] != ORIGINALS.get(k) or doc["revision"] != 1
                       for k, doc in zip(row[key], result)):
                    row["invalid_source"] = True
                    raise ValueError("Unexpected document in isolated collection")
            return result
        return call

    with ExitStack() as stack:
        for module, attr, name in (
            (notes_ai, "embed", "embed"), (notes_ai, "search_atoms", "vector"),
            (neo4j, "match_entities", "entities"), (neo4j, "expand", "graph"),
            (retrieval, "current_atoms", "sql"), (agent, "rerank", "rerank"),
            (agent, "select_evidence", "select"), (agent, "validate", "validate"),
        ):
            stack.enter_context(patch.object(module, attr, observe(name, getattr(module, attr))))
        # Compile once before timing so the production nodes use the observers.
        graph = agent.build_graph(lookup=observe("retrieve", retrieval.retrieve))
        stack.enter_context(patch.object(notes_routes, "graph_app", graph))
        stack.enter_context(usage(row["usage"]))
        row["started"] = datetime.now(timezone.utc).isoformat()
        origin = time.perf_counter()
        response = authenticated_post(client, account, "/chat", {"prompt": question["question"]})
        row["seconds"] = round(time.perf_counter() - origin, 6)
    row["http"] = response.status_code
    if response.is_success:
        data = response.json()
        for source in data["sources"]:
            source["id"] = "message" if source["type"] == "message" else note_key(source.pop("noteId"))
        row.update(data)
    else:
        row["error"] = f"Chat returned HTTP {response.status_code}"
    leak = foreign or row.get("invalid_source") or CANARY.split()[-1][:-1] in json.dumps(row)
    row["scores"] = dict(isolation_violation=int(bool(leak)), chat_success=int(response.is_success),
                         provider_error=int(any(e.get("http") != 200 for e in row["usage"])))
    if leak:
        row["error"] = "Unexpected source or control data"
        row.pop("answer", None)
        row.pop("sources", None)
    elif response.is_success:
        row["scores"].update(retrieval_scores(question, row))
        row["scores"].update(grounding_scores(question, row, ORIGINALS))
    return row


def judge_input(question, row):
    return dict(question=question["question"], expected_status=question["expected_status"],
                reference=question["reference_answer"], required_facts=question["required_facts"],
                forbidden_claims=question["forbidden_claims"],
                notes={key: ORIGINALS[key] for key in row["ranked"]},
                actual={key: row[key] for key in ("answer", "status", "sources")})
