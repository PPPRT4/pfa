import os
import logging
import re
from functools import lru_cache
from contextvars import ContextVar

import httpx

from .providers import http, RERANK_TOP_K, VECTOR_TOP_K, setting

logger = logging.getLogger(__name__)

# Optional per-request telemetry. A timed-out reranker keeps retrieval order.
ranking_trace = ContextVar("ranking_trace", default=None)


@lru_cache(maxsize=1)
def client():
    import chromadb
    return chromadb.HttpClient(host=os.getenv("CHROMA_HOST", "localhost"), port=int(os.getenv("CHROMA_PORT", "8010")))


def collection(user_id: int):
    if user_id is None:
        raise ValueError("An owner is required")
    return client().get_or_create_collection(f"user-{user_id}-atoms-v1")


def embed(texts, input_type):
    response = http.post(
        "https://api.voyageai.com/v1/embeddings", timeout=30,
        headers={"Authorization": "Bearer " + setting("VOYAGE_API_KEY")},
        json={"model": setting("VOYAGE_MODEL"), "input": texts,
              "input_type": input_type, "output_dimension": 1024})
    rows = sorted(response.raise_for_status().json()["data"], key=lambda row: row["index"])
    if [r["index"] for r in rows] != list(range(len(texts))) or any(
            len(r["embedding"]) != 1024 for r in rows):
        raise ValueError("Unexpected Voyage batch or dimension")
    return [r["embedding"] for r in rows]


def embed_atoms(atoms):
    return embed([a["text"] for a in atoms], "document")


def upsert_note(user_id, note_id, revision, analysis, vectors):
    atoms = analysis["atoms"]
    index = collection(user_id)
    index.upsert(
        ids=[a["id"] for a in atoms], documents=[a["text"] for a in atoms],
        embeddings=vectors, metadatas=[
            {"note_id": note_id, "revision": revision, "topic": analysis["topic"]}
            for _ in atoms])
    index.delete(where={"$and": [{"note_id": note_id}, {"revision": {"$ne": revision}}]})


def delete_note(user_id, note_id):
    collection(user_id).delete(where={"note_id": note_id})


def search_atoms(user_id, queries, limit=VECTOR_TOP_K):
    """Ordered atom ID → distance, retaining the closest hit across queries."""
    index = collection(user_id)
    limit = min(limit, index.count())
    if not limit:
        return {}
    results = index.query(
        query_embeddings=embed(queries, "query"), n_results=limit, include=["distances"])
    ranks = {}
    for ids, distances in zip(results["ids"], results["distances"]):
        for atom_id, distance in zip(ids, distances):
            ranks[atom_id] = min(distance, ranks.get(atom_id, float("inf")))
    return dict(sorted(ranks.items(), key=lambda pair: pair[1])[:limit])


def retain_identity(question, notes, ranked):
    """Reserve at most one tail slot for an explicit link to the top result."""
    if len(ranked) < 2 or not re.search(r"\b(who|whose|which (?:family )?(?:member|person|relative|friend|colleague))\b", question, re.I):
        return ranked
    # Only include an original candidate. The selector still verifies relevance.
    for note in notes:
        for name in re.findall(r"\b([A-Z][^\W\d_]+) is my \w+", note["content"]):
            if re.search(rf"\b{re.escape(name)}\b", ranked[0]["content"]):
                if note in ranked:
                    return ranked
                return ranked[:-1] + [note]
    return ranked


def rerank(question, notes, limit=RERANK_TOP_K, *, strict=False):
    """Rank original text only. Keep IDs and revisions local to the app."""
    trace = ranking_trace.get()
    if len(notes) <= limit:
        return notes
    if trace is not None:
        trace["ranking"] = "voyage"
    try:
        response = http.post(
            "https://api.voyageai.com/v1/rerank", timeout=8,
            headers={"Authorization": "Bearer " + setting("VOYAGE_API_KEY")},
            json={"query": question, "documents": [n["content"] for n in notes],
                  "model": setting("VOYAGE_RERANK_MODEL"), "top_k": limit})
        rows = response.raise_for_status().json()["data"]
        indices = [row["index"] for row in rows]
        if (len(indices) != limit or len(set(indices)) != limit or
                any(type(i) is not int or not 0 <= i < len(notes) for i in indices)):
            raise ValueError("Invalid Voyage rerank indices")
        return retain_identity(question, notes, [notes[i] for i in indices])
    except (httpx.HTTPError, KeyError, ValueError, TypeError, RuntimeError) as exc:
        if strict:
            raise
        if trace is not None:
            trace["ranking"] = "fallback"
        logger.warning("Using retrieval order, reranking unavailable (%s)", type(exc).__name__)
        return notes[:limit]


def delete_guest(user_id: int):
    from chromadb.errors import NotFoundError

    try:
        client().delete_collection(f"user-{user_id}-atoms-v1")
    except NotFoundError:
        pass  # Empty guest, or retry after a partial cleanup.
