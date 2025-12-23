from __future__ import annotations

from typing import Any, Dict, List, Optional

from supabase import Client

from app.core.logger import logger
from app.models.routing import TeamConfig
from app.services.plan.common import chunked, normalize_strategy


def insert_route_plan_draft(
    supabase: Client,
    depo_id: str,
    plan_name: str,
    effective_date: str,
    version: int,
    created_by: Optional[str],
) -> str:
    payload: Dict[str, Any] = {
        "depo_id": depo_id,
        "plan_name": plan_name,
        "effective_date": effective_date,
        "version": int(version),
        "status": "draft",
    }
    if created_by:
        payload["created_by"] = created_by
    p_res = supabase.table("route_plans").insert(payload).execute()
    if not p_res.data:
        raise ValueError("route_plans insert returned empty data")
    return str(p_res.data[0]["id"])


def insert_generated_routes(supabase: Client, route_rows: List[Dict[str, Any]]) -> None:
    if not route_rows:
        return
    for batch in chunked(route_rows, 1000):
        supabase.table("generated_routes").insert(batch).execute()


def insert_sales_teams(supabase: Client, plan_id: str, teams: List[TeamConfig]) -> None:
    if not teams:
        return
    rows: List[Dict[str, Any]] = []
    for t in teams:
        rows.append({
            "plan_id": str(plan_id),
            "target_flags": t.flags,
            "personnel": int(t.personnel),
            "strategy": normalize_strategy(t.strategy),
            "lock_level": str(getattr(t, "admin_lock", None) or getattr(t, "lock_level", None) or "NONE"),
            "cycle_mode": str(t.cycle),
        })
    for batch in chunked(rows, 500):
        supabase.table("sales_teams").insert(batch).execute()


def update_plan_store_count(supabase: Client, plan_id: str, store_count: int) -> None:
    """
    Best-effort informational update; should never fail plan creation.
    """
    try:
        supabase.table("route_plans").update({"store_count": int(store_count)}).eq("id", plan_id).execute()
    except Exception as e:
        logger.error(f"update_plan_store_count failed for plan_id={plan_id}: {e}", exc_info=True)


