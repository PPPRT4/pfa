import os
import re
from functools import lru_cache
from neo4j import GraphDatabase
from dotenv import load_dotenv
from .memory import RELATIONS, normalize
from .providers import GRAPH_TOP_K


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
            WHERE $question CONTAINS e.key AND e.key <> ''
            RETURN e.key AS key, e.type AS type
        """, uid=user_id, question=query).data()
        return [row for row in matches
                if re.search(r"(?<!\w)" + re.escape(row["key"]) + r"(?!\w)", query)]


def expand(user_id, atom_ids, *, entities=(), limit=GRAPH_TOP_K):
    """Rank new atoms touching an anchor or one explicitly connected entity."""
    if not atom_ids and not entities:
        return []
    with get_driver().session() as session:
        return [row["id"] for row in session.run("""
            CALL () {
                UNWIND $entities AS entity
                MATCH (e:Entity {user_id:$uid, type:entity.type, key:entity.key})
                RETURN e, 1 AS named
                UNION ALL
                UNWIND $seeds AS id
                MATCH (:Atom {user_id:$uid, id:id})-[:MENTIONS]->(e:Entity {user_id:$uid})
                RETURN e, 0 AS named
            }
            WITH e, max(named) AS direct
            CALL (e) {
                RETURN e AS neighbor, 0 AS via
                UNION ALL
                MATCH (e)-[r]-(neighbor:Entity {user_id:$uid})
                WHERE type(r) IN $kinds
                RETURN DISTINCT neighbor, 1 AS via
            }
            WITH neighbor, max(CASE WHEN via = 0 THEN direct ELSE 0 END) AS named,
                 max(via) AS linked, 1 - min(via) AS anchor
            WITH neighbor, named, linked, anchor,
                 COUNT { (:Atom {user_id:$uid})-[:MENTIONS]->(neighbor) } AS frequency
            MATCH (other:Atom {user_id:$uid})-[:MENTIONS]->(neighbor)
            WHERE NOT other.id IN $exclude
            WITH other, max(named) AS exact, max(linked) AS related,
                 sum(anchor) AS shared, sum(1.0 / frequency) AS specificity
            RETURN other.id AS id
            ORDER BY exact DESC, related DESC, shared DESC, specificity DESC, id
            LIMIT $limit
        """, uid=user_id, entities=list(entities), seeds=atom_ids[:10],
            kinds=sorted(RELATIONS), exclude=atom_ids, limit=limit)]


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


def delete_guest(user_id: int):
    with get_driver().session() as session:
        session.run("""
            MATCH (n {user_id: $uid})
            WHERE n:Note OR n:Atom OR n:Entity
            DETACH DELETE n
        """, uid=user_id).consume()
