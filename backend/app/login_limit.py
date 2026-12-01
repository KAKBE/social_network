"""Failed login attempts per client address and login, kept in process memory.

The API runs as a single uvicorn process, so an in-memory window is enough for the prototype.
"""

import math
import threading
import time
from collections import deque

MAX_FAILURES = 5
WINDOW_S = 15 * 60

_lock = threading.Lock()
_failures: dict[tuple[str, str], deque[float]] = {}


def _key(address: str, login: str) -> tuple[str, str]:
    return address, login.casefold()


def _recent(key: tuple[str, str], now: float) -> deque[float]:
    stamps = _failures.get(key, deque())
    while stamps and now - stamps[0] >= WINDOW_S:
        stamps.popleft()
    return stamps


def retry_after(address: str, login: str, now: float | None = None) -> int:
    """Seconds until the next attempt is allowed, 0 when it is allowed now."""
    now = time.monotonic() if now is None else now
    with _lock:
        stamps = _recent(_key(address, login), now)
        if len(stamps) < MAX_FAILURES:
            return 0
        return max(1, math.ceil(stamps[0] + WINDOW_S - now))


def record_failure(address: str, login: str, now: float | None = None) -> None:
    now = time.monotonic() if now is None else now
    key = _key(address, login)
    with _lock:
        stamps = _recent(key, now)
        stamps.append(now)
        _failures[key] = stamps


def forget(address: str, login: str) -> None:
    with _lock:
        _failures.pop(_key(address, login), None)


def reset() -> None:
    with _lock:
        _failures.clear()
