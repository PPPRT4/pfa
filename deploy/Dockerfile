FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PYTHONPATH=/app
WORKDIR /app
COPY backend/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY backend/*.py backend/alembic.ini ./backend/
COPY backend/migrations/*.py ./backend/migrations/
COPY backend/migrations/versions/*.py ./backend/migrations/versions/
COPY backend/routes/*.py ./backend/routes/
COPY backend/samples/*.json ./backend/samples/
COPY ai/__init__.py ai/memory.py ai/neo4j.py ai/note_analyzer.py ai/notes_ai.py ai/providers.py ./ai/
COPY Langgraph_agent/__init__.py Langgraph_agent/langgraph_agent.py ./Langgraph_agent/
USER 10001:10001
WORKDIR /app/backend
CMD ["sh", "-ec", "alembic upgrade head && exec uvicorn main:app --host 0.0.0.0 --port 8000 --proxy-headers --forwarded-allow-ips='*' --no-access-log"]
