"""Guest limits share the transaction that accepts a note or chat."""
import os
from datetime import datetime, timedelta, timezone

from fastapi import HTTPException
from sqlalchemy import case
from sqlalchemy.dialects.postgresql import insert

if __package__:
    from .models import DemoUsage, Note
else:
    from models import DemoUsage, Note


LIFETIME = timedelta(hours=24)
MAX_NOTES = 30
MAX_QUESTIONS = 20
MAX_WRITES = 30
DAILY_JOBS = int(os.getenv("DEMO_DAILY_JOBS", "500"))
DAILY_GUESTS = int(os.getenv("DEMO_DAILY_GUESTS", "200"))


def now():
    return datetime.now(timezone.utc)


def daily_limit(detail):
    current = now()
    reset = (current + timedelta(days=1)).replace(hour=0, minute=0, second=0)
    raise HTTPException(429, detail + " Try again after midnight UTC.",
                        headers={"Retry-After": str(int((reset - current).total_seconds()))})


def reserve_total(db, kind, limit):
    # One atomic upsert per category, including the first request after midnight.
    day = now().date()
    same_day = DemoUsage.day == day
    stmt = insert(DemoUsage).values(kind=kind, day=day, count=1)
    result = db.execute(stmt.on_conflict_do_update(
        index_elements=["kind"],
        set_={"day": day, "count": case((same_day, DemoUsage.count + 1), else_=1)},
        where=(~same_day | (DemoUsage.count < limit))))
    if limit < 1 or not result.rowcount:
        daily_limit(f"The demo has reached its daily limit for {kind}.")


def reserve_job(db, *, question=False, creating=False):
    guest = db.info.get("guest")
    if guest is None:
        return
    if creating:
        total = db.query(Note).filter(Note.user_id == guest.id,
                                      Note.pending_sync.is_distinct_from("delete")).count()
        if total >= MAX_NOTES:
            raise HTTPException(429, f"You can keep {MAX_NOTES} notes. Delete one to make room.")
    today = now().date()
    if guest.usage_day != today:
        guest.usage_day = today
        guest.questions = guest.writes = 0
    if question:
        if guest.questions >= MAX_QUESTIONS:
            daily_limit(f"You’ve used your {MAX_QUESTIONS} daily questions.")
        guest.questions += 1
    else:
        if guest.writes >= MAX_WRITES:
            daily_limit(f"You’ve used your {MAX_WRITES} daily saves, edits and retries.")
        guest.writes += 1
    reserve_total(db, "AI requests", DAILY_JOBS)
