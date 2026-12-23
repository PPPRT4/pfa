from functools import lru_cache

import httpx

from .providers import setting


@lru_cache(maxsize=1)
def client():
    import chromadb
    return chromadb.HttpClient(host="localhost", port=8010)


def collection(user_id: int):
    if user_id is None:
        raise ValueError("An owner is required")
    return client().get_or_create_collection(f"user-{user_id}-atoms-v1")


def embed(texts, input_type):
    response = httpx.post(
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


def search_atoms(user_id, queries, limit=5):
    results = collection(user_id).query(
        query_embeddings=embed(queries, "query"), n_results=limit, include=["distances"])
    ranks = {}
    for ids, distances in zip(results["ids"], results["distances"]):
        for atom_id, distance in zip(ids, distances):
            ranks[atom_id] = min(distance, ranks.get(atom_id, float("inf")))
    return sorted(ranks, key=ranks.get)[:limit]
