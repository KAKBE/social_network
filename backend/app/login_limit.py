"""Failed login attempts per client address and login, kept in process memory.

The API runs as a single uvicorn process, so an in-memory window is enough for the prototype.
An attempt is counted before the password is checked: parallel requests cannot all pass the check
while the slow hash of the first one is still running.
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
    if not stamps:
        _failures.pop(key, None)
    return stamps


def reserve(address: str, login: str, now: float | None = None) -> int:
    """Count an attempt and return 0, or return the seconds to wait when the limit is reached."""
    now = time.monotonic() if now is None else now
    key = _key(address, login)
    with _lock:
        stamps = _recent(key, now)
        if len(stamps) >= MAX_FAILURES:
            return max(1, math.ceil(stamps[0] + WINDOW_S - now))
        stamps.append(now)
        _failures[key] = stamps
        return 0


def forget(address: str, login: str) -> None:
    with _lock:
        _failures.pop(_key(address, login), None)


def reset() -> None:
    with _lock:
        _failures.clear()
