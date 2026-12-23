"""Report one split offline. Missing judgments never become passing scores."""
import argparse
from collections import defaultdict
import csv
import json
import math
from statistics import mean, median

from .evaluators.ingestion import GOLD
from .graph_cases import CASES
from .report import RATES
from .review import human_scores, review_path
from .stack import CACHE, NOTES, OUT, QUESTIONS, write

MINIMUM = dict(ingestion_success=.99, recall_at_10=.90, complete_evidence=.80,
               correctness=.85, groundedness=.95, citation_validity=1, correct_abstention=.95)
MAXIMUM = dict(unsupported_answer=.05, isolation_violation=0, critical_failure=0,
               latency_p50=6, latency_p95=12)


def charges(events):
    costs = defaultdict(float)
    missing = 0
    for e in events:
        if "cost" in e:
            costs["reported_usd"] += float(e["cost"])
        elif e["model"] in RATES and "total_tokens" in e:
            costs["estimated_usd"] += RATES[e["model"]] * e["total_tokens"] / 1e6
        else:
            missing += 1
    return dict(calls=len(events), total_tokens=sum(e.get("total_tokens", 0) for e in events),
                unpriced_calls=missing, **{k: round(v, 8) for k, v in costs.items()})


def percentiles(values):
    if not values:
        return {}
    return dict(p50=round(median(values), 4), p95=round(sorted(values)[math.ceil(.95*len(values))-1], 4))


def aggregate(rows):
    samples = defaultdict(list)
    for r in rows:
        for key, value in r.get("scores", {}).items():
            samples[key].append(value)
    return {k: dict(mean=mean(v), n=len(v), total=sum(v)) for k, v in samples.items()}


def ingestion_metrics(notes):
    finished = [r for r in notes if r["status"] == "completed"]
    atoms = [(a, r["content"]) for r in finished for a in r["analysis"]["atoms"]]
    conflicts = defaultdict(set)
    for a, _ in atoms:
        for e in a["entities"]:
            conflicts[e["key"]].add(e["type"])
    return dict(processed=len(notes), completed=len(finished), target=len(NOTES),
                retries=sum(r["attempts"]-1 for r in notes),
                failed=[r["id"] for r in notes if r["status"] != "completed"],
                atoms=len(atoms), entities=sum(map(len, conflicts.values())),
                relationships=sum(len(a["relationships"]) for a, _ in atoms),
                conflicting_entity_types=sorted(k for k, v in conflicts.items() if len(v)>1),
                invalid_quotes=sum(not a["evidence"] or a["evidence"] not in text for a, text in atoms),
                vectors=sum(len(r["vectors"]) for r in finished),
                seconds=percentiles([r["seconds"] for r in notes]))


def agreement(split, rows):
    if split == "graph":
        return {"status": "diagnostic only"}
    if not review_path(split).exists():
        return {"status": "pending"}
    try:
        human = human_scores(split)
    except ValueError:
        return {"status": "incomplete"}
    diffs = []
    for row in rows:
        key = row["id"]
        if key not in human:
            continue
        s = row["scores"]
        if split == "extraction":
            critical = s["atom_grounding"] < 1 or s.get("qualification_preserved") == 0
            passed = min(s.values()) >= .75 and not critical
        else:
            critical = bool(s["critical_failure"] or s["unsupported_answer"] or s["isolation_violation"])
            passed = s["weighted_quality"] >= .85 and not critical
        if human[key] != (int(passed), int(critical)):
            diffs.append(key)
    return dict(status="reviewed", n=len(human), disagreements=diffs, agreement=1-len(diffs)/len(human))


def load(folder, items):
    directory = CACHE if folder == "ingestion" else OUT / folder
    return [json.loads(path.read_text()) for item in items
            if (path := directory/(item["id"]+".json")).exists()]


def summarize(split, questions, rows, notes, extractions):
    groups = {q["id"]: q for q in questions}
    summary = aggregate(rows)
    timing = defaultdict(list)
    for r in rows:
        for span in r["spans"]:
            timing[span["name"]].append(span["seconds"])
        timing["latency"].append(r["seconds"])
    stages = {k: percentiles(v) for k, v in timing.items()}
    ingestion = ingestion_metrics(notes)
    values = {k: v["mean"] for k, v in summary.items()}
    if notes:
        values["ingestion_success"] = ingestion["completed"]/len(notes)
    for k, value in stages.get("latency", {}).items():
        values["latency_"+k] = value
    targets = {}
    for k, target in {**MINIMUM, **MAXIMUM}.items():
        v = values.get(k)
        ok = None if v is None else (v >= target if k in MINIMUM else v <= target)
        targets[k] = dict(observed=v, target=target, passed=ok)
    attempts = [a for r in rows for a in [*r.get("previous_attempts", []), r]]
    errors = {r["id"]: r.get("error") or r.get("judge_error") for r in rows+extractions if "verdict" not in r}
    return dict(split=split, expected=len(questions), answered=len(rows), judged=sum("verdict" in r for r in rows),
                errors=errors, retries=len(attempts)-len(rows), ingestion=ingestion,
                extraction=aggregate(extractions), extraction_judged=len(extractions)-sum("verdict" not in r for r in extractions),
                scores=summary, seconds=stages, targets=targets,
                review={s: agreement(s, rs) for s, rs in ((split, rows), ("extraction", extractions))},
                flags={r["id"]: [k for k in ("critical_failure", "isolation_violation", "unsupported_answer")
                                if r["scores"].get(k)] for r in rows
                       if any(r["scores"].get(k) for k in ("critical_failure", "isolation_violation", "unsupported_answer"))},
                cost=dict(ingestion=charges([e for n in notes for e in n["usage"]]),
                          chat=charges([e for r in attempts for e in r["usage"]]),
                          judge=charges([e for r in rows+extractions for e in r.get("judge_usage", [])])),
                slices={field: {v: aggregate([r for r in rows if groups[r["id"]][field] == v])
                                for v in sorted({q[field] for q in questions})} for field in ("category", "difficulty")})


def render(report):
    s = report
    notes = s["ingestion"]
    lines = [f"# Yasmine • {s['split']}", "",
             f"{notes['completed']} of {notes['target']} notes indexed, {notes['atoms']} atoms, "
             f"{notes['invalid_quotes']} invalid evidence excerpts, {notes['retries']} retries.",
             f"{s['extraction_judged']} of {len(GOLD)} extraction samples scored. "
             f"{s['judged']} of {s['expected']} questions scored.",
             "", "## Provisional targets", "",
             "Only observed cases contribute. Missing or partial results cannot certify a pass.", "",
             "| Metric | Observed | Goal | Within target |", "|---|---:|---:|---|"]
    for k, v in s["targets"].items():
        fmt = ".2f" if k.startswith("latency") else ".1%"
        observed = "—" if v["observed"] is None else format(v["observed"], fmt)
        goal = ("≥ " if k in MINIMUM else "≤ ") + format(v["target"], fmt)
        result = {None:"—", True:"Yes", False:"No"}[v["passed"]]
        lines.append(f"| {k} | {observed} | {goal} | {result} |")
    for group in ("scores", "extraction"):
        lines += ["", f"## {group.title()}", "", "| Metric | Mean | Cases |", "|---|---:|---:|"]
        for k, v in sorted(s[group].items()):
            lines.append(f"| {k} | {v['mean']:.2%} | {v['n']} |")
    for key in ("seconds", "cost", "errors", "flags", "review"):
        lines += ["", "## "+key.title(), "", "```json", json.dumps(s[key], indent=2), "```"]
    return "\n".join(lines)+"\n"


def report(split):
    questions = [q for q in QUESTIONS + CASES if q["split"] == split]
    rows = load(split, questions)
    results = summarize(split, questions, rows, load("ingestion", NOTES), load("extraction", GOLD))
    write(OUT/f"{split}-report.json", results)
    path = OUT/f"{split}-report.md"
    path.write_text(render(results))
    index = {q["id"]: q for q in questions}
    with (OUT/f"{split}-scores.csv").open("w", newline="") as f:
        fields = ["id", "category", "difficulty", "expected_status", "status", "seconds", *sorted(results["scores"])]
        writer = csv.DictWriter(f, fieldnames=fields)
        writer.writeheader()
        for r in rows:
            writer.writerow({k: index[r["id"]].get(k, r.get(k)) for k in fields[:6]} | r["scores"])
    print(path)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("split", choices=("calibration", "graph", "test"))
    report(parser.parse_args().split)
