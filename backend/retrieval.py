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
