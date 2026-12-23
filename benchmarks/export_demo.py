"""Build the public demo snapshot from existing runs. No credentials or live calls."""
import hashlib
import json
from pathlib import Path

from .graph_cases import CASES

ROOT = Path(__file__).parent
DATA = ROOT / "dataset"
RESULTS = ROOT / "results"
OUTPUT = ROOT.parent / "sb-v3/src/demo/benchmark.json"


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def pick(record, *keys):
    return {key: record[key] for key in keys}


def dataset_digest():
    digest = hashlib.sha256()
    for path in sorted(DATA.glob("*.json")):
        digest.update(path.name.encode())
        digest.update(path.read_bytes())
    return digest.hexdigest()


def graded(folder, split, questions, metrics):
    report = read(folder / f"{split}-report.json")
    cases = []
    if report["judged"] != len(questions) or report["expected"] != len(questions):
        raise ValueError(f"Incomplete {split} report")
    for q in questions:
        row = read(folder / split / f"{q['id']}.json")
        if row["id"] != q["id"] or row["scores"]["isolation_violation"] or "verdict" not in row:
            raise ValueError(f"Invalid result for {q['id']}")
        cases.append({
            **pick(q, "id", "question", "reference_answer", "expected_status"),
            **pick(row, "answer", "status", "seconds"),
            "sources": [pick(source, "id", "evidence") for source in row["sources"]],
            "scores": {k: row["scores"][k] for k in metrics if k in row["scores"]},
        })
    return dict(version=folder.name, latency=report["seconds"]["latency"],
                scores=pick(report["scores"], *metrics), cases=cases)


def snapshot():
    v3, v2 = RESULTS / "yasmine-v3", RESULTS / "yasmine-v2"
    config = read(v3 / "configuration.json")
    previous = read(v2 / "configuration.json")
    settings = ("answer", "judge", "embedding", "reranker", "vector_k", "graph_k", "rerank_k")
    if (config["dataset"] != dataset_digest() or previous["dataset"] != config["dataset"]
            or pick(config, *settings) != pick(previous, *settings)):
        raise ValueError("Check dataset and model settings before publishing")
    questions = read(DATA / "questions.json")
    calibration = [q for q in questions if q["split"] == "calibration"]
    test = [q for q in questions if q["split"] == "test"]
    natural = read(v3 / "natural-graph.json")
    if not (natural["processed"] == natural["target"] == len(natural["rows"]) == len(test)):
        raise ValueError("Incomplete retrieval report")
    ingestion = read(v3 / "calibration-report.json")["ingestion"]
    # Preserve original probe order. Held-out question text and labels stay private.
    metrics = ("recall_at_10", "complete_evidence", "graph_helped_after_rank")
    rows = [{key: row["scores"].get(key) for key in metrics} for row in natural["rows"]]
    return dict(
        models=pick(config, *settings),
        indexing=pick(ingestion, "completed", "target", "atoms", "retries"),
        retrieval=dict(version=v3.name, scores=pick(natural["scores"], *metrics), cases=rows),
        calibration=graded(v3, "calibration", calibration, (
            "correctness", "groundedness", "citation_validity", "citation_coverage",
            "correct_abstention", "false_abstention")),
        graph=graded(v2, "graph", CASES, ("graph_recovered", "graph_pass", "citation_validity")),
    )


if __name__ == "__main__":
    data = snapshot()
    OUTPUT.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
