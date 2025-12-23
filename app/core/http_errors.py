from __future__ import annotations

from typing import Optional

from fastapi import HTTPException

from app.core.config import settings


def safe_error_response(message: str, status_code: int = 500, details: Optional[str] = None) -> HTTPException:
    """
    Standard HTTPException builder used by routers.

    - Production: hide internal details
    - Development: append `details` for faster debugging
    """
    if settings.is_production:
        return HTTPException(status_code=status_code, detail=message)
    error_detail: str = message if not details else f"{message}: {details}"
    return HTTPException(status_code=status_code, detail=error_detail)


