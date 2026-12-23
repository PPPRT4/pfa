"""Register and verify the separate local demo account. Never log its password."""
import json
import os
from pathlib import Path
import secrets

import httpx

ACCOUNT = Path(__file__).parent / "results" / "yasmine-login.json"
BASE = "http://127.0.0.1:8000"


def login():
    ACCOUNT.parent.mkdir(parents=True, exist_ok=True)
    if not ACCOUNT.exists():
        data = dict(username="Yasmine (Benchmark)", email="yasmine.benchmark@example.com",
                    password=secrets.token_urlsafe(24))
        with os.fdopen(os.open(ACCOUNT, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w") as f:
            json.dump(data, f, indent=2)
    data = json.loads(ACCOUNT.read_text())
    if data["email"] != "yasmine.benchmark@example.com":
        raise ValueError("Expected the dedicated Yasmine account")
    with httpx.Client(base_url=BASE, trust_env=False) as client:
        result = client.post("/login", json=data)
        if result.status_code == 401:
            client.post("/register", json=data).raise_for_status()
            result = client.post("/login", json=data)
        user = result.raise_for_status().json()
        if user["username"] != "Yasmine (Benchmark)":
            raise ValueError("Unexpected account")
        return user


if __name__ == "__main__":
    login()
    print("Local benchmark login verified. Credentials saved in", ACCOUNT)
