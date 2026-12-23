import os
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

try:
    from .routes import auth_routes, notes_routes
except ImportError:
    from routes import auth_routes, notes_routes

if __package__:
    from .limits import RateLimit
    from .ingestion import start_worker
else:
    from limits import RateLimit
    from ingestion import start_worker


@asynccontextmanager
async def lifespan(app):
    if app.dependency_overrides.get(notes_routes.get_db):
        yield
        return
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
