from __future__ import annotations

import time
from collections.abc import Callable
from typing import TypeVar

T = TypeVar("T")


def run_with_retry(fn: Callable[[], T], retries: int = 2, delay_sec: float = 0.05) -> T:
    last_exc: Exception | None = None
    for _ in range(retries + 1):
        try:
            return fn()
        except Exception as exc:  # pragma: no cover
            last_exc = exc
            time.sleep(delay_sec)
    if last_exc is None:
        raise RuntimeError("unexpected retry state")
    raise last_exc
