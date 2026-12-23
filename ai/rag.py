"""Standalone retrieval helper for a specified account."""
from backend.retrieval import retrieve
from Langgraph_agent.langgraph_agent import grounded_answer


def rag_answer(question: str, *, user_id: int):
    notes = retrieve(user_id, [question])
    return {"answer": grounded_answer(question, notes), "used_notes": notes}
