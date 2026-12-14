"""A process-local cap on newly created runs."""

from __future__ import annotations

import threading
import time
from collections import deque
from collections.abc import Callable
from math import ceil


class RunRateLimiter:
    def __init__(
        self,
        limit: int,
        *,
        window_seconds: float = 3600,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        if limit < 1 or window_seconds <= 0:
            raise ValueError("limit and window_seconds must be positive.")
        self._limit = limit
        self._window_seconds = window_seconds
        self._clock = clock
        self._starts: deque[float] = deque()
        self._lock = threading.Lock()

    def acquire(self) -> int | None:
        with self._lock:
            now = self._clock()
            while self._starts and now - self._starts[0] >= self._window_seconds:
                self._starts.popleft()
            if len(self._starts) >= self._limit:
                return max(1, ceil(self._window_seconds - (now - self._starts[0])))
            self._starts.append(now)
        return None
