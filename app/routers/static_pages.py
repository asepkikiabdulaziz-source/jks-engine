"""
Static page + asset routes.

We intentionally do NOT mount the project root as StaticFiles (security risk),
and instead whitelist the small set of public files used by the dashboard.
"""

from __future__ import annotations

from pathlib import Path
from typing import Optional

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse, JSONResponse

from app.core.logger import logger


router = APIRouter(tags=["Static Pages"])


def _serve_file(path: str, content_type: Optional[str] = None) -> FileResponse:
    try:
        if not Path(path).is_file():
            raise HTTPException(status_code=404, detail=f"{path} not found")
        return FileResponse(path, media_type=content_type)
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to serve file {path}: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail="Failed to serve file")


@router.get("/.well-known/appspecific/com.chrome.devtools.json")
async def chrome_devtools_config():
    """Handle Chrome DevTools automatic request - return empty response"""
    return JSONResponse(content={}, status_code=200)


@router.get("/")
async def serve_root_dashboard() -> FileResponse:
    """Serve dashboard at root URL (/)."""
    return _serve_file("dist/dashboard.html")


@router.get("/login.html")
async def serve_login():
    return _serve_file("dist/login.html")


@router.get("/dashboard.html")
async def serve_dashboard():
    return _serve_file("dist/dashboard.html")


@router.get("/dashboard-new.html")
async def serve_dashboard_new():
    return _serve_file("dist/hr-dashboard.html")


@router.get("/hr-dashboard.html")
async def serve_hr_dashboard():
    return _serve_file("dist/hr-dashboard.html")


@router.get("/portal.html")
async def serve_portal():
    return _serve_file("dist/portal.html")


@router.get("/permission-management.html")
async def serve_permission_management():
    return _serve_file("dist/permission-management.html")

# NOTE: Individual JS files (main.js, auth.js, etc.) are now bundled by Vite into dist/assets.
# They are served via the /assets mount in main.py, not individual routes here.
# Exception: auth.js is served directly as it's imported as ES6 module and not bundled.

@router.get("/auth.js")
async def serve_auth_js():
    """Serve auth.js as ES6 module (not bundled by Vite)"""
    # CRITICAL: ES6 modules require text/javascript or application/javascript
    # Use text/javascript for better browser compatibility with ES6 modules
    # Handle cache-busting query parameters (e.g., /auth.js?v=123456)
    try:
        auth_js_path = Path("auth.js")
        if not auth_js_path.is_file():
            logger.error(f"[STATIC] auth.js not found at {auth_js_path.absolute()}")
            raise HTTPException(status_code=404, detail="auth.js not found")
        
        # Read file content to ensure it exists and is readable
        try:
            content = auth_js_path.read_text(encoding='utf-8')
            logger.debug(f"[STATIC] Serving auth.js ({len(content)} bytes)")
        except Exception as read_err:
            logger.error(f"[STATIC] Failed to read auth.js: {read_err}", exc_info=True)
            raise HTTPException(status_code=500, detail="Failed to read auth.js")
        
        # Use Response instead of FileResponse for more control over headers
        # CRITICAL: ES6 modules MUST be served with correct Content-Type
        # and MUST NOT be cached to avoid stale module errors
        from fastapi.responses import Response
        return Response(
            content=content,
            media_type="text/javascript; charset=utf-8",
            headers={
                "Content-Type": "text/javascript; charset=utf-8",
                "Cache-Control": "no-cache, no-store, must-revalidate, max-age=0",
                "Pragma": "no-cache",
                "Expires": "0",
                "X-Content-Type-Options": "nosniff"
            }
        )
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to serve auth.js: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail="Failed to serve auth.js")



