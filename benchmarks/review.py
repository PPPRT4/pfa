"""Generate blinded human review sheets and bind the held-out run to calibration."""
import argparse
import csv
import hashlib
import json
import random

from ai import providers
from .evaluators.ingestion import GOLD
from .evaluators.judge import judge_model
from .measure import ORIGINALS
from .stack import DATA, OUT, QUESTIONS, ROOT, write

CALIBRATION = [q for q in QUESTIONS if q["split"] == "calibration"]
AUDIT = random.Random(2025).sample([q for q in QUESTIONS if q["split"] == "test"], 10)
SAMPLES = dict(extraction=GOLD, calibration=CALIBRATION, test=AUDIT)


def digest(paths):
    h = hashlib.sha256()
    for path in sorted(paths):
        h.update(path.name.encode())
        h.update(path.read_bytes())
    return h.hexdigest()


def configuration():
    return dict(
        judge=judge_model(), answer=providers.setting("WIRO_MODEL"),
        embedding=providers.setting("VOYAGE_MODEL"), reranker=providers.setting("VOYAGE_RERANK_MODEL"),
        vector_k=providers.VECTOR_TOP_K, graph_k=providers.GRAPH_TOP_K,
        rerank_k=providers.RERANK_TOP_K, sources=providers.ANSWER_MAX_SOURCES,
        dataset=digest(DATA.glob("*.json")),
        rubric=digest((ROOT/"evaluators").glob("*.py")),
        pipeline=digest([ROOT.parent / name for name in (
            "Langgraph_agent/langgraph_agent.py", "backend/retrieval.py", "backend/ingestion.py",
            "backend/routes/notes_routes.py", "ai/note_analyzer.py", "ai/memory.py", "ai/providers.py", "ai/notes_ai.py", "ai/neo4j.py")]))


def review_path(split):
    return OUT / f"{split}-review.csv"


def review_row(split, item):
    key = item["id"]
    if split == "extraction":
        original = ORIGINALS[key]
        expected = "\n".join(f"{k.title()} — {', '.join(v) if isinstance(v, list) else v}"
                             for k, v in item.items() if v and k != "id")
        result = json.loads((OUT/"ingestion"/f"{key}.json").read_text())["analysis"]
        blocks = []
        for atom in result["atoms"]:
            entities = ", ".join(e["name"] for e in atom["entities"])
            relations = ", ".join(f"{r['source']} {r['type']} {r['target']}" for r in atom["relationships"])
            blocks.append(f"{atom['text']}\n“{atom['evidence']}”\n{entities}\n{relations}".strip())
        response = "\n\n".join(blocks)
    else:
        row = json.loads((OUT/split/f"{key}.json").read_text())
        original = item["question"] + "\n" + "\n".join(
            f"{i} {ORIGINALS[i]}" for i in dict.fromkeys(
                [n for group in item["required_source_groups"] for n in group] + row["ranked"])
            if i != "message")
        expected = f"{item['expected_status']} | {item['reference_answer']}"
        if item["forbidden_claims"]:
            expected += "\nAvoid " + ", ".join(item["forbidden_claims"])
        cited = "\n".join(f"{s['id']} — {s['evidence']}" for s in row["sources"])
        response = f"{row['status']} | {row['answer']}\n\n{cited}"
    return dict(id=key, original=original, expected=expected, actual=response,
                human_pass="", critical_failure="", comments="")


def prepare(split):
    path = review_path(split)
    rows = [review_row(split, item) for item in SAMPLES[split]]
    with path.open("x", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=rows[0])
        writer.writeheader()
        writer.writerows(rows)
    print("Fill the two human columns with 0 or 1 in", path)


def human_scores(split):
    path = review_path(split)
    with path.open(newline="", encoding="utf-8-sig") as f:
        rows = list(csv.DictReader(f))
    if sorted(r["id"] for r in rows) != sorted(q["id"] for q in SAMPLES[split]):
        raise ValueError("Check review IDs")
    scores = {}
    for r in rows:
        if any(r[k] not in ("0", "1") for k in ("human_pass", "critical_failure")):
            raise ValueError(f"Missing human assessment for {r['id']}")
        scores[r["id"]] = (int(r["human_pass"]), int(r["critical_failure"]))
    return scores


def reviewed():
    paths = []
    for split in ("calibration", "extraction"):
        human_scores(split)
        paths.append(review_path(split))
        for item in SAMPLES[split]:
            path = OUT/split/(item["id"]+".json")
            if "verdict" not in json.loads(path.read_text()):
                raise ValueError("Finish scoring before freezing")
            paths.append(path)
    return digest(paths)


def check_configuration(split):
    config = configuration()
    path = OUT / "configuration.json"
    if path.exists():
        if json.loads(path.read_text()) != config:
            raise RuntimeError("Run inputs changed. Archive the old results before starting a new run.")
    elif split != "test":
        write(path, config)
    if split == "test":
        freeze = OUT / "freeze.json"
        if not freeze.exists() or json.loads(freeze.read_text()) != dict(config=config, review=reviewed()):
            raise RuntimeError("Complete and freeze human calibration first.")


def freeze():
    check_configuration("calibration")
    path = OUT / "freeze.json"
    if path.exists():
        raise FileExistsError("Already frozen")
    write(path, dict(config=configuration(), review=reviewed()))
    print("Calibration frozen.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=(*SAMPLES, "freeze"))
    action = parser.parse_args().action
    freeze() if action == "freeze" else prepare(action)
