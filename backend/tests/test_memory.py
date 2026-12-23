import pytest

from ai.memory import Analysis, normalize


def example():
    return dict(title="Atlas", topic="Idea", summary="Atlas uses FastAPI.", atoms=[dict(
        text="Atlas uses FastAPI.", type="Fact", evidence="Atlas uses FastAPI.",
        entities=[dict(name="Atlas", type="Project"), dict(name="FastAPI", type="Technology")],
        relationships=[dict(source="Atlas", type="USES", target="FastAPI")])])


def test_evidence_and_identity():
    data = Analysis.model_validate(example())
    atom = data.for_note("Atlas uses FastAPI.", 1, 2)["atoms"][0]
    assert atom["id"] == "1:2:0"
    assert atom["entities"][1]["key"] == "fastapi"
    assert normalize("  ＦastAPI   Test ") == "fastapi test"
    with pytest.raises(ValueError):
        data.for_note("Something else", 1, 2)


@pytest.mark.parametrize("change", [dict(type="OWNS"), dict(target="Unknown"), dict(target="Atlas")])
def test_bad_relationship(change):
    data = example()
    data["atoms"][0]["relationships"][0].update(change)
    with pytest.raises(ValueError):
        Analysis.model_validate(data)


def test_wiro_structured_response(monkeypatch):
    import json
    from unittest.mock import Mock
    from ai import providers, note_analyzer
    monkeypatch.setenv("WIRO_API_KEY", "test")
    monkeypatch.setenv("WIRO_API_SECRET", "secret")
    monkeypatch.setenv("WIRO_MODEL", "test/model")
    caps = {"structured_output_modes": ["json_schema"], "strict_json_schema": True}
    response = Mock()
    response.raise_for_status.return_value.json.return_value = {"capabilities": caps}
    monkeypatch.setattr(providers.httpx, "get", Mock(return_value=response))
    post = Mock()
    reply = post.return_value.raise_for_status.return_value.json
    reply.return_value = {"choices": [{"message": {"content": json.dumps(example())}}]}
    monkeypatch.setattr(providers.httpx, "post", post)
    assert note_analyzer.analyze_note("Atlas uses FastAPI.", 7, 1)["atoms"][0]["id"] == "7:1:0"
    assert post.call_args.kwargs["json"]["response_format"]["json_schema"]["strict"]
    assert post.call_args.kwargs["headers"]["Authorization"] == "Bearer test:secret"
    reply.return_value = {"choices": [{"message": {"content": "invalid"}}]}
    with pytest.raises(ValueError):
        note_analyzer.analyze_note("Atlas uses FastAPI.", 7, 1)


def test_voyage_batch_and_query(monkeypatch):
    from unittest.mock import Mock
    from ai import notes_ai
    monkeypatch.setenv("VOYAGE_API_KEY", "test")
    monkeypatch.setenv("VOYAGE_MODEL", "test-embedding")
    post = Mock()
    reply = post.return_value.raise_for_status.return_value.json
    reply.return_value = {"data": [{"index": i, "embedding": [i] * 1024} for i in [1, 0]]}
    monkeypatch.setattr(notes_ai.httpx, "post", post)
    vectors = notes_ai.embed_atoms([{"text": "one"}, {"text": "two"}])
    assert vectors[0][0] == 0
    assert post.call_args.kwargs["json"]["input_type"] == "document"
    index = Mock()
    index.count.return_value = 3
    index.query.return_value = {"ids": [["a", "b"], ["b", "c"]], "distances": [[1, 2], [0, 3]]}
    monkeypatch.setattr(notes_ai, "collection", lambda uid: index)
    hits = notes_ai.search_atoms(1, ["q1", "q2"])
    assert list(hits.items()) == [("b", 0), ("a", 1), ("c", 3)]
    assert index.query.call_args.kwargs["n_results"] == 3
    assert post.call_args.kwargs["json"]["input_type"] == "query"


def test_three_memories_retain_deadline_and_uncertainty():
    content = "Call Sara Friday. We might use Atlas. Don't deploy yet."
    data = example()
    data["atoms"] = [
        dict(type=kind, text=part, evidence=part, entities=[], relationships=[])
        for kind, part in zip(["Reminder", "Idea", "Task"], content.split(". "))
    ]
    atoms = Analysis.model_validate(data).for_note(content, 9, 2)["atoms"]
    assert [a["id"] for a in atoms] == ["9:2:0", "9:2:1", "9:2:2"]
    assert ". ".join(a["text"] for a in atoms) == content
