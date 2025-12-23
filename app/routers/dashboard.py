"""
Dashboard/Portal lightweight endpoints.
Moved out of app/main.py to keep bootstrap thin.
"""

from __future__ import annotations

from collections import defaultdict
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Request

from app.auth import get_current_user, check_permission
from app.core.config import settings
from app.core.rate_limit import limiter
from app.core.supabase_singleton import get_supabase
from app.core.logger import logger


router = APIRouter(prefix="/api", tags=["Dashboard"])


@router.get("/health")
def health_check():
    """
    Health check endpoint for backend validation.
    Returns backend version, project name, and status.
    """
    from datetime import datetime
    return {
        "status": "healthy",
        "version": "2.5",
        "project": "jks_engine",
        "timestamp": datetime.now().isoformat(),
        "environment": settings.environment
    }


@router.get("/dashboard/summary")
@limiter.limit(f"{settings.rate_limit_per_minute}/minute")
def get_dashboard_summary(
    request: Request,
    depo_id: Optional[str] = None,
    current_user = Depends(get_current_user)
):
    """
    Store summary grouped by (kota, kecamatan, role/div_sls).
    Requires data.view permission.
    """
    if not check_permission(current_user, "data.view"):
        raise HTTPException(403, "Permission denied. Required: data.view")
    
    try:
        supabase = get_supabase()

        # Fetch all records using pagination (Supabase default limit is 1000)
        # IMPORTANT: Create new query object in each iteration to avoid state reuse issues
        all_stores_data: List[Dict[str, Any]] = []
        page_size = 1000
        start = 0
        
        while True:
            # Create new query object in each iteration
            q = supabase.table("master_stores").select("kota, kecamatan, div_sls")
            if depo_id and depo_id != "ALL":
                q = q.eq("depo_id", depo_id)
            
            stores_res = q.range(start, start + page_size - 1).execute()
            
            if not stores_res.data or len(stores_res.data) == 0:
                break
            all_stores_data.extend(stores_res.data)
            if len(stores_res.data) < page_size:
                break
            start += page_size
        
        # Create stores_res object with all_stores_data
        class StoresResult:
            def __init__(self, data):
                self.data = data
        stores_res = StoresResult(all_stores_data)

        if not stores_res.data:
            return {"status": "success", "summary": []}

        summary_dict: Dict[tuple[str, str, str], int] = defaultdict(int)
        for store in stores_res.data:
            kota = (store.get("kota") or "Unknown").strip().upper()
            kecamatan = (store.get("kecamatan") or "Unknown").strip().upper()
            role_type = (store.get("div_sls") or "Unknown").strip().upper()
            summary_dict[(kota, kecamatan, role_type)] += 1

        summary: List[Dict[str, Any]] = [
            {"kota": k[0], "kecamatan": k[1], "role_type": k[2], "count": count}
            for k, count in summary_dict.items()
        ]
        summary.sort(key=lambda x: (x["kota"], x["kecamatan"], x["role_type"]))
        return {"status": "success", "summary": summary}
    except Exception as e:
        logger.error(f"get_dashboard_summary failed: {e}", exc_info=True)
        raise HTTPException(500, f"Failed to load dashboard summary: {str(e)}")


@router.get("/portal/apps")
@limiter.limit(f"{settings.rate_limit_per_minute}/minute")
def get_portal_apps(request: Request, current_user=Depends(get_current_user)):
    """
    Return apps from sys_applications filtered by role_level/job_title.
    Requires admin.view permission (or can use data.view as fallback).
    """
    # Check permission - allow admin.view or data.view
    if not check_permission(current_user, "admin.view") and not check_permission(current_user, "data.view"):
        raise HTTPException(403, "Permission denied. Required: admin.view or data.view")
    
    try:
        supabase = get_supabase()
        # Narrow select to only what we return / filter with
        apps_res = (
            supabase.table("sys_applications")
            .select("id, name, url, icon, description, allowed_roles, sort_order")
            .eq("is_active", True)
            .order("sort_order")
            .execute()
        )
        if not apps_res.data:
            return {"status": "success", "apps": []}

        user_role_level = getattr(current_user, "role", "") or ""
        user_job_title = getattr(current_user, "job_title", None)

        # Database-driven: roles with admin.access_all can access all apps
        from app.auth import can_access_all_regions

        filtered_apps = []
        for app_row in (apps_res.data or []):
            allowed_roles = app_row.get("allowed_roles", []) or []
            if can_access_all_regions(user_role_level):
                filtered_apps.append(app_row)
            elif user_role_level in allowed_roles or (user_job_title and user_job_title in allowed_roles):
                filtered_apps.append(app_row)

        apps_list = [
            {
                "id": a.get("id"),
                "name": a.get("name"),
                "url": a.get("url"),
                "icon": a.get("icon"),
                "description": a.get("description", ""),
            }
            for a in filtered_apps
        ]
        return {"status": "success", "apps": apps_list}
    except Exception as e:
        logger.error(f"Failed to get portal apps: {e}", exc_info=True)
        raise HTTPException(500, f"Failed to load applications: {str(e)}")


