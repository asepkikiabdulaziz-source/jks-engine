from __future__ import annotations

from typing import Any, Dict, List

from fastapi import HTTPException, Request
from fastapi.responses import JSONResponse
from fastapi.exceptions import RequestValidationError

from app.core.config import settings
from app.core.logger import logger


def _http_exception_payload(request: Request, exc: HTTPException) -> Dict[str, Any]:
    payload: Dict[str, Any] = {"status": "error", "code": exc.status_code, "message": exc.detail}
    if not settings.is_production:
        payload["details"] = {"path": str(request.url.path), "method": request.method, "type": type(exc).__name__}
    return payload


def _unhandled_exception_payload(request: Request, exc: Exception, stack_trace: str) -> Dict[str, Any]:
    if settings.is_production:
        return {"status": "error", "code": 500, "message": "Internal server error. Please try again later or contact support."}
    return {
        "status": "error",
        "code": 500,
        "message": str(exc),
        "details": {
            "type": type(exc).__name__,
            "path": str(request.url.path),
            "method": request.method,
            "stack_trace": stack_trace.split("\n")[-10:],
        },
    }


def _validation_error_payload(request: Request, exc: RequestValidationError) -> Dict[str, Any]:
    """
    Format validation error (422) dengan detail yang jelas.
    """
    errors: List[Dict[str, Any]] = []
    
    for error in exc.errors():
        field_path = " -> ".join(str(loc) for loc in error.get("loc", []))
        error_type = error.get("type", "validation_error")
        error_msg = error.get("msg", "Validation error")
        error_input = error.get("input")
        
        errors.append({
            "field": field_path,
            "type": error_type,
            "message": error_msg,
            "input": error_input
        })
    
    # Build user-friendly message
    if len(errors) == 1:
        error = errors[0]
        message = f"Validation error pada field '{error['field']}': {error['message']}"
    else:
        message = f"Validation error pada {len(errors)} field(s). Periksa detail errors."
    
    payload: Dict[str, Any] = {
        "status": "error",
        "code": 422,
        "message": message,
        "errors": errors
    }
    
    if not settings.is_production:
        payload["details"] = {
            "path": str(request.url.path),
            "method": request.method
            # Note: request.body() is async, cannot be called here
        }
    
    return payload


async def validation_exception_handler(request: Request, exc: RequestValidationError) -> JSONResponse:
    """
    Handler khusus untuk RequestValidationError (422).
    Memberikan error message yang lebih jelas dan user-friendly.
    """
    payload = _validation_error_payload(request, exc)
    
    # Log validation error untuk debugging
    logger.warning(
        f"Validation error at {request.method} {request.url.path}: {payload['message']}\n"
        f"Errors: {payload['errors']}"
    )
    
    return JSONResponse(status_code=422, content=payload)


async def global_exception_handler(request: Request, exc: Exception) -> JSONResponse:
    """
    Standardized error handler: returns consistent JSON format for all errors.

    Response format:
    - status: "error"
    - code: HTTP status code
    - message: user-friendly message
    - details: technical details (only in development)
    """
    import traceback

    if isinstance(exc, HTTPException):
        payload = _http_exception_payload(request, exc)
        return JSONResponse(status_code=exc.status_code, content=payload)

    stack_trace: str = traceback.format_exc()
    logger.error(
        f"Unhandled exception at {request.method} {request.url.path}: {exc}\n{stack_trace}",
        exc_info=True,
    )
    payload = _unhandled_exception_payload(request, exc, stack_trace)
    return JSONResponse(status_code=500, content=payload)


