"""Server-only provider configuration and Wiro's OpenAI-compatible gateway."""
import os
import atexit
from functools import lru_cache
from pathlib import Path

import httpx
from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parents[1] / ".env")
WIRO_URL = "https://llm.wiro.ai/v1"
http = httpx.Client(limits=httpx.Limits(keepalive_expiry=30))
atexit.register(http.close)


def setting(key):
    value = os.getenv(key, "").strip()
    if not value:
        raise RuntimeError(f"Missing {key}")
    return value


def positive_limit(name, default):
    value = int(os.getenv(name, default))
    if value < 1:
        raise ValueError(f"{name} must be positive")
    return value


VECTOR_TOP_K = positive_limit("VECTOR_TOP_K", 50)
GRAPH_TOP_K = positive_limit("GRAPH_TOP_K", 30)
RERANK_TOP_K = positive_limit("RERANK_TOP_K", 10)
ANSWER_MAX_SOURCES = positive_limit("ANSWER_MAX_SOURCES", 5)


def wiro_headers():
    key = setting("WIRO_API_KEY")
    secret = os.getenv("WIRO_API_SECRET", "").strip()
    return {"Authorization": "Bearer " + (f"{key}:{secret}" if secret else key)}


@lru_cache(maxsize=4)
def output_format(model: str, schema):
    response = http.get(f"{WIRO_URL}/models/{model}", headers=wiro_headers(), timeout=10)
    caps = response.raise_for_status().json()["capabilities"]
    modes = caps.get("structured_output_modes", [])
    if "json_schema" in modes:
        return {"type": "json_schema", "json_schema": {
            "name": schema.__name__, "schema": schema.model_json_schema(),
            "strict": bool(caps.get("strict_json_schema"))}}
    if "json_object" in modes:
        return {"type": "json_object"}
    raise RuntimeError("WIRO_MODEL must support structured output")


def complete(prompt, *, system=None, schema=None, model=None):
    model = model or setting("WIRO_MODEL")
    messages = []
    body = {"model": model, "messages": messages}
    if schema:
        body["response_format"] = output_format(model, schema)
        if body["response_format"]["type"] == "json_object":
            system = (system or "") + f"\nUse this JSON schema: {schema.model_json_schema()}"
    if system:
        messages.append({"role": "system", "content": system})
    messages.append({"role": "user", "content": prompt})
    response = http.post(f"{WIRO_URL}/chat/completions", json=body,
                          headers=wiro_headers(), timeout=40)
    content = response.raise_for_status().json()["choices"][0]["message"]["content"]
    if not isinstance(content, str) or not content.strip():
        raise ValueError("Wiro returned no content")
    return schema.model_validate_json(content) if schema else content.strip()
