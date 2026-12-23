"""Use only current, fully indexed SQL revisions as sources for chat and the map."""
from ai import neo4j, notes_ai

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


def retrieve(user_id, queries):
    hits = notes_ai.search_atoms(user_id, queries)
    with SessionLocal() as db:
        valid = current_atoms(db, user_id, hits)
    seeds = [i for i in hits if i in valid]
    if not seeds:
        return []
    candidates = seeds + neo4j.expand(user_id, seeds)
    rows = neo4j.graph_rows(user_id, candidates)
    with SessionLocal() as db:
        sources = current_atoms(db, user_id, candidates)
        docs = {}
        for key in candidates:
            if key not in sources:
                continue
            note, atom = sources[key]
            lines = docs.setdefault(note.id, [f"Note {note.id} ({note.created_at.date()}): {note.content}"])
            lines.append(f"Memory: {atom['text']}")
            for row in rows:
                if row["atomId"] == key and row["kind"] and row["noteId"] == str(note.id):
                    lines.append(f"{row['source']['name']} {row['kind']} {row['target']['name']}")
        return ["\n".join(lines) for lines in docs.values()]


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
