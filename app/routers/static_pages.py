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
    return _serve_file("dashboard.html")


@router.get("/login.html")
async def serve_login():
    return _serve_file("login.html")


@router.get("/dashboard.html")
async def serve_dashboard():
    return _serve_file("dashboard.html")


@router.get("/dashboard-new.html")
async def serve_dashboard_new():
    # Backward compatibility: dashboard-new.html renamed to hr-dashboard.html
    return _serve_file("hr-dashboard.html")


@router.get("/hr-dashboard.html")
async def serve_hr_dashboard():
    return _serve_file("hr-dashboard.html")


@router.get("/portal.html")
async def serve_portal():
    return _serve_file("portal.html")


@router.get("/permission-management.html")
async def serve_permission_management():
    return _serve_file("permission-management.html")


# --- Assets at root (backward compatibility) ---
@router.get("/hr-dashboard.js")
async def serve_hr_dashboard_js():
    return _serve_file("hr-dashboard.js", content_type="application/javascript")


@router.get("/auth.js")
async def serve_auth_js():
    return _serve_file("auth.js", content_type="application/javascript")


@router.get("/utils.js")
async def serve_utils_js():
    return _serve_file("utils.js", content_type="application/javascript")


@router.get("/main.js")
async def serve_main_js():
    return _serve_file("main.js", content_type="application/javascript")


@router.get("/map-view.js")
async def serve_map_view_js():
    return _serve_file("map-view.js", content_type="application/javascript")


@router.get("/matrix-view.js")
async def serve_matrix_view_js():
    return _serve_file("matrix-view.js", content_type="application/javascript")


@router.get("/styles.css")
async def serve_styles_css():
    return _serve_file("styles.css", content_type="text/css")


