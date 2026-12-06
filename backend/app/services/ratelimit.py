"""Small fixed-window in-memory rate limiter (use a shared store such as Redis if you run several replicas)."""
import time
from collections import defaultdict
from fastapi import HTTPException, Request
from ..config import get_settings
from .audit import client_ip

_hits: dict[str, list[float]] = defaultdict(list)


def reset():
    _hits.clear()


def limit(name: str, count: int, per_seconds: int):
    def dep(request: Request):
        if not get_settings().rate_limit_enabled:
            return
        key = f"{name}:{client_ip(request)}"
        now = time.monotonic()
        win = [t for t in _hits[key] if now - t < per_seconds]
        if len(win) >= count:
            _hits[key] = win
            raise HTTPException(429, "Too many requests. Please slow down and try again shortly.")
        win.append(now)
        _hits[key] = win
    return dep
