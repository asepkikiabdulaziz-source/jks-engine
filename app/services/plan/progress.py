"""
Progress tracking for long-running plan operations.
Uses in-memory storage with thread-safe access.
Auto-cleanup: Progress entries older than 1 hour are automatically removed.
"""
from __future__ import annotations

import threading
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional

# Thread-safe progress storage
_progress_storage: Dict[str, Dict[str, Any]] = {}
_storage_lock = threading.Lock()

# TTL for progress entries: 1 hour
PROGRESS_TTL_HOURS = 1


def set_progress(job_id: str, message: str, current: Optional[int] = None, total: Optional[int] = None) -> None:
    """
    Set progress for a job.
    
    Args:
        job_id: Unique job identifier (e.g., plan_id or user_id)
        message: Human-readable progress message
        current: Current step/item number (optional)
        total: Total steps/items (optional)
    """
    with _storage_lock:
        if job_id not in _progress_storage:
            _progress_storage[job_id] = {
                "messages": [],
                "current": 0,
                "total": 0,
                "started_at": datetime.now().isoformat(),
            }
        
        progress = _progress_storage[job_id]
        progress["messages"].append({
            "message": message,
            "timestamp": datetime.now().isoformat(),
        })
        
        # Keep only last 100 messages to prevent memory issues
        if len(progress["messages"]) > 100:
            progress["messages"] = progress["messages"][-100:]
        
        if current is not None:
            progress["current"] = current
        if total is not None:
            progress["total"] = total
        
        progress["updated_at"] = datetime.now().isoformat()


def get_progress(job_id: str) -> Optional[Dict[str, Any]]:
    """
    Get current progress for a job.
    Auto-cleans expired entries (older than PROGRESS_TTL_HOURS).
    """
    with _storage_lock:
        # Cleanup expired entries first
        _cleanup_expired_progress()
        
        progress = _progress_storage.get(job_id)
        
        # If found, check if it's expired
        if progress:
            updated_at_str = progress.get("updated_at")
            if updated_at_str:
                try:
                    updated_at = datetime.fromisoformat(updated_at_str)
                    age = datetime.now() - updated_at
                    if age > timedelta(hours=PROGRESS_TTL_HOURS):
                        # Expired, remove it
                        _progress_storage.pop(job_id, None)
                        return None
                except (ValueError, TypeError):
                    # Invalid timestamp, remove it
                    _progress_storage.pop(job_id, None)
                    return None
        
        return progress


def _cleanup_expired_progress() -> None:
    """
    Internal function to remove expired progress entries.
    Called automatically during get_progress and clear_progress.
    """
    now = datetime.now()
    expired_job_ids: List[str] = []
    
    for job_id, progress in _progress_storage.items():
        updated_at_str = progress.get("updated_at")
        if updated_at_str:
            try:
                updated_at = datetime.fromisoformat(updated_at_str)
                age = now - updated_at
                if age > timedelta(hours=PROGRESS_TTL_HOURS):
                    expired_job_ids.append(job_id)
            except (ValueError, TypeError):
                # Invalid timestamp, mark for removal
                expired_job_ids.append(job_id)
        else:
            # No timestamp, mark for removal
            expired_job_ids.append(job_id)
    
    # Remove expired entries
    for job_id in expired_job_ids:
        _progress_storage.pop(job_id, None)
    
    if expired_job_ids:
        from app.core.logger import logger
        logger.debug(f"[PROGRESS] Cleaned up {len(expired_job_ids)} expired progress entries")


def clear_progress(job_id: str) -> None:
    """
    Clear progress for a job (call after completion).
    Also cleans up expired entries as a side effect.
    """
    with _storage_lock:
        # Cleanup expired entries first
        _cleanup_expired_progress()
        
        if job_id in _progress_storage:
            del _progress_storage[job_id]


def cleanup_all_expired() -> int:
    """
    Manually trigger cleanup of all expired progress entries.
    Returns the number of entries cleaned up.
    
    Useful for periodic maintenance or testing.
    """
    with _storage_lock:
        before_count = len(_progress_storage)
        _cleanup_expired_progress()
        after_count = len(_progress_storage)
        return before_count - after_count


def format_tsp_message(sales_name: str, day_name: str, is_ganjil: bool, is_genap: bool, updated: int) -> str:
    """
    Format TSP optimization message in human-readable format.
    
    Args:
        sales_name: Sales person name/code
        day_name: Day of week (e.g., "Senin")
        is_ganjil: Whether ganjil visit is enabled
        is_genap: Whether genap visit is enabled
        updated: Number of stores updated
    """
    visit_types = []
    if is_ganjil and is_genap:
        visit_types.append("Ganjil & Genap")
    elif is_ganjil:
        visit_types.append("Ganjil")
    elif is_genap:
        visit_types.append("Genap")
    
    visit_str = ", ".join(visit_types) if visit_types else "Tidak ada"
    
    return f"✅ Mengoptimasi rute untuk {sales_name} - {day_name} ({visit_str}): {updated} toko diupdate"

