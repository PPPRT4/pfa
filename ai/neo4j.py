import os
from functools import lru_cache
from neo4j import GraphDatabase
from dotenv import load_dotenv


load_dotenv()

ALLOWED_RELATIONS = {"RELATED_TO", "DEPENDS_ON", "PART_OF"}


def normalize_uri(uri: str | None):
    return (uri or "bolt://localhost:7687").replace(
        "host.docker.internal", "localhost"
    )


@lru_cache(maxsize=1)
def get_driver():
    return GraphDatabase.driver(
        normalize_uri(os.getenv("NEO4J_URI")),
        auth=(
            os.getenv("NEO4J_USERNAME", "neo4j"),
            os.getenv("NEO4J_PASSWORD", "neo4j_password"),
        ),
    )


def safe_rel_type(rel: str) -> str:
    rel = str(rel or "").upper().strip()
    return rel if rel in ALLOWED_RELATIONS else "RELATED_TO"


def _replace_note(tx, user_id, note_id, payload):
    # Remove only facts contributed by this note. Other notes can share entities.
    params = {"uid": user_id, "id": str(note_id)}
    tx.run("""
        MATCH (:Entity {user_id: $uid})-[r {note_id: $id}]->(:Entity)
        DELETE r
    """, **params).consume()
    tx.run("""
        MATCH (n:Note {user_id: $uid, id: $id})
        OPTIONAL MATCH (n)-[:MENTIONS]->(e:Entity {user_id: $uid})
        WITH n, collect(e) AS entities
        DETACH DELETE n
        WITH entities UNWIND entities AS e
        WITH e WHERE NOT (e)--()
        DELETE e
    """, **params).consume()
    if payload is None:
        return

    entities = {str(e) for e in payload["entities"] if e}
    relations = [r for r in payload["relations"] if isinstance(r, dict)
                 and r.get("source") and r.get("target")]
    for relation in relations:
        entities.update([str(relation["source"]), str(relation["target"])])
    tx.run("""
        CREATE (n:Note {user_id: $uid, id: $id, title: $title, text: $text, topic: $topic})
        WITH n UNWIND $entities AS name
        MERGE (e:Entity {user_id: $uid, name: name})
        MERGE (n)-[:MENTIONS]->(e)
    """, **params, title=payload["title"], text=payload["atomic_note"],
        topic=payload["topic"], entities=sorted(entities)).consume()
    for relation in relations:
        kind = safe_rel_type(relation.get("type"))
        tx.run(f"""
            MATCH (a:Entity {{user_id: $uid, name: $source}})
            MATCH (b:Entity {{user_id: $uid, name: $target}})
            MERGE (a)-[:{kind} {{note_id: $id}}]->(b)
        """, **params, source=str(relation["source"]), target=str(relation["target"])).consume()


def replace_note(user_id: int, note_id: int, payload: dict | None):
    with get_driver().session() as session:
        session.execute_write(_replace_note, user_id, note_id, payload)


def search_graph(query: str, limit: int = 5, *, user_id=None):
    cypher = """
    MATCH (n:Note)
    WHERE (n.user_id = $uid OR ($uid IS NULL AND n.user_id IS NULL))
      AND (toLower(n.title) CONTAINS toLower($q)
        OR toLower(n.text) CONTAINS toLower($q))
    OPTIONAL MATCH (n)-[:MENTIONS]->(e:Entity)
    OPTIONAL MATCH (e)-[r]->(:Entity)
    WHERE r.note_id = n.id
    RETURN n.title AS title, n.text AS text,
           collect(DISTINCT e.name) AS entities,
           collect(DISTINCT type(r)) AS relations
    LIMIT $limit
    """
    with get_driver().session() as session:
        result = session.run(cypher, uid=user_id, q=query, limit=limit)
        return [
            f"Title: {r['title']}\nText: {r['text']}\n"
            f"Entities: {r['entities']}\nRelations: {r['relations']}"
            for r in result
        ]
