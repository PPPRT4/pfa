"""Fictional starter notes. Each guest owns separate rows, atoms and indexes."""
import json
from functools import lru_cache
from pathlib import Path

from ai.memory import Analysis
from ai.providers import setting

if __package__:
    from .models import Note
else:
    from models import Note


FOLDER = Path(__file__).with_name("samples")
TYPES = {
    "Lina": "Person", "Sami": "Person", "Old Port": "Place",
    "Cedar Press": "Organization", "Atlas Lab": "Organization",
    "Harbor photo show": "Project", "Fishermen portraits": "Project",
    "Harbor invitations": "Project",
}


@lru_cache
def examples():
    rows = json.loads((FOLDER / "harbor.json").read_text())
    result = []
    for title, topic, text, source, relation, target in rows:
        atom = {
            "text": text, "evidence": text, "type": "Fact" if topic == "Research" else topic,
            "entities": [{"name": name, "type": TYPES.get(name, "Other")} for name in (source, target)],
            "relationships": [{"source": source, "type": relation, "target": target}],
        }
        result.append(Analysis(title=title, topic=topic, summary=text, atoms=[atom]))
    return result


@lru_cache
def embeddings():
    asset = json.loads((FOLDER / "embeddings.json").read_text())
    if asset["model"] != setting("VOYAGE_MODEL"):
        raise ValueError("Regenerate the starter embeddings for VOYAGE_MODEL")
    vectors = asset["vectors"]
    if any(len(vectors.get(item.summary, [])) != 1024 for item in examples()):
        raise ValueError("Regenerate the starter embeddings for harbor.json")
    return vectors


def cached_vectors(atoms):
    if len(atoms) == 1 and any(a.summary == atoms[0]["text"] for a in examples()):
        return [embeddings()[atoms[0]["text"]]]
    return None


def add_notes(db, user_id):
    notes = [Note(user_id=user_id, title=item.title, topic=item.topic, content=item.summary,
                  processing_status="pending", pending_sync="upsert") for item in examples()]
    db.add_all(notes)
    db.flush()
    for note, item in zip(notes, examples()):
        note.analysis = item.for_note(note.content, note.id, note.revision)
