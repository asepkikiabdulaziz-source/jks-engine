from __future__ import annotations

from typing import Any, Dict, List

from fastapi import HTTPException
from supabase import Client

from app.core.logger import logger
from app.services.plan.common import safe_error


def submit_plan_service(supabase: Client, plan_id: str) -> Dict[str, Any]:
    try:
        plan_res = supabase.table("route_plans").select("id, depo_id").eq("id", plan_id).single().execute()
        if not plan_res.data:
            raise HTTPException(404, "Plan not found")
        depo_id: str = str(plan_res.data.get("depo_id") or "")

        supabase.table("route_plans").update({"status": "submitted"}).eq("id", plan_id).execute()

        drafts_res = supabase.table("route_plans").select("id").eq("depo_id", depo_id).eq("status", "draft").execute()
        draft_ids: List[str] = [d["id"] for d in (drafts_res.data or []) if d.get("id")]

        deleted_count: int = 0
        if draft_ids:
            supabase.table("generated_routes").delete().in_("plan_id", draft_ids).execute()
            supabase.table("sales_teams").delete().in_("plan_id", draft_ids).execute()
            supabase.table("route_plans").delete().in_("id", draft_ids).execute()
            deleted_count = len(draft_ids)

        return {"status": "success", "message": f"Plan submitted successfully. {deleted_count} draft(s) deleted.", "deleted_count": deleted_count}
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"submit_plan failed for {plan_id}: {e}", exc_info=True)
        raise safe_error("Gagal submit plan", details=str(e))


def delete_plan_service(supabase: Client, plan_id: str) -> Dict[str, Any]:
    try:
        supabase.table("generated_routes").delete().eq("plan_id", plan_id).execute()
        supabase.table("sales_teams").delete().eq("plan_id", plan_id).execute()
        supabase.table("route_plans").delete().eq("id", plan_id).execute()
        return {"status": "success", "message": "Plan berhasil dihapus"}
    except Exception as e:
        logger.error(f"delete_plan failed for {plan_id}: {e}", exc_info=True)
        raise safe_error("Gagal menghapus plan", details=str(e))


