"""Small in-memory protections for a single-instance deployment (no extra services needed)."""

import hmac
import os
import threading
import time
from collections import defaultdict, deque
from contextlib import contextmanager

from fastapi import HTTPException, Request


def _int_env(name: str, default: int) -> int:
    try:
        return int(os.environ.get(name, default))
    except ValueError:
        return default


class RateLimiter:
    """Sliding window: at most `limit` calls per `window` seconds for each key."""

    def __init__(self, limit: int, window: float):
        self.limit = limit
        self.window = window
        self._hits = defaultdict(deque)
        self._lock = threading.Lock()

    def check(self, key: str) -> bool:
        now = time.monotonic()
        with self._lock:
            hits = self._hits[key]
            while hits and now - hits[0] > self.window:
                hits.popleft()
            if len(hits) >= self.limit:
                return False
            hits.append(now)
            if len(self._hits) > 5000:  # keep memory bounded
                for stale in [k for k, v in self._hits.items() if not v]:
                    del self._hits[stale]
            return True

    def reset(self) -> None:
        with self._lock:
            self._hits.clear()


_minute = RateLimiter(_int_env("RATE_LIMIT_PER_MINUTE", 6), 60)
_day = RateLimiter(_int_env("RATE_LIMIT_PER_DAY", 60), 86400)
_global = RateLimiter(_int_env("RATE_LIMIT_GLOBAL_PER_MINUTE", 30), 60)
_slots = threading.BoundedSemaphore(_int_env("MAX_CONCURRENT_DIAGNOSES", 2))


def reset_limits() -> None:
    for limiter in (_minute, _day, _global):
        limiter.reset()


def client_ip(request: Request) -> str:
    forwarded = request.headers.get("x-forwarded-for", "")
    if forwarded:
        return forwarded.split(",")[0].strip()
    return request.client.host if request.client else "unknown"


def limit_diagnose(request: Request) -> None:
    """FastAPI dependency for the expensive endpoint."""
    ip = client_ip(request)
    if not _minute.check(ip) or not _day.check(ip):
        raise HTTPException(status_code=429, detail="Rate limit reached. Please wait a minute and try again.")
    if not _global.check("all"):
        raise HTTPException(status_code=429, detail="The service is busy. Please try again in a minute.")


@contextmanager
def diagnosis_slot():
    """Allow only a few diagnoses at once so the small server cannot run out of memory."""
    if not _slots.acquire(blocking=False):
        raise HTTPException(status_code=503, detail="Too many diagnoses are running. Try again in a few seconds.")
    try:
        yield
    finally:
        _slots.release()


def ingest_enabled() -> bool:
    return bool(os.environ.get("ADMIN_TOKEN", ""))


def require_admin(request: Request) -> None:
    """Admin-only endpoints are disabled unless ADMIN_TOKEN is set, then need a matching header."""
    expected = os.environ.get("ADMIN_TOKEN", "")
    if not expected:
        raise HTTPException(status_code=403, detail="This endpoint is disabled on this server.")
    supplied = request.headers.get("x-admin-token", "")
    if not hmac.compare_digest(supplied.encode(), expected.encode()):
        raise HTTPException(status_code=401, detail="Invalid admin token.")