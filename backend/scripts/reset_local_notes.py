"""Explicit development reset. Stop the API first. Preview unless --apply is supplied."""
import argparse
import os
import re
from pathlib import Path
from urllib.parse import urlsplit

import chromadb
from sqlalchemy import text

from backend.database import engine
from ai import neo4j, notes_ai


def reset(apply):
    local = {"127.0.0.1", "localhost"}
    url = engine.url
    graph = urlsplit(neo4j.normalize_uri(os.getenv("NEO4J_URI")))
    if (url.host not in local or url.database != "pfa_db" or url.port not in (None, 5432)
            or url.query or graph.hostname not in local or graph.port != 7687):
        raise SystemExit("Expected the local pfa_db development stack")

    stores = [("chroma", notes_ai.client())]
    root = Path(__file__).resolve().parents[2]
    for folder in (root / "ai/chroma_db", root / "backend/chroma_db"):
        if (folder / "chroma.sqlite3").exists() and folder.resolve() == folder:
            stores.append((folder.name + " in " + folder.parent.name,
                           chromadb.PersistentClient(path=str(folder))))

    with engine.begin() as db, neo4j.get_driver().session() as session:
        if apply:
            db.execute(text("LOCK TABLE notes IN ACCESS EXCLUSIVE MODE"))
        print("Accounts retained:", db.scalar(text("SELECT count(*) FROM users")))
        print("PostgreSQL notes:", db.scalar(text("SELECT count(*) FROM notes")))
        labels = {"Note", "Atom", "Entity", "Topic", "Tag"}
        found = session.run("MATCH (n) RETURN DISTINCT labels(n) AS labels").data()
        if any(not row["labels"] or not set(row["labels"]) <= labels for row in found):
            raise SystemExit("Unknown graph labels. Refusing to reset a shared graph.")
        print("Neo4j note graph nodes:", session.run("MATCH (n) RETURN count(n)").single()[0])
        for name, store in stores:
            for item in store.list_collections():
                if re.fullmatch(r"notes|user-\d+-(notes|atoms-v1)", item.name):
                    print(name, item.name, item.count())
                    if apply:
                        store.delete_collection(item.name)
        if apply:
            session.run("MATCH (n) WHERE n:Note OR n:Atom OR n:Entity OR n:Topic OR n:Tag "
                        "DETACH DELETE n").consume()
            db.execute(text("DELETE FROM notes"))
            print("Cleared local notes and indexes.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply", action="store_true", help="Delete all development notes and their indexes")
    reset(parser.parse_args().apply)
