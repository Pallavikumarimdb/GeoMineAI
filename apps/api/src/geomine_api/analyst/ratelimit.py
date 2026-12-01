"""Per-IP sliding-window and global daily rate limiter for /ask."""

from __future__ import annotations

import threading
import time
from collections import defaultdict, deque


class RateLimitExceeded(Exception):
    def __init__(self, message: str, hint: str) -> None:
        super().__init__(message)
        self.message = message
        self.hint = hint


class AnalystRateLimiter:
    """Enforces per-IP per-minute and global daily request caps."""

    def __init__(self, per_ip_per_min: int = 10, daily_cap: int = 300) -> None:
        self.per_ip_per_min = per_ip_per_min
        self.daily_cap = daily_cap
        self._lock = threading.Lock()
        self._ip_hits: dict[str, deque[float]] = defaultdict(deque)
        self._day_bucket: int = int(time.time() // 86400)
        self._daily_count: int = 0

    def check_and_record(self, client_ip: str) -> None:
        now_wall = time.time()
        now_mono = time.monotonic()
        day_bucket = int(now_wall // 86400)

        with self._lock:
            if day_bucket != self._day_bucket:
                self._day_bucket = day_bucket
                self._daily_count = 0

            if self._daily_count >= self.daily_cap:
                raise RateLimitExceeded(
                    "Daily AI analyst request cap reached.",
                    hint="The map, explanations, and targets endpoints remain available.",
                )

            q = self._ip_hits[client_ip]
            cutoff = now_mono - 60.0
            while q and q[0] < cutoff:
                q.popleft()
            if len(q) >= self.per_ip_per_min:
                raise RateLimitExceeded(
                    "Too many AI analyst requests from this IP. Please wait a minute.",
                    hint="The map, explanations, and targets endpoints remain available.",
                )

            q.append(now_mono)
            self._daily_count += 1

            if len(self._ip_hits) > 1000:
                stale = [ip for ip, dq in self._ip_hits.items() if not dq or dq[-1] < cutoff]
                for ip in stale:
                    del self._ip_hits[ip]
