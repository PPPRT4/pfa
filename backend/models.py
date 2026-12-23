from sqlalchemy import Date, JSON, Column, Integer, String, DateTime, ForeignKey, UniqueConstraint, func

try:
    from .database import Base
except ImportError:
    from database import Base

class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    username = Column(String, index=True, nullable=False)
    email = Column(String, unique=True, index=True, nullable=False)
    hashed_password = Column(String, nullable=False)
    guest_seen = Column(DateTime(timezone=True), index=True)
    usage_day = Column(Date)
    questions = Column(Integer, nullable=False, default=0)
    writes = Column(Integer, nullable=False, default=0)


class DemoUsage(Base):
    __tablename__ = "demo_usage"

    kind = Column(String, primary_key=True)
    day = Column(Date, nullable=False)
    count = Column(Integer, nullable=False)


class Note(Base):
    __tablename__ = "notes"
    __table_args__ = (UniqueConstraint("user_id", "request_id", name="uq_note_request"),)

    # Pre-authentication notes remain unassigned until ownership is verified.
    user_id = Column(Integer, ForeignKey("users.id"), index=True)
    request_id = Column(String(36))
    import_info = Column(JSON)
    analysis = Column(JSON)
    pending_sync = Column(String(6))
    revision = Column(Integer, nullable=False, default=1)
    processing_status = Column(String(12), nullable=False, default="legacy")
    attempts = Column(Integer, nullable=False, default=0)
    retry_at = Column(DateTime(timezone=True))

    id = Column(Integer, primary_key=True, index=True)
    title = Column(String, nullable=False)
    content = Column(String, nullable=False)
    topic = Column(String, nullable=False, default="Idea")
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
