import logging
import sys
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

if __package__ == "backend.routes":
    from ..auth import current_user_id
    from ..database import get_db
    from ..models import Note
    from ..schemas import PromptRequest, NoteCreate, NoteUpdate
else:
    from auth import current_user_id
    from database import get_db
    from models import Note
    from schemas import PromptRequest, NoteCreate, NoteUpdate

# Support uvicorn main:app from backend/ as well as backend.main:app.
root = str(Path(__file__).resolve().parents[2])
if root not in sys.path:
    sys.path.append(root)

from Langgraph_agent.langgraph_agent import build_graph
from ai.note_analyzer import analyze_note
from ai import neo4j, notes_ai

router = APIRouter()
graph_app = build_graph()
logger = logging.getLogger(__name__)


def owned_notes(db, user_id):
    return db.query(Note).filter_by(user_id=user_id)


def sync_note(db, user_id, note_id):
    # Serialize retries with edits. A crash leaves the committed action for replay.
    note = (owned_notes(db, user_id).filter_by(id=note_id)
            .populate_existing().with_for_update().first())
    if not note or not note.pending_sync:
        db.commit()
        return True
    deleting = note.pending_sync == "delete"
    try:
        if deleting:
            notes_ai.delete_note(user_id, note.id)
        else:
            notes_ai.upsert_note(user_id, note.id, note.analysis["atomic_note"], note.topic)
        neo4j.replace_note(user_id, note.id, None if deleting else note.analysis)
    except Exception as exc:
        db.rollback()
        logger.warning("Index sync pending for note %s (%s)", note_id, type(exc).__name__)
        return False

    if deleting:
        db.delete(note)
    else:
        note.pending_sync = None
    db.commit()
    return True


def retry_pending(db, user_id):
    pending = (owned_notes(db, user_id).filter(Note.pending_sync.isnot(None))
               .with_entities(Note.id).all())
    for (note_id,) in pending:
        if not sync_note(db, user_id, note_id):
            return False
    return True


def serialize_note(note):
    analysis = note.analysis or {}
    return {
        "id": note.id,
        "title": note.title,
        "content": note.content,
        "topic": note.topic,
        "createdAt": note.created_at.isoformat(),
        "apiStatus": "pending" if note.pending_sync else "success",
        "aiResult": {
            "type": note.topic,
            "summary": analysis.get("atomic_note", note.content),
            "keywords": analysis.get("entities", []),
        },
    }


def save_note(db, note, content):
    analysis = analyze_note(content)
    note.content = content
    note.title = analysis["title"]
    note.topic = analysis["topic"]
    note.analysis = analysis
    note.pending_sync = "upsert"
    db.add(note)
    db.commit()


@router.post("/add-note")
def add_note(payload: NoteCreate, db: Session = Depends(get_db),
             user_id: int = Depends(current_user_id)):
    key = str(payload.request_id) if payload.request_id else None
    matching = owned_notes(db, user_id).filter_by(request_id=key)
    note = matching.first() if key else None
    if not note:
        note = Note(user_id=user_id, request_id=key)
        try:
            save_note(db, note, payload.content)
        except IntegrityError:
            # Another submission of this draft may have won the insert race.
            db.rollback()
            note = matching.first() if key else None
            if not note:
                raise
    if note.content != payload.content or note.pending_sync == "delete":
        raise HTTPException(409, "Request ID already used")
    if note.pending_sync:
        sync_note(db, user_id, note.id)
    return {"status": "success", "data": {**note.analysis, **serialize_note(note)}}


@router.get("/notes")
def list_notes(db: Session = Depends(get_db), user_id: int = Depends(current_user_id)):
    retry_pending(db, user_id)
    notes = owned_notes(db, user_id).filter(Note.pending_sync.is_distinct_from("delete"))
    return [serialize_note(n) for n in notes.order_by(Note.created_at.desc())]


def note_for_write(db, user_id, note_id):
    note = owned_notes(db, user_id).filter_by(id=note_id).with_for_update().first()
    if not note or note.pending_sync == "delete":
        raise HTTPException(404, "Note not found")
    return note


@router.delete("/notes/{note_id}")
def delete_note(note_id: int, db: Session = Depends(get_db), user_id: int = Depends(current_user_id)):
    note = note_for_write(db, user_id, note_id)
    note.pending_sync = "delete"
    db.commit()
    synced = sync_note(db, user_id, note_id)
    return {"status": "deleted" if synced else "pending"}


@router.put("/notes/{note_id}")
def update_note(note_id: int, payload: NoteUpdate, db: Session = Depends(get_db),
                user_id: int = Depends(current_user_id)):
    note = note_for_write(db, user_id, note_id)
    save_note(db, note, payload.content)
    sync_note(db, user_id, note_id)
    return serialize_note(note)


@router.post("/chat")
def get_chat_result(payload: PromptRequest, db: Session = Depends(get_db),
                    user_id: int = Depends(current_user_id)):
    if not retry_pending(db, user_id):
        raise HTTPException(503, "Note indexing is pending. Please try again shortly.")
    db.commit()
    try:
        result = graph_app.invoke({"query": payload.prompt, "user_id": user_id})
        return {"answer": result.get("answer", "No answer")}
    except Exception as exc:
        logger.warning("Chat unavailable (%s)", type(exc).__name__)
        raise HTTPException(503, "Chat unavailable. Please try again shortly.") from exc
