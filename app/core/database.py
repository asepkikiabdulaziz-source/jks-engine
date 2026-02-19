"""
Database utilities
Handles Supabase client creation with error handling
"""
from typing import Optional

from supabase import create_client, Client
from app.core.config import settings
from app.core.logger import logger

# Timeout for PostgREST (seconds). Long ops like create-plan need > default.
POSTGREST_TIMEOUT = 300


def _create_supabase_client(url: str, key: str, options=None) -> Client:
    """Create client with optional timeout. Fallback if SyncClientOptions unavailable."""
    if options is not None:
        return create_client(url, key, options)
    return create_client(url, key)


def get_supabase_client() -> Optional[Client]:
    """
    Get Supabase client with error handling.
    Uses service key for admin operations, falls back to anon key.
    Uses extended timeout when available (avoids connection reset on long ops).
    Returns None if client cannot be created.
    """
    try:
        options = None
        try:
            from supabase.lib.client_options import SyncClientOptions

            options = SyncClientOptions(postgrest_client_timeout=POSTGREST_TIMEOUT)
        except (ImportError, AttributeError) as _:
            logger.debug("SyncClientOptions not available, using default timeout")

        service_key: Optional[str] = getattr(settings, "supabase_service_key", None)
        key = service_key if service_key else settings.supabase_key
        return _create_supabase_client(settings.supabase_url, key, options)
    except Exception as e:
        logger.error(f"Failed to create Supabase client: {e}", exc_info=True)
        return None