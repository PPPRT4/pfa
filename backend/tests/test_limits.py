from fastapi import FastAPI
from fastapi.testclient import TestClient

from backend.limits import RateLimit


def test_minute_limits_are_separate_by_ip_and_route():
    app = FastAPI()
    limiter = RateLimit()
    app.middleware("http")(limiter)

    @app.post("/{path}")
    def route(path: str):
        return {}

    with TestClient(app) as client, TestClient(app, client=("other", 50)) as other:
        for _ in range(10):
            assert client.post("/chat").status_code == 200
        limited = client.post("/chat", headers={"X-Forwarded-For": "other"})
        assert limited.status_code == 429 and int(limited.headers["retry-after"]) > 0
        assert other.post("/chat").status_code == 200
        assert client.post("/guest").status_code == 200
        limiter.reset = 0
        assert client.post("/chat").status_code == 200
