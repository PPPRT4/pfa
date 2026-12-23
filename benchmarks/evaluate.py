"""Run a single real configuration, persisting each answer before judging it."""
import argparse
import json

from .evaluators.ingestion import GOLD, judge_extraction
from .evaluators.judge import ANSWER, Answer, answer_scores, calibrate, judge, judge_model
from .graph_cases import CASES, graph_scores
from .measure import judge_input, measure
from .restore import checkpoint, restore_isolated
from .stack import NOTES, OUT, QUESTIONS, isolated, write


def score(path, row, grade):
    events = row.setdefault("judge_usage", [])
    try:
        result = grade(events)
        row.update(verdict=result["verdict"])
        row.setdefault("scores", {}).update(result["scores"])
        row.pop("judge_error", None)
    except Exception as exc:
        row["judge_error"] = type(exc).__name__
        write(path, row)
        raise
    write(path, row)
    print(row["id"], "scored", flush=True)


def extraction(limit):
    by_id = {n["id"]: n for n in NOTES}
    for gold in GOLD[:limit]:
        key = gold["id"]
        path = OUT / "extraction" / (key+".json")
        row = json.loads(path.read_text()) if path.exists() else dict(id=key)
        if "verdict" not in row:
            record = checkpoint(by_id[key])
            score(path, row, lambda events: judge_extraction(record, gold, events))


def evaluate(split, limit, retry):
    from .review import check_configuration
    judge_model()
    check_configuration(split)
    if split == "extraction":
        return extraction(limit)
    questions = [q for q in QUESTIONS + CASES if q["split"] == split][:limit]
    with isolated() as (client, accounts):
        mapping = restore_isolated(accounts)
        for q in questions:
            path = OUT / split / (q["id"]+".json")
            row = json.loads(path.read_text()) if path.exists() else {}
            if "verdict" in row:
                continue
            if not row or (retry and "error" in row and not row["scores"]["isolation_violation"]):
                result = measure(client, accounts[0], mapping, q)
                if row:
                    result["previous_attempts"] = [*row.pop("previous_attempts", []), row]
                row = result
                write(path, row)
            if row.get("error"):
                raise RuntimeError(f"{q['id']} {row['error']}. Inspect before retrying.")

            def grade(events):
                verdict = judge(judge_input(q, row), ANSWER, Answer, events)
                verdict = calibrate(verdict, q, row)
                scores = answer_scores(verdict, row["ranked"])
                if split == "graph":
                    scores.update(graph_scores(q["graph_target"], row, row["scores"] | scores))
                return dict(verdict=verdict.model_dump(), scores=scores)

            score(path, row, grade)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--live", action="store_true", required=True)
    parser.add_argument("--split", choices=("extraction", "calibration", "graph", "test"), required=True)
    parser.add_argument("--limit", type=int, choices=range(1, 101), metavar="N")
    parser.add_argument("--retry-failed", action="store_true")
    args = parser.parse_args()
    evaluate(args.split, args.limit, args.retry_failed)
