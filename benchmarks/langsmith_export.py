"""Publish only the versioned synthetic examples, measured spans and evaluator feedback."""
import argparse
from contextlib import closing
from datetime import datetime, timedelta
import json
import os
import uuid

from langsmith import Client
from langsmith.run_trees import RunTree
from langsmith.schemas import ExampleCreate

from .review import check_configuration, configuration
from .report import RATES
from .graph_cases import CASES
from .stack import OUT, QUESTIONS, RUN_VERSION

EXAMPLES = QUESTIONS + CASES
DATASET = "second-brain-yasmine-v1"


def example(question):
    return ExampleCreate(inputs={"question": question["question"]}, split=question["split"],
                         metadata={k: question[k] for k in ("id", "category", "difficulty")},
                         reference_outputs={k: question[k] for k in (
                             "expected_status", "reference_answer", "required_facts",
                             "required_source_groups", "forbidden_claims")})


def dataset(client):
    if client.has_dataset(dataset_name=DATASET):
        ds = client.read_dataset(dataset_name=DATASET)
    else:
        ds = client.create_dataset(DATASET, description="Fictional English notebook. 20 calibration, 6 controlled graph and 80 held-out questions.")
    expected = {q["id"]: example(q) for q in EXAMPLES}

    def existing():
        index = {}
        for item in client.list_examples(dataset_id=ds.id):
            key = (item.metadata or {}).get("id")
            ref = expected.get(key)
            if (not ref or key in index or item.inputs != ref.inputs or item.outputs != ref.reference_outputs
                    or ref.split not in item.metadata.get("dataset_split", [])):
                raise ValueError("Unexpected dataset contents. Use a new version.")
            index[key] = item
        return index

    examples = existing()
    missing = [v for k, v in expected.items() if k not in examples]
    if missing:
        client.create_examples(dataset_id=ds.id, examples=missing)
        examples = existing()
    if len(examples) != len(EXAMPLES):
        raise RuntimeError("Incomplete upload. Rerun to resume.")
    print("Verified", len(examples), "examples in", DATASET)
    return ds, examples


def provider_usage(event):
    """LangSmith usage for one call. Never fold judge charges into chat latency or cost."""
    total = event.get("total_tokens")
    if total is None:
        return {}
    usage = {"total_tokens": total}
    if event["stage"] != "completions":
        usage.update(input_tokens=total, output_tokens=0)
    elif "prompt_tokens" in event and "completion_tokens" in event:
        usage.update(input_tokens=event["prompt_tokens"], output_tokens=event["completion_tokens"])
    if event.get("cost") is not None:
        usage["total_cost"] = float(event["cost"])
    elif event["model"] in RATES:
        usage["total_cost"] = total * RATES[event["model"]] / 1e6
    return usage


def trace(client, project, item, row):
    if row["scores"]["isolation_violation"] or "verdict" not in row:
        raise ValueError("Only completed, isolated answers can be exported")
    start = datetime.fromisoformat(row["started"])
    root = RunTree(id=uuid.uuid5(project.id, row["id"]), name="Notebook chat", ls_client=client,
                   project_name=project.name, reference_example_id=item.id, inputs=item.inputs,
                   outputs={k: row[k] for k in ("answer", "status", "sources", "ranked")},
                   start_time=start, end_time=start+timedelta(seconds=row["seconds"]),
                   extra={"metadata": dict(item.metadata, http=row["http"])})
    parents = {"vector": "retrieve", "entities": "retrieve", "graph": "retrieve",
               "sql": "retrieve", "embed": "vector"}
    calls = {e["stage"]: e for e in row.get("usage", []) if e.get("http") == 200}
    stages = {"embed": "embeddings", "rerank": "rerank", "select": "completions"}
    nodes = {}
    for i, span in enumerate(sorted(row["spans"], key=lambda s: s["offset"])):
        name = span["name"]
        parent = nodes.get(parents.get(name), root)
        t = start + timedelta(seconds=span["offset"])
        key = {"retrieve": "candidates", "rerank": "ranked"}.get(name, name)
        outputs = {"note_ids": row[key]} if key in ("candidates", "ranked", "vector", "graph") else {}
        event = calls.get(stages.get(name))
        metadata = {}
        if event:
            outputs["usage_metadata"] = provider_usage(event)
            metadata = dict(ls_model_name=event["model"], stage=event["stage"],
                            ls_provider="wiro" if name == "select" else "voyageai",
                            cost_estimated="cost" not in event and event["model"] in RATES)
        nodes[name] = parent.create_child(name, run_type="llm" if event else "chain",
                                          extra={"metadata": metadata}, run_id=uuid.uuid5(root.id, str(i)),
                                          inputs={}, outputs=outputs, start_time=t,
                                          end_time=t+timedelta(seconds=span["seconds"]))
    return root


def export(client, split):
    check_configuration(split)
    rows = [json.loads((OUT/split/(q["id"]+".json")).read_text())
            for q in EXAMPLES if q["split"] == split]
    for row in rows:
        models = {e["model"] for e in row["judge_usage"] if e.get("http") == 200}
        if models != {configuration()["judge"]} or "verdict" not in row:
            raise ValueError(f"Unverified judge for {row['id']}")
    ds, examples = dataset(client)
    name = f"second-brain-benchmark-{split}-{RUN_VERSION}"
    config = configuration()
    if client.has_project(name):
        project = client.read_project(project_name=name)
        if project.reference_dataset_id != ds.id or project.metadata.get("config") != config:
            raise RuntimeError("Existing experiment differs. Use a new version.")
    else:
        project = client.create_project(name, reference_dataset_id=ds.id, num_examples=len(rows),
                                        metadata={"config": config, "split": split})
    for row in rows:
        root = trace(client, project, examples[row["id"]], row)
        root.post(exclude_child_runs=False)
        for key, value in row["scores"].items():
            client.create_feedback(run_id=root.id, trace_id=root.id, session_id=project.id, key=key, score=value,
                                   feedback_id=uuid.uuid5(root.id, key),
                                   comment=row["verdict"]["explanation"] if key == "weighted_quality" else None)
    client.flush()
    print("Submitted", len(rows), "traces and", sum(len(r["scores"]) for r in rows), "scores to", name)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--upload", required=True, choices=("dataset", "calibration", "graph", "test"))
    args = parser.parse_args()
    os.environ.update(LANGCHAIN_TRACING_V2="false", LANGSMITH_TRACING="false")
    with closing(Client()) as client:
        if args.upload == "dataset":
            dataset(client)
        else:
            export(client, args.upload)
