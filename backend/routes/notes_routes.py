import logging
import sys
from pathlib import Path

import httpx
from fastapi import APIRouter, Depends, HTTPException
from langsmith import tracing_context
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

if __package__ == "backend.routes":
    from ..guests import reserve_job
    from ..auth import current_user_id
    from ..database import get_db
    from ..models import Note
    from ..schemas import ChatResponse, PromptRequest, NoteCreate, NoteUpdate
else:
    from guests import reserve_job
    from auth import current_user_id
    from database import get_db
    from models import Note
    from schemas import ChatResponse, PromptRequest, NoteCreate, NoteUpdate

# Support uvicorn main:app from backend/ as well as backend.main:app.
root = str(Path(__file__).resolve().parents[2])
if root not in sys.path:
    sys.path.append(root)

from Langgraph_agent.langgraph_agent import build_graph
if __package__ == "backend.routes":
    from ..ingestion import enqueue
    from .. import retrieval
else:
    from ingestion import enqueue
    import retrieval

router = APIRouter()
graph_app = build_graph(retrieval.retrieve)
logger = logging.getLogger(__name__)


def owned_notes(db, user_id):
    return db.query(Note).filter_by(user_id=user_id)


def serialize_note(note):
    analysis = note.analysis or {}
    atoms = analysis.get("atoms", [])
    keywords = list(dict.fromkeys(e["name"] for a in atoms for e in a["entities"]))
    return {
        "id": note.id, "title": note.title, "content": note.content,
        "topic": note.topic, "createdAt": note.created_at.isoformat(),
        "revision": note.revision, "processingStatus": note.processing_status,
        "apiStatus": "pending" if note.pending_sync else "success",
        "aiResult": {
            "type": note.topic,
            "summary": analysis.get("summary", analysis.get("atomic_note", "")),
            "keywords": keywords or analysis.get("entities", []),
            "atoms": atoms,
        },
    }


def save_note(db, note, content):
    reserve_job(db, creating=note.id is None)
    note.revision = (note.revision or 0) + 1
    note.content = content
    note.title = content.splitlines()[0][:80]
    note.topic = "Idea"
    note.analysis = None
    enqueue(note)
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
    return {"status": "success", "data": serialize_note(note)}


@router.get("/notes")
def list_notes(db: Session = Depends(get_db), user_id: int = Depends(current_user_id)):
    notes = owned_notes(db, user_id).filter(Note.pending_sync.is_distinct_from("delete"))
    result = [serialize_note(n) for n in notes.order_by(Note.created_at.desc(), Note.id.desc())]
    db.commit()
    return result


def note_for_write(db, user_id, note_id):
    note = owned_notes(db, user_id).filter_by(id=note_id).with_for_update().first()
    if not note or note.pending_sync == "delete":
        raise HTTPException(404, "Note not found")
    return note


@router.delete("/notes/{note_id}")
def delete_note(note_id: int, db: Session = Depends(get_db), user_id: int = Depends(current_user_id)):
    note = note_for_write(db, user_id, note_id)
    note.revision += 1
    enqueue(note, "delete")
    db.commit()
    return {"status": "pending"}


@router.put("/notes/{note_id}")
def update_note(note_id: int, payload: NoteUpdate, db: Session = Depends(get_db),
                user_id: int = Depends(current_user_id)):
    note = note_for_write(db, user_id, note_id)
    save_note(db, note, payload.content)
    return serialize_note(note)


@router.post("/notes/{note_id}/retry")
def retry_note(note_id: int, db: Session = Depends(get_db), user_id: int = Depends(current_user_id)):
    note = note_for_write(db, user_id, note_id)
    if note.processing_status != "failed":
        raise HTTPException(409, "Only failed notes can be retried")
    reserve_job(db)
    enqueue(note)
    db.commit()
    return serialize_note(note)


@router.post("/chat", response_model=ChatResponse)
def get_chat_result(payload: PromptRequest, db: Session = Depends(get_db),
                    user_id: int = Depends(current_user_id)):
    reserve_job(db, question=True)
    db.commit()
    try:
        with tracing_context(enabled=False):
            result = graph_app.invoke({"query": payload.prompt, "user_id": user_id})
        reply = ChatResponse.model_validate(result)
    except httpx.HTTPStatusError as exc:
        if exc.response.status_code == 429:
            raise HTTPException(503, "The AI service is busy. Please retry shortly.") from exc
        logger.warning("Chat provider unavailable (%s)", exc.response.status_code)
        raise HTTPException(503, "Chat unavailable. Please try again shortly.") from exc
    except Exception as exc:
        logger.warning("Chat unavailable (%s)", type(exc).__name__)
        raise HTTPException(503, "Chat unavailable. Please try again shortly.") from exc

    # An edit or deletion can finish while the provider is selecting sources.
    citations = [s for s in reply.sources if s.type == "note"]
    if citations:
        ids = {s.noteId for s in citations}
        current = {n.id: n for n in retrieval.ready_notes(db, user_id).filter(Note.id.in_(ids))}
        if any(s.noteId not in current or current[s.noteId].revision != s.revision
               or s.evidence not in current[s.noteId].content for s in citations):
            raise HTTPException(409, "A source changed. Please ask again.")
    return reply


@router.get("/graph")
def get_graph(db: Session = Depends(get_db), user_id: int = Depends(current_user_id)):
    try:
        return retrieval.knowledge_graph(db, user_id)
    except Exception as exc:
        logger.warning("Graph unavailable (%s)", type(exc).__name__)
        raise HTTPException(503, "Knowledge graph unavailable. Please try again shortly.") from exc
