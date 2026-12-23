# PFA - Agentic Second Brain 🧠

## Overview 🔎
PFA (Personal Future Assistant) is an agentic second-brain system designed to store, connect, and retrieve personal knowledge using a hybrid architecture.

It combines:
- Neo4j for graph-based memory and relationships 🕸️
- ChromaDB for vector-based semantic search 🔎
- LangGraph for agent orchestration 🧭
- LangSmith for evaluation and tracing 📊
- FastAPI as the backend service ⚡
- React as the frontend interface ⚛️

The system enables users to store notes, query them semantically, and retrieve context using an LLM-driven agent that leverages both structured (graph) and unstructured (vector) memory.

## System Architecture 🏛️
1. User interacts via React frontend
2. Requests are handled by FastAPI backend
3. LangGraph agent processes queries
4. Retrieval happens via:
   - ChromaDB (semantic similarity search)
   - Neo4j (graph relationships)
5. PostgreSQL supplies current, owner-verified source notes for the matched memories
6. Wiro answers from these notes and their directed relationships

### 🏗️ Architecture
```
              ┌────────────────────┐
              │   React Frontend   │
              └─────────┬──────────┘
                        │
                        ▼
              ┌────────────────────┐
              │  FastAPI Backend   │
              └─────────┬──────────┘
                        │
                        ▼
              ┌────────────────────┐
              │   LangGraph Agent  │
              └──────┬──────┬──────┘
                     │      │
           ┌─────────┘      └─────────────────┐
           ▼                                  ▼
    ┌──────────────┐                    ┌──────────────┐
    │   ChromaDB   │                    │    Neo4j     │
    │ (Vector DB)  │                    │ (Graph DB)   │
    └──────────────┘                    └──────────────┘
```

## Features ✨
- Note ingestion and storage
- Hybrid search (vector + graph)
- Agentic reasoning using LangGraph
- Persistent knowledge graph with Neo4j
- Per-atom Voyage embeddings stored in ChromaDB
- Evaluation and tracing with LangSmith
- Full-stack implementation (FastAPI + React)

## Requirements ✅
- Python 3.10+
- Node.js 18+
- Docker and Docker Compose

## Setup Instructions 🛠️

### 1. Configure and start infrastructure services

For a fresh installation, copy `.env.exemple` to `.env` in the repository root. Set
`WIRO_API_KEY`, `WIRO_API_SECRET` (for signature projects), `WIRO_MODEL`,
`VOYAGE_API_KEY`, `VOYAGE_MODEL` and `VOYAGE_RERANK_MODEL`. Generate a private `SECRET_KEY` with
`python -c "import secrets; print(secrets.token_urlsafe(48))"`. Use the same values
in `backend/.env` if that file already exists. Changing the signing key expires existing logins.

Run the required databases and services:

```bash
docker compose up -d
```

This initializes Neo4j, Postgres, and supporting services defined in the compose file.

### 2. Backend setup
Navigate to the backend directory and install dependencies:

```bash
cd backend

python -m venv .venv
source .venv/bin/activate  # Windows: .venv\Scripts\activate

pip install -r requirements.txt

alembic upgrade head

uvicorn main:app --reload
```

Migration `20261223_0002` preserves existing notes without assigning them to an
account. They stay hidden from the application until ownership is established.
For a verified owner, assign the note's `user_id` in PostgreSQL and save it through
the edit form to rebuild its private indexes. The original unscoped indexes remain
outside authenticated search.

Backend will run at:
http://localhost:8000

### 3. Frontend setup
Navigate to the frontend directory:

```bash
cd sb-v3

npm install
npm start
```

Frontend will run at:
http://localhost:3000

## Environment Variables ⚙️

### Backend (.env or backend/.env)
- SECRET_KEY (at least 32 random characters)
- DATABASE_URL
- POSTGRES_DB
- POSTGRES_USER
- POSTGRES_PASSWORD
- NEO4J_URI
- NEO4J_USERNAME
- NEO4J_PASSWORD
- NEO4J_TRANSPORT
- NEO4J_MCP_SERVER_HOST
- NEO4J_MCP_SERVER_PORT
- WIRO_API_KEY, WIRO_API_SECRET, WIRO_MODEL
- VOYAGE_API_KEY, VOYAGE_MODEL, VOYAGE_RERANK_MODEL
- VECTOR_TOP_K, GRAPH_TOP_K, RERANK_TOP_K, ANSWER_MAX_SOURCES
- LANGCHAIN_TRACING_V2
- LANGSMITH_ENDPOINT
- LANGSMITH_API_KEY
- LANGSMITH_PROJECT

### Frontend (sb-v3/.env)
- REACT_APP_API_URL

## API Usage Examples 🔌

On `main-demo`, the walkthrough at `/` works without a backend. **Open Second Brain**
takes visitors to `/notes` and starts a guest session using `POST /guest` with
an empty JSON object. Saving notes, viewing the graph and asking questions use
the real API. Use sample data because indexing and chat call external providers.

The guest cookie lasts 30 days from the last session request. Visitors sharing a
browser profile share the notebook. Clearing or losing the cookie removes access
without deleting server data. Host the UI and API on the same site over HTTPS
for deployment, for example with a reverse proxy and `REACT_APP_API_URL=/api`.
Serve the frontend entry point on direct visits to `/notes`. Restrict public
access or set usage limits before sharing a URL backed by paid provider keys.

For API clients, `POST /register` accepts a username, email and password
(eight characters minimum). Send email and password
to `POST /login` and use the returned `access_token` as a bearer token for notes and chat.
Tokens expire in one hour. The browser keeps drafts per account in the current tab
until saved, explicitly discarded, or the tab is closed.

### Add a note

Set `PFA_TOKEN` to your token. Reuse the same UUID when retrying an unchanged draft.
A new UUID represents a new note.

```bash
curl -X POST http://localhost:8000/add-note \
  -H "Authorization: Bearer $PFA_TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"content":"Read Atomic Habits this weekend","request_id":"0d127487-2944-46b2-8c06-9dcb84b18ea6"}'
```

### Processing and retrieval

PostgreSQL saves the original note immediately. The FastAPI worker calls Wiro for a
structured extraction, validates each atom against its source and batches the atom
texts into a Voyage embedding request. Chroma stores one vector per atom. Neo4j
stores Note → Atom → Entity paths and relationships with source IDs. Select a
relationship in the Knowledge view to read its evidence.

The original note and relevant chat evidence go to Wiro. Voyage receives atom texts
and search queries for embedding and candidate note texts for reranking. Both services can incur charges. Use the root `.env` for
the model settings. The Wiro model must support structured JSON and the Voyage
model must support 1,024 dimensions. Changing embedding spaces requires reindexing.

A note is searchable only when both indexes match its current revision. The worker
retries transient failures after 5, 10 and 20 seconds. Expired processing claims
are picked up after five minutes. Click **Retry indexing** on a failed note to
resume. Deletion hides a note immediately and retries cleanup until both indexes
are clear. Legacy notes are preserved without uploading them during migration.
Saving an edit starts a new revision.

### Ask notes

Chat uses the current message and completed notes from the signed-in account.
It has no web search or general-knowledge answer path. A statement in the current
message can support an answer even when the notebook is empty.

| Root environment setting | Default | Purpose |
|---|---|---|
| `VECTOR_TOP_K` | 50 | Closest Chroma atoms |
| `GRAPH_TOP_K` | 30 | Additional one-hop matches from named entities and the ten best vector hits |
| `VOYAGE_RERANK_MODEL` | `rerank-3-lite` | Voyage model for ordering original notes |
| `RERANK_TOP_K` | 10 | Maximum distinct notes offered to Wiro |
| `ANSWER_MAX_SOURCES` | 5 | Maximum evidence excerpts per answer |

PostgreSQL verifies ownership and current revisions. The service interleaves graph
and vector matches and groups them by note. If there are more than ten notes at
the default settings, Voyage reranks them in one request. A failed rerank uses the
first ten verified candidates. Changing these limits requires a server restart.
The graph queries use Neo4j 5.23 or later.

Wiro selects statements and classifies the answer. The server checks source IDs,
revisions and item text, then displays original excerpts. Select a source to see
the passage highlighted in its note. A partial answer explains what is missing.
A source can be genuine yet irrelevant, so check the cited context. Provider
errors leave the question editable. No reindexing or database reset is required.

Use `GET /notes`, `PUT /notes/{id}` with a `content` field, `DELETE /notes/{id}`,
`POST /notes/{id}/retry`, `GET /graph` and `POST /chat` with a `prompt` field.
The running server exposes the schema at `http://localhost:8000/docs`.

### Local development reset

Stop the local API, then run `python -m backend.scripts.reset_local_notes` from
the repository root to preview the affected stores. Adding `--apply` permanently
removes **all accounts' notes**, unassigned notes and the app's note indexes on
the local development stack. User accounts remain intact. This is a separate
manual maintenance command. Startup and migrations never run it.

### Tests

With the backend dependencies installed, run from the repository root.

```bash
python -m pip install pytest httpx
python -m pytest backend/tests
cd sb-v3
npm test -- --watchAll=false --runInBand
```

For a database integration test, have Docker images `postgres:15` and
`neo4j:5.26-community` available locally and run
`python -m backend.scripts.check_ingestion`. The test uses temporary containers,
in-memory Chroma and synthetic provider responses.

### Evaluation

Use the [Yasmine benchmark](benchmarks/README.md) for the full ingestion and
chat pipeline. It uses a fictional notebook, an independent Wiro judge, local
checks and optional LangSmith export. Measured runs use disposable databases.
The demo uses separate guest notebooks. Use the main-dev interface to sign into the benchmark account.

## Project Structure 🗂️
```
ai/               # Embeddings, ChromaDB, Neo4j utilities
backend/          # FastAPI backend, routes, models, migrations
Langgraph_agent/  # Agent logic and evaluation pipeline
mcp/              # MCP server / vector-related assets
sb-v3/            # React frontend application
seed/             # Seed scripts for initializing data
```

## Notes 📝
- The system is designed for extensibility, allowing new memory types and retrieval strategies.
- Neo4j and ChromaDB work together to provide both relational and semantic context.
- LangGraph handles multi-step reasoning and tool use for retrieval and synthesis.
