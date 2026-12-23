import json

from .judge import Verdict, judge
from ..stack import DATA

GOLD = json.loads((DATA / "ingestion_gold.json").read_text())


class Extraction(Verdict):
    preserved_facts: list[int]
    atomic_atoms: list[int]
    grounded_atoms: list[int]
    matched_entities: list[int]
    valid_entities: list[int]
    matched_relations: list[int]
    valid_relations: list[int]
    time_preserved: bool | None
    qualification_preserved: bool | None


RUBRIC = """Compare extracted memories with the original and reference. Use zero-based
indices into the indicated arrays. preserved_facts indexes reference.facts supported in
atom texts (evidence alone is insufficient). atomic_atoms indexes atoms containing one
independent proposition, grounded_atoms indexes atoms supported by their evidence.
matched_entities and matched_relations index reference entities and relations found in
the output. valid_entities and valid_relations index the separate extracted entity and
relation lists supported by the original, including legitimate extras. Respect direction,
negation and who did what. Accept equivalent wording. Use [] if none. For reference
time and qualification check whether those details survive in atom texts, null if absent."""


def judge_extraction(record, gold, events):
    atoms = record["analysis"]["atoms"]
    entities = sorted({e["name"] for a in atoms for e in a["entities"]})
    relations = sorted({f"{r['source']} {r['type']} {r['target']}"
                        for a in atoms for r in a["relationships"]})
    payload = dict(original=record["content"], reference=gold, entities=entities,
                   relations=relations, atoms=[dict(text=a["text"], evidence=a["evidence"]) for a in atoms])
    result = judge(payload, RUBRIC, Extraction, events)
    scores = {}
    for key, found, items in (
        ("fact_recall", result.preserved_facts, gold["facts"]),
        ("atomicity", result.atomic_atoms, atoms),
        ("atom_grounding", result.grounded_atoms, atoms),
        ("entity_recall", result.matched_entities, gold["entities"]),
        ("entity_precision", result.valid_entities, entities),
        ("relation_recall", result.matched_relations, gold["relations"]),
        ("relation_precision", result.valid_relations, relations),
    ):
        if not set(found).issubset(range(len(items))):
            raise ValueError(f"Invalid indices for {key}")
        if items:
            scores[key] = len(set(found)) / len(items)
    for label in ("time", "qualification"):
        if gold[label]:
            key = label + "_preserved"
            value = getattr(result, key)
            if value is None:
                raise ValueError(f"Missing score for {key}")
            scores[key] = int(value)
    return dict(verdict=result.model_dump(), scores=scores)
