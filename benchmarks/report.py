"""Score a saved run locally against fixed source labels, without an LLM judge."""
import argparse
import json
import math
from pathlib import Path
from statistics import mean, median

from .cases import CASES, FACTS

BY_NAME = {case.name: case for case in CASES}
# USD per million tokens, before any free tier. https://docs.voyageai.com/docs/pricing
RATES = {"voyage-4": 0.06, "rerank-3-lite": 0.02}


def retrieval_scores(row):
    case = BY_NAME[row["case"]]
    gold = set(case.sources) - {"message"}
    if not gold:
        return {}

    def recall(ids):
        return len(gold.intersection(ids)) / len(gold)

    top = row["ranked"]
    return {
        "vector": recall(row["vector_ids"]),
        "candidate": recall(row["candidates"]),
        "before": recall(row["candidates"][:len(top)]),
        "after": recall(top),
        "all_found": gold.issubset(top),
        "rr5": next((1/i for i, nid in enumerate(top[:5], 1) if nid in gold), 0),
    }


def answer_scores(row):
    case = BY_NAME[row["case"]]
    expected = set(case.sources) if case.status != "insufficient" else set()
    cited = set()
    valid = True
    for source in row["sources"]:
        if source["type"] == "message":
            key, original = "message", case.question.partition(".")[0] + "."
        else:
            key = source["noteId"]
            original = FACTS.get(key, ("",))[0]
            valid &= key in row["ranked"]
        # Fixtures are one statement each. A real citation cannot rescue an omitted fact.
        valid &= bool(original) and source["evidence"] == original and original in row["answer"]
        cited.add(key)
    status_ok = row["status"] == case.status
    gifts = [line.removeprefix("Gift idea — ") for line in row["answer"].splitlines()
             if line.startswith("Gift idea — ")]
    gift_ok = gifts == ([case.gift] if case.gift else [])
    wrong_source = not valid or not cited.issubset(expected)
    unsupported = row["status"] != "insufficient" and (
        wrong_source or not cited or (gifts and not gift_ok) or
        (case.status == "partial" and row["status"] == "supported"))
    return {"status_ok": status_ok,
            "pass": status_ok and gift_ok and valid and cited == expected,
            "unsupported": unsupported,
            "abstain": status_ok if case.status == "insufficient" else None}


def cost(row, models):
    usage = row["usage"]
    total = 0
    for stage, key in (("embeddings", "VOYAGE_MODEL"), ("rerank", "VOYAGE_RERANK_MODEL")):
        if stage not in usage:
            continue
        rate = RATES.get(models[key])
        tokens = usage[stage].get("total_tokens")
        if rate is None or tokens is None:
            return None
        total += tokens * rate / 1_000_000
    if "completions" in usage:
        billed = usage["completions"].get("cost")
        if billed is None:
            return None
        total += float(billed)
    return total


def summarize(rows, models):
    ok = [row for row in rows if "error" not in row]
    scores = [retrieval_scores(r) for r in ok]
    scores = [s for s in scores if s]
    answers = [answer_scores(r) for r in ok if "status" in r]
    times = sorted(r["total_s"] for r in ok)
    costs = [cost(r, models) for r in ok]
    stats = {"runs": len(rows), "errors": len(rows) - len(ok), "retrieval_cases": len(scores)}
    if not ok:
        return stats
    if scores:
        stats.update({key: mean(s[key] for s in scores) for key in scores[0]})
    if answers:
        stats.update({key: sum(s[key] for s in answers) for key in ("pass", "unsupported", "status_ok")})
        stats["abstain"] = sum(s["abstain"] is True for s in answers)
        stats["absent"] = sum(s["abstain"] is not None for s in answers)
    for stage in ("retrieve_s", "rerank_s", "answer_s"):
        if stage in ok[0]:
            stats[stage] = median(r[stage] for r in ok)
    stats.update(p50=median(times), p95=times[math.ceil(.95 * len(times))-1],
                 usd=sum(costs) if None not in costs else None)
    return stats


def render(run):
    profiles = list(run["profiles"])
    groups = {p: [r for r in run["rows"] if r["profile"] == p] for p in profiles}
    lines = ["# Ask Notes benchmark", "",
             f"Started {run['started']} · {run['notes']} synthetic notes · " +
             ", ".join(run["models"].values()), "",
             "| Profile | Vector / graph / kept | Requests | Errors | p50 | p95 | Est. USD |",
             "|---|---|---:|---:|---:|---:|---:|"]
    stats = {p: summarize(rows, run["models"]) for p, rows in groups.items()}
    for p, s in stats.items():
        limits = " / ".join(map(str, run["profiles"][p]))
        timing = f"{s['p50']:.2f}s | {s['p95']:.2f}s" if "p50" in s else "— | —"
        price = f"{s['usd']:.5f}" if s.get("usd") is not None else "—"
        lines.append(f"| {p} | {limits} | {s['runs']} | {s['errors']} | {timing} | {price} |")
    lines.extend(["", "## Retrieval", "",
                  "| Profile | Cases | Vector recall | Pooled recall | Before rerank @K | After rerank @K | All sources @K | MRR@5 |",
                  "|---|---:|---:|---:|---:|---:|---:|---:|"])
    for p, s in stats.items():
        if s["retrieval_cases"]:
            lines.append(f"| {p} | {s['retrieval_cases']} | {s['vector']:.1%} | {s['candidate']:.1%} | "
                         f"{s['before']:.1%} | {s['after']:.1%} | {s['all_found']:.1%} | {s['rr5']:.3f} |")
    lines.extend(["", "## Median stage time", "",
                  "| Profile | Retrieval | Rerank | Answer |", "|---|---:|---:|---:|"])
    for p, s in stats.items():
        if "p50" in s:
            answer = f"{s['answer_s']:.2f}s" if "answer_s" in s else "—"
            lines.append(f"| {p} | {s['retrieve_s']:.2f}s | {s['rerank_s']:.2f}s | {answer} |")
    if not run["retrieval_only"]:
        lines.extend(["", "## Grounding", "",
                      "| Profile | Correct status | Strict passes | Correct abstentions | Unsupported flags |",
                      "|---|---:|---:|---:|---:|"])
        for p, s in stats.items():
            if "pass" in s:
                n = s["runs"] - s["errors"]
                lines.append(f"| {p} | {s['status_ok']}/{n} | {s['pass']}/{n} | "
                             f"{s['abstain']}/{s['absent']} | {s['unsupported']}/{n} |")
    lines.extend(["", "## Cases to inspect", ""])
    issues = []
    for row in run["rows"]:
        label = f"- {row['profile']} / {row['case']}"
        if "error" in row:
            issues.append(f"{label} — {row['error']}")
        elif "status" in row and not answer_scores(row)["pass"]:
            case = BY_NAME[row["case"]]
            cited = [s.get("noteId", "message") for s in row["sources"]]
            issues.append(f"{label} — expected {case.status}, got {row['status']}. "
                          f"Cited {cited}. Gold evidence {list(case.sources)}.")
        elif retrieval_scores(row).get("all_found") is False:
            issues.append(f"{label} — ranked list missed required evidence.")
    lines.extend(issues or ["No failures recorded."])
    lines.extend(["", "See [method and limitations](README.md) for metric definitions, pricing and exclusions."])
    return "\n".join(lines)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run", type=Path)
    args = parser.parse_args()
    print(render(json.loads(args.run.read_text(encoding="utf-8"))))
