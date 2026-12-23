import os
import re
from functools import lru_cache
from neo4j import GraphDatabase
from dotenv import load_dotenv
from .memory import RELATIONS, normalize


load_dotenv()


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


@lru_cache(maxsize=1)
def ensure_schema():
    with get_driver().session() as session:
        for label, properties in (("Note", "n.id"), ("Atom", "n.id"), ("Entity", "n.type, n.key")):
            session.run(f"""
                CREATE CONSTRAINT memory_{label} IF NOT EXISTS FOR (n:{label})
                REQUIRE (n.user_id, {properties}) IS UNIQUE
            """).consume()


def _replace_note(tx, user_id, note_id, payload, revision=1):
    params = {"uid": user_id, "id": str(note_id)}
    tx.run("""
        MATCH (:Entity {user_id:$uid})-[r {note_id:$id}]->(:Entity {user_id:$uid})
        DELETE r
    """, **params).consume()
    tx.run("""
        MATCH (n:Note {user_id:$uid, id:$id})
        OPTIONAL MATCH (n)-[:HAS_ATOM]->(a:Atom {user_id:$uid})
        OPTIONAL MATCH (a)-[:MENTIONS]->(e:Entity {user_id:$uid})
        WITH n, collect(DISTINCT a) AS atoms, collect(DISTINCT e) AS entities
        FOREACH (a IN atoms | DETACH DELETE a)
        DETACH DELETE n
        WITH entities UNWIND entities AS e
        WITH e WHERE NOT (e)--()
        DELETE e
    """, **params).consume()
    if payload is None:
        return

    atoms = payload["atoms"]
    tx.run("""
        CREATE (n:Note {user_id:$uid, id:$id, revision:$revision, title:$title})
        WITH n UNWIND $atoms AS atom
        CREATE (n)-[:HAS_ATOM]->(a:Atom {user_id:$uid, id:atom.id, text:atom.text, type:atom.type})
        WITH a, atom UNWIND atom.entities AS entity
        WITH a, entity ORDER BY entity.type, entity.key
        MERGE (e:Entity {user_id:$uid, type:entity.type, key:entity.key})
        ON CREATE SET e.name = entity.name
        MERGE (a)-[:MENTIONS]->(e)
    """, **params, revision=revision, title=payload["title"], atoms=atoms).consume()
    grouped = {}
    for atom in atoms:
        entities = {e["key"]: e for e in atom["entities"]}
        for relation in atom["relationships"]:
            kind = relation["type"]
            if kind not in RELATIONS:
                raise ValueError("Invalid relationship")
            grouped.setdefault(kind, []).append({
                "atom": atom["id"], "a": entities[normalize(relation["source"])],
                "b": entities[normalize(relation["target"])]})
    for kind, rows in grouped.items():
        tx.run(f"""
            UNWIND $rows AS row
            MATCH (a:Entity {{user_id:$uid, type:row.a.type, key:row.a.key}})
            MATCH (b:Entity {{user_id:$uid, type:row.b.type, key:row.b.key}})
            MERGE (a)-[:{kind} {{note_id:$id, atom_id:row.atom}}]->(b)
        """, **params, rows=rows).consume()


def replace_note(user_id, note_id, payload, revision=1):
    ensure_schema()
    with get_driver().session() as session:
        session.execute_write(_replace_note, user_id, note_id, payload, revision)


def match_entities(user_id, question):
    """Use exact normalized names with word boundaries, retaining entity types."""
    query = normalize(question)
    with get_driver().session() as session:
        matches = session.run("""
            MATCH (e:Entity {user_id:$uid})
            WHERE $query CONTAINS e.key AND e.key <> ''
            RETURN e.key AS key, e.type AS type
        """, uid=user_id, query=query).data()
        return [row for row in matches
                if re.search(r"(?<!\w)" + re.escape(row["key"]) + r"(?!\w)", query)]


def expand(user_id, atom_ids, limit=5):
    """Find neighboring memories, ranked by number of shared entities."""
    with get_driver().session() as session:
        return [row["id"] for row in session.run("""
            UNWIND $ids AS id
            MATCH (a:Atom {user_id:$uid, id:id})-[:MENTIONS]->(e:Entity {user_id:$uid})
                  <-[:MENTIONS]-(other:Atom {user_id:$uid})
            WHERE NOT other.id IN $ids
            RETURN other.id AS id, count(DISTINCT e) AS shared
            ORDER BY shared DESC, id LIMIT $limit
        """, uid=user_id, ids=atom_ids, limit=limit)]


def graph_rows(user_id, atom_ids):
    if not atom_ids:
        return []
    with get_driver().session() as session:
        return session.run("""
            UNWIND $ids AS id
            MATCH (n:Note {user_id:$uid})-[:HAS_ATOM]->(a:Atom {user_id:$uid, id:id})
            OPTIONAL MATCH (a)-[:MENTIONS]->(e:Entity {user_id:$uid})
            OPTIONAL MATCH (e)-[r]->(b:Entity {user_id:$uid})
            WHERE r.atom_id = a.id AND r.note_id = n.id
            RETURN a.id AS atomId, n.id AS noteId,
                   e{.key, .type, .name} AS source, type(r) AS kind,
                   b{.key, .type, .name} AS target
        """, uid=user_id, ids=atom_ids).data()
