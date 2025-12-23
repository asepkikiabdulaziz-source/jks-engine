from __future__ import annotations

from typing import Optional

from fastapi import HTTPException
from supabase import Client

from app.core.database import get_supabase_client
from app.core.logger import logger

_supabase_client: Optional[Client] = None
_supabase_client_init_failed: bool = False


def get_supabase() -> Client:
    """
    Process-wide Supabase client singleton.

    Fail-closed behavior:
    - If initialization fails once, we stop retrying per request and return 500.
    """
    global _supabase_client, _supabase_client_init_failed

    if _supabase_client is not None:
        return _supabase_client

    if _supabase_client_init_failed:
        raise HTTPException(status_code=500, detail="Database Connection Failed")

    try:
        client: Optional[Client] = get_supabase_client()
        if client is None:
            _supabase_client_init_failed = True
            raise HTTPException(status_code=500, detail="Database Connection Failed")
        _supabase_client = client
        return _supabase_client
    except HTTPException:
        raise
    except Exception as e:
        _supabase_client_init_failed = True
        logger.error(f"Failed to initialize Supabase client (singleton): {e}", exc_info=True)
        raise HTTPException(status_code=500, detail="Database Connection Failed")


class LazySupabase:
    def __getattr__(self, name: str):
        client: Client = get_supabase()
        return getattr(client, name)


supabase = LazySupabase()


