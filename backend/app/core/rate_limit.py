"""Small in-process login limiter. One process only; a reverse proxy can add another layer."""

from __future__ import annotations

import threading
import time


class LoginRateLimiter:
    def __init__(self) -> None:
        self._events: dict[str, list[float]] = {}
        self._lock = threading.Lock()

    def reset(self) -> None:
        with self._lock:
            self._events.clear()

    def allow(self, key: str, limit: int, window_seconds: int) -> tuple[bool, int]:
        now = time.monotonic()
        with self._lock:
            recent = [stamp for stamp in self._events.get(key, []) if now - stamp < window_seconds]
            if len(recent) >= limit:
                self._events[key] = recent
                retry_after = max(1, int(window_seconds - (now - recent[0])))
                return False, retry_after
            recent.append(now)
            self._events[key] = recent
            return True, 0


login_rate_limiter = LoginRateLimiter()
