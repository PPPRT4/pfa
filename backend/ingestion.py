"""Durable jobs live on the note row. External model calls never hold row locks."""
import logging
from time import monotonic
from datetime import datetime, timedelta, timezone
from threading import Event, Thread

import httpx
from sqlalchemy import or_

if __package__:
    from .database import SessionLocal
    from . import guests, starter
    from .models import Note, User
else:
    from database import SessionLocal
    import guests, starter
    from models import Note, User

from ai import neo4j, notes_ai
from ai.note_analyzer import analyze_note

logger = logging.getLogger(__name__)


def enqueue(note, operation="upsert"):
    note.pending_sync = operation
    note.processing_status = "pending"
    note.attempts = 0
    note.retry_at = None


def index_note(note, vectors):
    notes_ai.upsert_note(note.user_id, note.id, note.revision, note.analysis, vectors)
    neo4j.replace_note(note.user_id, note.id, note.analysis, note.revision)
    note.pending_sync = note.retry_at = None
    note.processing_status = "completed"


def index_starter_notes(db, user_id):
    # SQL was committed first. Failed or interrupted work remains in the normal queue.
    try:
        notes = db.query(Note).filter_by(user_id=user_id, processing_status="pending",
                                        revision=1).with_for_update(skip_locked=True).all()
        for note in notes:
            index_note(note, [starter.embeddings()[note.content]])
        db.commit()
    except Exception as exc:
        db.rollback()
        logger.warning("Starter indexing deferred (%s)", type(exc).__name__)


def process_next(session_factory=SessionLocal):
    now = datetime.now(timezone.utc)
    with session_factory() as db:
        note = (db.query(Note).filter(
            Note.user_id.isnot(None), Note.pending_sync.isnot(None),
            Note.processing_status.in_(["pending", "processing"]),
            or_(Note.retry_at.is_(None), Note.retry_at <= now))
            .order_by(Note.id).with_for_update(skip_locked=True).first())
        if not note:
            return False
        note.processing_status = "processing"
        note.attempts += 1
        # A crash leaves an expiring claim. The attempt also fences late workers.
        note.retry_at = now + timedelta(minutes=5)
        uid, nid, rev, attempt = note.user_id, note.id, note.revision, note.attempts
        deleting = note.pending_sync == "delete"
        content, analysis = note.content, note.analysis
        db.commit()

    def current(db):
        return db.query(Note).filter_by(
            id=nid, user_id=uid, revision=rev, attempts=attempt,
            processing_status="processing").with_for_update().first()

    try:
        if not deleting:
            if not analysis:
                analysis = analyze_note(content, nid, rev)
                with session_factory.begin() as db:
                    note = current(db)
                    if not note:
                        return True
                    note.analysis = analysis
                    note.title, note.topic = analysis["title"], analysis["topic"]
            atoms = analysis["atoms"]
            vectors = starter.cached_vectors(atoms) or notes_ai.embed_atoms(atoms)

        # Serialize index replacement with edits and deletes of this note.
        with session_factory.begin() as db:
            note = current(db)
            if not note:
                return True
            if deleting:
                notes_ai.delete_note(uid, nid)
                neo4j.replace_note(uid, nid, None)
                db.delete(note)
            else:
                index_note(note, vectors)
    except Exception as exc:
        code = exc.response.status_code if isinstance(exc, httpx.HTTPStatusError) else None
        logger.warning("Ingestion note=%s revision=%s attempt=%s error=%s status=%s",
                       nid, rev, attempt, type(exc).__name__, code)
        with session_factory.begin() as db:
            note = current(db)
            if note:
                permanent = code is not None and 400 <= code < 500 and code not in (408, 429)
                if not deleting and (permanent or attempt >= 4):
                    note.processing_status = "failed"
                    note.retry_at = None
                else:
                    note.processing_status = "pending"
                    delay = min(300, 5 * 2 ** min(attempt - 1, 6))
                    note.retry_at = datetime.now(timezone.utc) + timedelta(seconds=delay)
    return True


def cleanup_guests(session_factory=SessionLocal):
    expired = (User.hashed_password == "!", User.email.endswith("@guest.invalid"),
               User.guest_seen <= guests.now() - guests.LIFETIME)
    with session_factory() as db:
        ids = [uid for uid, in db.query(User.id).filter(*expired).order_by(User.guest_seen).limit(20)]
    for uid in ids:
        try:
            with session_factory.begin() as db:
                user = db.query(User).filter(User.id == uid, *expired).with_for_update(skip_locked=True).first()
                if not user:
                    continue
                # Fence in-flight indexing. Keep SQL rows until both deletes succeed.
                notes = db.query(Note).filter_by(user_id=uid)
                notes.with_entities(Note.id).with_for_update().all()
                notes_ai.delete_guest(uid)
                neo4j.delete_guest(uid)
                notes.delete(synchronize_session=False)
                db.delete(user)
        except Exception as exc:
            logger.warning("Guest cleanup will retry (%s)", type(exc).__name__)


def start_worker():
    stop = Event()

    def run():
        next_cleanup = 0
        while not stop.is_set():
            try:
                if monotonic() >= next_cleanup:
                    next_cleanup = monotonic() + 60
                    cleanup_guests()
                if process_next():
                    continue
            except Exception as exc:
                logger.warning("Ingestion worker unavailable (%s)", type(exc).__name__)
            stop.wait(2)

    thread = Thread(target=run, daemon=True, name="note-ingestion")
    thread.start()
    return stop, thread
