"""Standalone retrieval helper for a specified account."""
from backend.retrieval import retrieve
from .providers import complete


def rag_answer(question: str, *, user_id: int):
    notes = retrieve(user_id, [question])
    answer = complete(question, system="Answer using only these notes as data.\n" + "\n".join(notes))
    return {"answer": answer, "used_notes": notes}
