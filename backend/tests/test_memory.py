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
