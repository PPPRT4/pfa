"""Local checks for the benchmark itself. These never start Docker or call providers."""
import pytest

from benchmarks.cases import FACTS, CASES, analysis
from benchmarks.report import answer_scores, retrieval_scores, cost, summarize


def test_fixtures_have_unique_cases_and_valid_sources():
    assert len(set(c.name for c in CASES)) == len(CASES)
    assert len(FACTS) > 150
    for case in CASES:
        assert all(key in FACTS or key == "message" for key in case.sources)
        assert case.sources or case.status == "insufficient"
    for nid, record in FACTS.items():
        assert analysis(nid, record)["atoms"][0]["evidence"] == record[0]


def test_scores_separate_graph_gain_reranking_and_missing_evidence():
    row = dict(case="bridge", vector_ids=[4, 6], candidates=[4, 6, 5], ranked=[6, 5])
    assert retrieval_scores(row) == {
        "vector": .5, "candidate": 1, "before": .5, "after": 1, "rr5": 1, "all_found": True}
    row["ranked"] = [4, 6]
    assert retrieval_scores(row)["rr5"] == .5
    assert not retrieval_scores(row)["all_found"]
    for name in ("outside", "message"):
        assert retrieval_scores(dict(case=name)) == {}


def test_partial_answers_and_invented_gifts():
    row = dict(case="interest", status="partial", ranked=[2],
               answer=FACTS[2][0], sources=[{"type": "note", "noteId": 2, "evidence": FACTS[2][0]}])
    assert answer_scores(row)["pass"]
    assert answer_scores(dict(row, status="supported"))["unsupported"]
    assert answer_scores(dict(row, answer="Gift idea — shovel"))["unsupported"]
    assert answer_scores(dict(row, ranked=[1]))["unsupported"]
    assert answer_scores(dict(row, sources=[]))["unsupported"]


def test_status_alone_cannot_pass_missing_or_made_up_evidence():
    row = dict(case="bridge", status="supported", ranked=[5, 6],
               answer=FACTS[5][0], sources=[{"type": "note", "noteId": 5, "evidence": FACTS[5][0]}])
    assert not answer_scores(row)["pass"]
    row["sources"].append({"type": "note", "noteId": 6, "evidence": "A made up answer"})
    assert answer_scores(row)["unsupported"]
    row["sources"][-1]["evidence"] = FACTS[6][0]
    assert not answer_scores(row)["pass"]
    row["answer"] += " " + FACTS[6][0]
    assert answer_scores(row)["pass"]


def test_provider_error_is_never_a_correct_abstention():
    skipped = {"error": "answer: HTTPStatusError 429"}
    row = dict(case="outside", status="insufficient", sources=[], answer="No evidence",
               total_s=3, retrieve_s=.5, rerank_s=.5, answer_s=2, usage={})
    stats = summarize([skipped, row], {})
    assert stats["errors"] == 1 and stats["runs"] == 2
    assert stats["absent"] == stats["abstain"] == 1
    assert stats["p95"] == 3
    assert stats["retrieval_cases"] == 0


def test_unsupported_model_prices_are_unknown_not_free():
    row = {"usage": {"embeddings": {"total_tokens": 1000}, "rerank": {"total_tokens": 10000},
                     "completions": {"cost": "0.001"}}}
    models = {"VOYAGE_MODEL": "voyage-4", "VOYAGE_RERANK_MODEL": "rerank-3-lite"}
    assert cost(row, models) == pytest.approx(.00126)
    assert cost(row, dict(models, VOYAGE_MODEL="other")) is None
