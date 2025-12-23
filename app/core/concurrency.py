"""
Concurrency guards for CPU/DB heavy endpoints.

Goal: prevent the backend from collapsing when many users trigger heavy jobs at once.
Note: This limits concurrency per-process. For multi-worker/multi-host setups, also add a shared queue.
"""

from __future__ import annotations

from contextlib import contextmanager
from threading import BoundedSemaphore
from typing import Iterator

from fastapi import HTTPException

from app.core.config import settings
from app.core.logger import logger


_HEAVY_SEMAPHORE: BoundedSemaphore = BoundedSemaphore(int(getattr(settings, "max_concurrent_heavy_jobs", 2) or 2))


@contextmanager
def heavy_job_guard(job_name: str) -> Iterator[None]:
    """
    Limit concurrent heavy jobs to avoid CPU/RAM spikes.
    Raises HTTP 429 when server is busy.
    """
    acquired: bool = _HEAVY_SEMAPHORE.acquire(blocking=False)
    if not acquired:
        logger.warning(f"[BUSY] Reject heavy job '{job_name}': max_concurrent_heavy_jobs reached")
        raise HTTPException(status_code=429, detail="Server sedang sibuk. Silakan coba lagi beberapa saat.")
    try:
        yield
    finally:
        try:
            _HEAVY_SEMAPHORE.release()
        except Exception:
            # Extremely defensive: should never happen, but never crash the request on release.
            logger.warning(f"[BUSY] Failed to release semaphore for job '{job_name}'", exc_info=True)


