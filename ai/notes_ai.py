from functools import lru_cache


@lru_cache(maxsize=1)
def model():
    from sentence_transformers import SentenceTransformer

    return SentenceTransformer("all-MiniLM-L6-v2")


@lru_cache(maxsize=1)
def client():
    import chromadb

    return chromadb.HttpClient(host="localhost", port=8010)


def collection(user_id):
    # The original unscoped collection is only used by standalone evaluation.
    name = "notes" if user_id is None else f"user-{user_id}-notes"
    return client().get_or_create_collection(name)


def upsert_note(user_id: int, note_id: int, text: str, topic: str):
    collection(user_id).upsert(
        ids=[str(note_id)], documents=[text], embeddings=[model().encode(text).tolist()],
        metadatas=[{"topic": topic}],
    )


def delete_note(user_id: int, note_id: int):
    collection(user_id).delete(ids=[str(note_id)])


def chercher_notes(question, nb_resultats=3, *, user_id=None):
    results = collection(user_id).query(
        query_embeddings=[model().encode(question).tolist()], n_results=nb_resultats
    )
    return results["documents"][0]
