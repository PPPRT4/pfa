"""Run from the repo root with python -m backend.scripts.embed_samples."""
import json
from pathlib import Path

from ai.notes_ai import embed
from ai.providers import setting

folder = Path(__file__).resolve().parents[1] / "samples"
texts = [row[2] for row in json.loads((folder / "everyday.json").read_text())]
vectors = embed(texts, "document")
asset = {"model": setting("VOYAGE_MODEL"), "vectors": {
    text: [round(v, 8) for v in vec] for text, vec in zip(texts, vectors, strict=True)
}}
(folder / "embeddings.json").write_text(json.dumps(asset, separators=(",", ":")) + "\n")
