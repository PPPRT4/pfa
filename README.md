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
5. Results are synthesized by the agent and returned to the user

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
- Semantic embeddings via ChromaDB
- Evaluation and tracing with LangSmith
- Full-stack implementation (FastAPI + React)

## Requirements ✅
- Python 3.10+
- Node.js 18+
- Docker and Docker Compose

## Setup Instructions 🛠️

### 1. Configure and start infrastructure services

For a fresh installation, copy `.env.exemple` to `.env` in the repository root. Set
`GROQ_API_KEY` and generate a private `SECRET_KEY` with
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
- GEMINI_API_KEY
- GROQ_API_KEY
- LANGCHAIN_TRACING_V2
- LANGSMITH_ENDPOINT
- LANGSMITH_API_KEY
- LANGSMITH_PROJECT

### Frontend (sb-v3/.env)
- REACT_APP_API_URL

## API Usage Examples 🔌

Register with a username, email and password (eight characters minimum) in the UI.
For API clients, `POST /register` accepts the same three fields. Send email and password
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

### Synchronization

PostgreSQL records edits and pending index work together. The API then updates
ChromaDB and Neo4j. If an index is unavailable, the saved note has `apiStatus`
set to `pending`. Deleted notes disappear from the list immediately. Their rows
are removed once both indexes are cleared. Listing notes or requesting chat
retries pending work for that account. Chat returns HTTP 503 if the indexes
still need repair. No background worker is required.

Use `GET /notes`, `PUT /notes/{id}` with a `content` field, `DELETE /notes/{id}`,
and `POST /chat` with a `prompt` field. The running server exposes the schema at
`http://localhost:8000/docs`.

### Tests

With the backend dependencies installed, run from the repository root.

```bash
python -m pip install pytest httpx
python -m pytest backend/tests
cd sb-v3
npm test -- --watchAll=false --runInBand
```

### Evaluation
Run LangSmith evaluation pipeline:

```bash
python Langgraph_agent/run_eval.py
```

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
