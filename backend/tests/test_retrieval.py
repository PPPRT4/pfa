from unittest.mock import Mock

import httpx
import pytest

from ai import notes_ai


@pytest.fixture
def voyage(monkeypatch):
    monkeypatch.setenv("VOYAGE_API_KEY", "test")
    monkeypatch.setenv("VOYAGE_RERANK_MODEL", "test-model")
    post = Mock()
    monkeypatch.setattr(notes_ai.httpx, "post", post)
    return post


NOTES = [{"id": i + 100, "revision": 1, "title": "Title", "content": f"source {i}"} for i in range(12)]


def test_rerank_original_text_and_preserve_identity(voyage):
    voyage.return_value.raise_for_status.return_value.json.return_value = {
        "data": [{"index": 10}, {"index": 2}]}
    assert notes_ai.rerank("query", NOTES, 2) == [NOTES[10], NOTES[2]]
    voyage.assert_called_once()
    assert voyage.call_args.kwargs["json"] == {
        "model": "test-model", "query": "query", "top_k": 2,
        "documents": [note["content"] for note in NOTES]}


def test_skip_small_batches_and_recover_on_timeout(voyage):
    assert notes_ai.rerank("q", NOTES[:10], 10) == NOTES[:10]
    voyage.assert_not_called()
    voyage.side_effect = httpx.ReadTimeout("timeout")
    assert notes_ai.rerank("q", NOTES, 10) == NOTES[:10]


@pytest.mark.parametrize("indices", [[1, 1], [-1, 0], [4, 12], [True, 5], [3]])
def test_bad_rerank_mapping_uses_original_order(voyage, indices):
    voyage.return_value.raise_for_status.return_value.json.return_value = {
        "data": [{"index": i} for i in indices]}
    assert notes_ai.rerank("q", NOTES, 2) == NOTES[:2]


def test_vector_search_caps_results_and_skips_empty_index(monkeypatch):
    collection = Mock()
    embed = Mock()
    monkeypatch.setattr(notes_ai, "collection", lambda uid: collection)
    monkeypatch.setattr(notes_ai, "embed", embed)
    collection.count.return_value = 0
    assert notes_ai.search_atoms(1, ["mom"]) == {}
    embed.assert_not_called()
    collection.count.return_value = 70
    collection.query.return_value = {"ids": [[]], "distances": [[]]}
    notes_ai.search_atoms(1, ["mom"], limit=50)
    assert collection.query.call_args.kwargs["n_results"] == 50


def test_direct_entity_matching_preserves_types_and_word_boundaries(monkeypatch):
    from unittest.mock import MagicMock
    from ai import neo4j
    driver = MagicMock()
    monkeypatch.setattr(neo4j, "get_driver", lambda: driver)
    run = driver.session.return_value.__enter__.return_value.run
    rows = [{"key": "mom", "type": "Person"}, {"key": "new york", "type": "Place"},
            {"key": "art", "type": "Concept"}, {"key": "c++", "type": "Technology"}]
    run.return_value.data.return_value = rows
    assert neo4j.match_entities(7, "MOM’s chart, New   York and C++?") == [rows[0], rows[1], rows[3]]
    assert run.call_args.kwargs["uid"] == 7


def test_graph_only_offers_reranked_text_to_wiro(voyage, monkeypatch):
    from Langgraph_agent import langgraph_agent as agent
    voyage.return_value.raise_for_status.return_value.json.return_value = {
        "data": [{"index": i} for i in range(11, 1, -1)]}
    select = Mock(return_value=agent.Selection(kind="recall", status="insufficient", matches=[]))
    monkeypatch.setattr(agent, "complete", select)
    result = agent.build_graph(lambda uid, qs: NOTES).invoke({"user_id": 1, "query": "test?"})
    assert result["docs"] == list(reversed(NOTES[2:]))
    assert "source 11" in select.call_args.args[0]
    assert "source 0" not in select.call_args.args[0]
    select.assert_called_once()
    voyage.assert_called_once()


def test_strict_benchmark_does_not_silently_score_a_failed_rerank(voyage):
    voyage.side_effect = httpx.ReadTimeout("timeout")
    with pytest.raises(httpx.ReadTimeout):
        notes_ai.rerank("q", NOTES, 10, strict=True)


def test_identity_link_can_survive_a_low_rerank_score(voyage):
    notes = [dict(NOTES[0], content="Rita asked for the recipe."),
             dict(NOTES[1], content="Anita is my friend."),
             dict(NOTES[2], content="Rita is my neighbor.")]
    voyage.return_value.raise_for_status.return_value.json.return_value = {
        "data": [{"index": 0}, {"index": 1}]}
    assert notes_ai.rerank("Who asked for the recipe?", notes, 2) == [notes[0], notes[2]]
    assert notes_ai.rerank("What was the recipe?", notes, 2) == notes[:2]
    assert notes_ai.retain_identity("Who asked?", notes, notes[:1]) == notes[:1]
