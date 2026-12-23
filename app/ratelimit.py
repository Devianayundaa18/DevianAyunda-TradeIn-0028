"""Pembatas percobaan beruntun (in-memory) untuk pelacakan, pembatalan, dan login."""
from __future__ import annotations

import threading
import time
from collections import defaultdict


class RateLimiter:
    """Sliding-window sederhana: maksimal `max_attempts` kegagalan per `window` detik."""

    def __init__(self, max_attempts: int = 5, window_seconds: int = 300):
        self.max_attempts = max_attempts
        self.window_seconds = window_seconds
        self._failures: dict[str, list[float]] = defaultdict(list)
        self._lock = threading.Lock()

    def _prune(self, key: str, now: float) -> list[float]:
        cutoff = now - self.window_seconds
        items = [t for t in self._failures.get(key, []) if t > cutoff]
        if items:
            self._failures[key] = items
        else:
            self._failures.pop(key, None)
        return items

    def is_limited(self, key: str) -> bool:
        now = time.monotonic()
        with self._lock:
            return len(self._prune(key, now)) >= self.max_attempts

    def retry_after(self, key: str) -> int:
        now = time.monotonic()
        with self._lock:
            items = self._prune(key, now)
            if not items:
                return 0
            return max(1, int(self.window_seconds - (now - items[0])))

    def fail(self, key: str) -> None:
        now = time.monotonic()
        with self._lock:
            self._prune(key, now)
            self._failures.setdefault(key, []).append(now)

    def reset(self, key: str) -> None:
        with self._lock:
            self._failures.pop(key, None)

    def clear(self) -> None:
        with self._lock:
            self._failures.clear()
