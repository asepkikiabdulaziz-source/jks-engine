"""
Database utilities
Handles Supabase client creation with error handling
"""
from typing import Optional

from supabase import create_client, Client
from app.core.config import settings
from app.core.logger import logger

def get_supabase_client() -> Optional[Client]:
    """
    Get Supabase client with error handling.
    Uses service key for admin operations, falls back to anon key.
    Returns None if client cannot be created.
    """
    try:
        # Try service key first for admin operations
        service_key: Optional[str] = getattr(settings, "supabase_service_key", None)
        if service_key:
            return create_client(settings.supabase_url, service_key)
        else:
            # Fallback to anon key
            return create_client(settings.supabase_url, settings.supabase_key)
    except Exception as e:
        logger.error(f"Failed to create Supabase client: {e}", exc_info=True)
        return None