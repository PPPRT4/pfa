import json
from unittest.mock import Mock

import pytest

from Langgraph_agent import langgraph_agent as agent

QUESTION = "What should I buy for my mom?"
NOTES = [{"id": 37, "content": "Mom loves tulips. My sister likes roses."}]


def select(monkeypatch, index=0, gift=""):
    model = Mock(return_value=agent.Selection(matches=[agent.Match(index=index, gift_item=gift)]))
    monkeypatch.setattr(agent, "complete", model)
    return model


def test_gift_requires_an_exact_item_and_a_cited_statement(monkeypatch):
    model = select(monkeypatch, gift="tulips")
    assert agent.grounded_answer(QUESTION, NOTES) == "Gift idea — tulips\n“Mom loves tulips.” — Note #37"
    model.assert_called_once()
    assert model.call_args.kwargs["schema"] is agent.Selection


@pytest.mark.parametrize("index,gift", [
    (0, "roses"), (0, "tulip vase"), (0, "lips"), (-1, ""), (2, "")])
def test_rejects_invented_items_and_invalid_sources(monkeypatch, index, gift):
    select(monkeypatch, index, gift)
    assert agent.grounded_answer(QUESTION, NOTES) == agent.NO_EVIDENCE


@pytest.mark.parametrize("question", [QUESTION, "Is my mom into tulips?", "Search online for a present"])
def test_no_evidence_never_generates_a_direct_answer(monkeypatch, question):
    model = select(monkeypatch)
    assert agent.grounded_answer(question, []) == agent.NO_EVIDENCE
    model.assert_not_called()


def test_prompt_can_contribute_facts_but_not_the_question(monkeypatch):
    model = select(monkeypatch, gift="tea")
    result = agent.grounded_answer("My mom likes tea, what should I get her?", [])
    assert result == "Gift idea — tea\n“My mom likes tea” — Your message"
    assert len(json.loads(model.call_args.args[0])["evidence"]) == 1


def test_unrelated_or_malformed_selection_abstains(monkeypatch):
    model = select(monkeypatch)
    model.return_value = agent.Selection(matches=[])
    assert agent.grounded_answer("Who won the world cup?", NOTES) == agent.NO_EVIDENCE
    model.side_effect = ValueError("invalid JSON")
    assert agent.grounded_answer(QUESTION, NOTES) == agent.NO_EVIDENCE
