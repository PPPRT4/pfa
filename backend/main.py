import os
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text

try:
    from .routes import notes_routes, auth_routes
except ImportError:
    from routes import notes_routes, auth_routes

if __package__:
    from . import starter
    from .database import engine
    from .limits import RateLimit
    from .ingestion import start_worker
else:
    import starter
    from database import engine
    from limits import RateLimit
    from ingestion import start_worker


@asynccontextmanager
async def lifespan(app):
    if app.dependency_overrides.get(notes_routes.get_db):
        yield
        return
    if os.getenv("PUBLIC_DEMO") == "true":
        starter.embeddings()
    stop, thread = start_worker()
    try:
        yield
    finally:
        stop.set()
        thread.join(timeout=3)


app = FastAPI(lifespan=lifespan)
if os.getenv("PUBLIC_DEMO") == "true":
    app.middleware("http")(RateLimit())

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:3000",
        "http://127.0.0.1:3000",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth_routes.router)
app.include_router(notes_routes.router)


@app.get("/")
def root():
    return {"message": "app running"}


@app.get("/ready")
def ready():
    from ai import neo4j, notes_ai

    try:
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))
        notes_ai.client().heartbeat()
        neo4j.get_driver().verify_connectivity()
    except Exception as exc:
        raise HTTPException(503, "Storage unavailable") from exc
    return {"ready": True}
