"""Use only current, fully indexed SQL revisions as sources for chat and the map."""
from itertools import zip_longest

from ai import neo4j, notes_ai
from ai.providers import GRAPH_TOP_K, VECTOR_TOP_K

if __package__:
    from .database import SessionLocal
    from .models import Note
else:
    from database import SessionLocal
    from models import Note


def ready_notes(db, user_id):
    if user_id is None:
        raise ValueError("An owner is required")
    return db.query(Note).filter_by(user_id=user_id, processing_status="completed", pending_sync=None)


def current_atoms(db, user_id, ids):
    note_ids = {int(a.split(":")[0]) for a in ids if a.split(":")[0].isdigit()}
    notes = ready_notes(db, user_id).filter(Note.id.in_(note_ids))
    return {a["id"]: (n, a) for n in notes for a in n.analysis["atoms"] if a["id"] in ids}


def retrieve(user_id, queries, *, vector_limit=VECTOR_TOP_K, graph_limit=GRAPH_TOP_K):
    with SessionLocal() as db:
        if not ready_notes(db, user_id).with_entities(Note.id).first():
            return []
    entities = neo4j.match_entities(user_id, queries[0])
    hits = notes_ai.search_atoms(user_id, queries, limit=vector_limit)
    with SessionLocal() as db:
        valid = current_atoms(db, user_id, hits)
    seeds = [i for i in hits if i in valid]
    neighbors = neo4j.expand(user_id, seeds, entities=entities, limit=graph_limit)
    # Interleave the two rankings so a reranker outage cannot hide all graph hits.
    candidates = list(dict.fromkeys(key for pair in zip_longest(seeds, neighbors)
                                    for key in pair if key is not None))
    with SessionLocal() as db:
        sources = current_atoms(db, user_id, candidates)
        docs = {}
        for key in candidates:
            if key not in sources:
                continue
            note, _ = sources[key]
            if note.id not in docs:
                docs[note.id] = {"id": note.id, "title": note.title, "revision": note.revision,
                                 "content": note.content, "written": note.created_at.date().isoformat(), "matches": []}
            docs[note.id]["matches"].append({"atomId": key, "distance": hits.get(key)})
        return list(docs.values())


def knowledge_graph(db, user_id):
    """Collapse atom nodes into evidence attached to each visible edge."""
    nodes, links, sources = {}, {}, {}
    for note in ready_notes(db, user_id):
        node_id = f"note-{note.id}"
        nodes[node_id] = {"id": node_id, "noteId": note.id, "revision": note.revision}
        for atom in note.analysis["atoms"]:
            sources[atom["id"]] = note.id
    db.commit()

    def entity(item):
        key = f"entity-{item['type']}-{item['key']}"
        nodes[key] = {"id": key, "label": item["name"], "type": item["type"]}
        return key

    def connect(source, kind, target, atom_id):
        key = (source, kind, target)
        link = links.setdefault(key, {"source": source, "kind": kind, "target": target, "sources": []})
        ref = {"noteId": sources[atom_id], "atomId": atom_id}
        if ref not in link["sources"]:
            link["sources"].append(ref)

    for row in neo4j.graph_rows(user_id, list(sources)):
        aid = row["atomId"]
        if aid not in sources or row["noteId"] != str(sources[aid]) or not row["source"]:
            continue
        source = entity(row["source"])
        connect(f"note-{sources[aid]}", "MENTIONS", source, aid)
        if row["kind"]:
            connect(source, row["kind"], entity(row["target"]), aid)
    return {"nodes": list(nodes.values()), "links": list(links.values())}
