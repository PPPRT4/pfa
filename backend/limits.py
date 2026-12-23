"""Per-minute limits for the single public API process."""
from collections import Counter
from math import ceil
from time import monotonic

from fastapi.responses import JSONResponse


class RateLimit:
    def __init__(self):
        self.counts = Counter()
        self.reset = monotonic() + 60

    async def __call__(self, request, call_next):
        now = monotonic()
        if now >= self.reset:
            self.counts.clear()
            self.reset = now + 60
        # Only Caddy can reach the API. Uvicorn resolves the client address.
        ip = request.client.host if request.client else "unknown"
        path = request.url.path.rstrip("/")
        limits = [("all", 120)]
        if path in ("/guest", "/chat"):
            limits.append((path, 10))
        for group, limit in limits:
            self.counts[ip, group] += 1
            if self.counts[ip, group] > limit:
                wait = ceil(self.reset - now)
                return JSONResponse(
                    {"detail": f"Too many requests. Try again in {wait} seconds."},
                    status_code=429, headers={"Retry-After": str(wait)})
        return await call_next(request)
