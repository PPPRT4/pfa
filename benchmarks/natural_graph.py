"""Measure incremental graph evidence without generating or judging held-out answers."""
import argparse
import json
from unittest.mock import patch

from .evaluators.retrieval import retrieval_scores
from .restore import restore_isolated
from .review import check_configuration
from .stack import OUT, QUESTIONS, isolated, usage, write
from .summary import aggregate, charges


def probe(user, mapping, question):
    from ai import neo4j, notes_ai
    from backend.retrieval import retrieve

    graph = []
    expand = neo4j.expand

    def record(*args, **kwargs):
        ids = expand(*args, **kwargs)
        graph.extend(mapping[int(key.split(":")[0])] for key in ids)
        return ids

    events = []
    with usage(events), patch.object(neo4j, "expand", record):
        docs = retrieve(user, [question["question"]])
        ranked = notes_ai.rerank(question["question"], docs, strict=True)
    row = dict(graph=graph, candidates=[mapping[d["id"]] for d in docs],
               ranked=[mapping[d["id"]] for d in ranked],
               vector=[mapping[d["id"]] for d in docs if any(
                   m["distance"] is not None for m in d["matches"])])
    return dict(scores=retrieval_scores(question, row), usage=events)


def run():
    check_configuration("retrieval")
    questions = [q for q in QUESTIONS if q["split"] == "test"]
    path = OUT / "natural-graph.json"
    rows = json.loads(path.read_text())["rows"] if path.exists() else []
    if len(rows) == len(questions):
        return
    with isolated() as (_, accounts):
        mapping = restore_isolated(accounts)
        for q in questions[len(rows):]:
            rows.append(probe(accounts[0][0], mapping, q))
            write(path, dict(processed=len(rows), target=len(questions), scores=aggregate(rows),
                             cost=charges([e for r in rows for e in r["usage"]]), rows=rows))
            if len(rows) % 10 == 0:
                print(len(rows), "retrievals", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--live", action="store_true", required=True)
    parser.parse_args()
    run()
