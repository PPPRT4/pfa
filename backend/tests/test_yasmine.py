"""Offline checks for the single-configuration benchmark."""
from collections import Counter
from datetime import date
from types import SimpleNamespace
from unittest.mock import Mock
import uuid

import httpx
import pytest

from benchmarks import review
from benchmarks.evaluators.grounding import grounding_scores
from benchmarks.evaluators.ingestion import GOLD
from benchmarks.evaluators.judge import Answer, answer_scores, judge_model
from benchmarks.evaluators.retrieval import retrieval_scores
from benchmarks.langsmith_export import trace
from benchmarks.stack import NOTES, QUESTIONS, authenticated_post
from benchmarks.summary import charges, percentiles, summarize


def test_notebook_and_questions():
    ids = {n["id"] for n in NOTES}
    assert len(ids) == len(NOTES) == len({n["content"] for n in NOTES}) == 300
    assert all(1 <= len(n["content"]) <= 800 for n in NOTES)
    assert Counter(date.fromisoformat(n["date"]).month for n in NOTES) == {i:25 for i in range(1,13)}
    assert len({g["id"] for g in GOLD}) == len(GOLD) == 30
    assert all(g["id"] in ids and g["facts"] for g in GOLD)
    assert len({q["id"] for q in QUESTIONS}) == len({q["question"] for q in QUESTIONS}) == len(QUESTIONS) == 100
    assert Counter(q["split"] for q in QUESTIONS) == {"test":80, "calibration":20}
    assert {q["category"] for q in review.CALIBRATION} == {q["category"] for q in QUESTIONS}
    assert len(review.AUDIT) == 10 and all(q["split"] == "test" for q in review.AUDIT)
    for q in QUESTIONS:
        assert all(g and set(g) <= (ids | {"message"}) for g in q["required_source_groups"])
        assert q["required_source_groups"] or q["expected_status"] == "insufficient"


def test_group_recall_accepts_alternatives_and_excludes_message():
    q = {"required_source_groups":[["a", "b"], ["c"], ["message"]]}
    row = dict(ranked=["d", "a", "b"], candidates=["a", "c"], vector=["a"], graph=["c"])
    scores = retrieval_scores(q, row)
    assert scores["recall_at_10"] == scores["mrr_at_10"] == .5
    assert scores["complete_evidence"] == 0 and scores["candidate_recall"] == 1
    assert retrieval_scores({"required_source_groups":[["message"]]}, row) == {}


def test_citation_fidelity_and_status():
    q = dict(question="I prefer coffee. What do I like?", expected_status="supported",
             required_source_groups=[["a"], ["message"]])
    row = dict(sources=[dict(id="message", evidence="I prefer coffee."),
                        dict(id="a", evidence="coffee", revision=1)], status="supported", ranked=["a"])
    for revision, evidence, expected in [(1,"coffee",1), (2,"coffee",0), (1,"tea",0)]:
        row["sources"][1].update(revision=revision, evidence=evidence)
        scores = grounding_scores(q, row, {"a":"coffee"})
        assert scores["citation_validity"] == expected
        assert scores["citation_coverage"] == (1+expected)/2
    scores = grounding_scores(dict(q, expected_status="insufficient"),
                              dict(row, status="insufficient", sources=[]), {})
    assert scores == {"status_accuracy":1, "correct_abstention":1}


def test_weight_normalization_and_judge_validation(monkeypatch):
    monkeypatch.setenv("WIRO_MODEL", "same/model")
    monkeypatch.setenv("WIRO_JUDGE_MODEL", "same/other")
    with pytest.raises(ValueError):
        judge_model()
    v = Answer(correctness=4, groundedness=0, completeness=None, relevance=4, reasoning_quality=None,
               uncertainty_handling=None, unsupported_claims=["invented"], missing_facts=[],
               relevant_note_ids=["a"], critical_failures=["fabricated"], explanation="unsupported")
    scores = answer_scores(v, ["a", "b"])
    assert scores["weighted_quality"] == pytest.approx(35/65)
    assert scores["critical_failure"] == scores["unsupported_answer"] == 1
    assert scores["judged_precision_at_10"] == .5
    with pytest.raises(ValueError):
        answer_scores(v, ["b"])
    with pytest.raises(ValueError):
        answer_scores(v.model_copy(update={"correctness":5}), ["a"])


def test_auth_refresh_stays_on_disposable_user():
    client = Mock()
    req = httpx.Request("POST","http://testserver/login")
    client.post.side_effect = [httpx.Response(401), httpx.Response(200, request=req, json={
        "access_token":"new", "user_id":2}), httpx.Response(200)]
    headers = {}
    assert authenticated_post(client, (2,headers,{}), "/chat", {}).is_success
    assert headers == {"Authorization":"Bearer new"}


def test_no_heldout_before_human_review(tmp_path, monkeypatch):
    monkeypatch.setattr(review, "OUT", tmp_path)
    monkeypatch.setattr(review, "configuration", lambda: {"test":"example"})
    with pytest.raises(RuntimeError):
        review.check_configuration("test")
    with pytest.raises(FileNotFoundError):
        review.freeze()
    for split in ["calibration","extraction"]:
        path = review.review_path(split)
        (tmp_path/split).mkdir()
        path.write_text("id,human_pass,critical_failure\n" + "".join(
            f"{item['id']},,\n" for item in review.SAMPLES[split]))
        with pytest.raises(ValueError):
            review.human_scores(split)
        path.write_text(path.read_text().replace(",,",",1,0"))
        for item in review.SAMPLES[split]:
            (tmp_path/split/(item["id"]+".json")).write_text('{"verdict":{}}')
    review.freeze()
    review.check_configuration("test")
    path.write_text(path.read_text().replace(",1,0",",0,1"))
    with pytest.raises(RuntimeError):
        review.check_configuration("test")


def test_costs_and_missing_results(tmp_path, monkeypatch):
    monkeypatch.setattr(review, "OUT", tmp_path)
    bill = charges([dict(model="voyage-4", total_tokens=1000), dict(model="wiro", cost=".1"),
                    dict(model="unknown", total_tokens=100)])
    assert bill["estimated_usd"] == .00006 and bill["reported_usd"] == .1 and bill["unpriced_calls"] == 1
    assert percentiles([1,2,3,4]) == dict(p50=2.5, p95=4)
    s = summarize("calibration", review.CALIBRATION, [], [], [])
    assert s["targets"]["correctness"]["passed"] is None and s["judged"] == 0


def test_export_uses_measured_times_and_refuses_control_data():
    row = dict(id="Q007", started="2025-01-01T00:00:00+00:00", seconds=4,
               scores={"isolation_violation":0}, verdict={}, http=200,
               sources=[], ranked=[], answer="no", status="insufficient",
               spans=[dict(name="retrieve", offset=.1, seconds=2),
                      dict(name="vector", offset=.2, seconds=.5)], candidates=[], vector=[])
    client = Mock()
    item = SimpleNamespace(inputs={"question":"test"}, metadata={}, id=uuid.uuid4())
    project = SimpleNamespace(id=uuid.uuid4(), name="synthetic")
    root = trace(client, project, item, row)
    root.post(exclude_child_runs=False)
    assert client.create_run.call_count == 3
    assert (root.end_time-root.start_time).total_seconds() == 4
    assert root.child_runs[0].child_runs[0].name == "vector"
    row["scores"]["isolation_violation"] = 1
    with pytest.raises(ValueError):
        trace(client, project, item, row)


def test_missed_refusal_is_not_a_hallucination():
    from benchmarks.evaluators.judge import calibrate
    from Langgraph_agent.langgraph_agent import insufficient

    v = Answer(correctness=4, groundedness=0, completeness=None, relevance=4,
               reasoning_quality=None, uncertainty_handling=None, unsupported_claims=["refusal"],
               missing_facts=[], relevant_note_ids=[], critical_failures=["refused"], explanation="")
    for status in ("supported", "partial", "insufficient"):
        q = dict(expected_status=status, required_facts=["fact"])
        scored = answer_scores(calibrate(v, q, insufficient()), [])
        assert scored["groundedness"] == 1
        assert scored["unsupported_answer"] == scored["critical_failure"] == 0
        assert scored["correctness"] == int(status == "insufficient")
    assert calibrate(v, q, dict(insufficient(), answer="Unknown. She lives in London.")) is v


def test_graph_cases_require_graph_recovery_and_complete_citations():
    from benchmarks.graph_cases import CASES, graph_scores
    originals = {n["id"]: n["content"] for n in NOTES}
    assert len({q["id"] for q in CASES}) == 6
    for q in CASES:
        (anchor,), (target,) = q["required_source_groups"]
        assert anchor != target == q["graph_target"]
        assert all(q["required_facts"][0] in originals[k] for k in (anchor, target))
        row = dict(graph=[target], ranked=[anchor, target], vector=[anchor], status="supported")
        scores = dict(citation_validity=1, citation_coverage=1, correctness=1, groundedness=1,
                      completeness=1, critical_failure=0, unsupported_answer=0)
        assert graph_scores(target, row, scores)["graph_pass"]
        for change in (dict(graph=[]), dict(vector=[target]), dict(ranked=[anchor])):
            assert not graph_scores(target, row | change, scores)["graph_pass"]
        assert not graph_scores(target, row, dict(scores, citation_coverage=.5))["graph_pass"]


def test_langsmith_graph_examples_are_a_separate_split():
    from benchmarks.langsmith_export import EXAMPLES, example
    assert len({q["id"] for q in EXAMPLES}) == 106
    graph = [example(q) for q in EXAMPLES if q["split"] == "graph"]
    assert len(graph) == 6
    assert all(item.split == "graph" and set(item.inputs) == {"question"} for item in graph)


def test_graph_credit_requires_missing_group_and_surviving_note():
    q = dict(required_source_groups=[["a", "b"], ["c"], ["d"]])
    row = dict(vector=["b"], graph=["a", "b", "c", "d"], candidates=["a","b","c","d"], ranked=["b","c"])
    scores = retrieval_scores(q, row)
    assert scores["graph_only_recall"] == 2/3
    assert scores["graph_only_ranked_recall"] == 1/3
    assert retrieval_scores(q, dict(row, vector=["a","c","d"]))["graph_helped"] == 0


def test_langsmith_usage_separates_reported_and_estimated_cost():
    from benchmarks.langsmith_export import provider_usage
    event = dict(stage="completions", model="example", prompt_tokens=10, completion_tokens=4,
                 total_tokens=14, cost="0.001")
    assert provider_usage(event) == dict(input_tokens=10, output_tokens=4, total_tokens=14, total_cost=.001)
    assert provider_usage(dict(stage="embeddings", model="voyage-4", total_tokens=1000)) == dict(
        input_tokens=1000, output_tokens=0, total_tokens=1000, total_cost=.00006)
    assert provider_usage(dict(stage="rerank", model="other", total_tokens=20)).get("total_cost") is None
