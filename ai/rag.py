"""Standalone retrieval helper for a specified account."""
from langsmith import tracing_context
from Langgraph_agent.langgraph_agent import build_graph


def rag_answer(question: str, *, user_id: int):
    with tracing_context(enabled=False):
        result = build_graph().invoke({"user_id": user_id, "query": question})
    return {"answer": result["answer"], "used_notes": result["docs"]}
