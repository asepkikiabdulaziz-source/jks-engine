from __future__ import annotations

from typing import Any, Dict, List, Optional

from supabase import Client

from app.core.logger import logger


def fetch_plan_data_rows(supabase: Client, plan_id: str) -> List[Dict[str, Any]]:
    # Fetch all records using cursor-based pagination (lebih reliable daripada range)
    # Menggunakan customer_code sebagai cursor untuk pagination
    # FIXED: Menggunakan cursor-based pagination untuk menghindari limit 1000 rows
    all_data: List[Dict[str, Any]] = []
    page_size = 1000
    last_customer_code = None
    
    while True:
        # Create new query object in each iteration
        query = supabase.table("view_plan_details").select(
            "plan_id, customer_code, customer_name, latitude, longitude, kelurahan, kecamatan, "
            "sales_person_name, day_of_week, visit_ganjil, visit_genap, visit_order, div_sls"
        ).eq("plan_id", plan_id).order("customer_code")
        
        # Use cursor-based pagination: fetch next page after last_customer_code
        if last_customer_code:
            query = query.gt("customer_code", last_customer_code)
        
        # Limit to page_size
        res = query.limit(page_size).execute()
        
        if not res.data or len(res.data) == 0:
            break
        
        all_data.extend(res.data)
        
        # If we got less than page_size, we've reached the end
        if len(res.data) < page_size:
            break
        
        # Update cursor untuk next page
        last_customer_code = res.data[-1].get("customer_code")
        
        # Safety limit to prevent infinite loop
        if len(all_data) > 100000:
            from app.core.logger import logger
            logger.warning(f"Pagination safety limit reached at {len(all_data)} records for plan {plan_id}")
            break
    
    out: List[Dict[str, Any]] = []
    for r in all_data:
        out.append({
            "customer_code": r.get("customer_code"),
            "customer_name": r.get("customer_name"),
            "latitude": r.get("latitude"),
            "longitude": r.get("longitude"),
            "role_type": r.get("div_sls"),  # Gunakan div_sls sebagai role_type (role_type sudah tidak ada di master_stores)
            "kelurahan": r.get("kelurahan"),
            "kecamatan": r.get("kecamatan"),
            "Sales_Name": r.get("sales_person_name"),
            "Hari": r.get("day_of_week"),
            "Visit_Ganjil": r.get("visit_ganjil"),
            "Visit_Genap": r.get("visit_genap"),
            "Urutan_Ganjil": (r.get("visit_order") if r.get("visit_ganjil") else 0),
            "Urutan_Genap": (r.get("visit_order") if r.get("visit_genap") else 0),
            "plan_id": r.get("plan_id"),
        })
    return out


def fetch_plans_list(supabase: Client, depo_id: Optional[str]) -> List[Dict[str, Any]]:
    # Fetch all plans using pagination (Supabase default limit is 1000)
    # IMPORTANT: Create new query object in each iteration to avoid state reuse issues
    all_plans_data: List[Dict[str, Any]] = []
    page_size = 1000
    start = 0
    
    while True:
        # Create new query object in each iteration
        query = supabase.table("route_plans").select("id, depo_id, plan_name, effective_date, created_at, status, version, store_count")
        if depo_id:
            query = query.eq("depo_id", depo_id)
        
        res = query.order("created_at", desc=True).range(start, start + page_size - 1).execute()
        if not res.data or len(res.data) == 0:
            break
        all_plans_data.extend(res.data)
        if len(res.data) < page_size:
            break
        start += page_size
    
    plans: List[Dict[str, Any]] = [p for p in all_plans_data if p.get("status") != "archived"]
    if not plans:
        return []

    plan_ids: List[str] = [p["id"] for p in plans if p.get("id")]
    
    # Fetch all teams using pagination (Supabase default limit is 1000)
    all_teams_data: List[Dict[str, Any]] = []
    start = 0
    max_retries = 3
    
    while True:
        retry_count = 0
        success = False
        teams_res = None
        
        while retry_count < max_retries and not success:
            try:
                # Create new query object in each iteration
                teams_query = supabase.table("sales_teams").select(
                    "plan_id, target_flags, personnel, strategy, lock_level, cycle_mode"
                ).in_("plan_id", plan_ids)
                
                teams_res = teams_query.range(start, start + page_size - 1).execute()
                success = True
                
            except Exception as e:
                retry_count += 1
                if retry_count >= max_retries:
                    logger.error(f"[FETCH_PLANS_LIST] Failed to fetch teams after {max_retries} retries: {e}", exc_info=True)
                    # Continue with partial data rather than crashing
                    teams_res = None
                    break
                logger.warning(f"[FETCH_PLANS_LIST] Retry {retry_count}/{max_retries} for teams query: {e}")
                import time
                time.sleep(0.5 * retry_count)  # Exponential backoff
        
        if not success or teams_res is None or not teams_res.data or len(teams_res.data) == 0:
            break
            
        all_teams_data.extend(teams_res.data)
        if len(teams_res.data) < page_size:
            break
        start += page_size
    
    # Create teams_res object with all_teams_data
    class TeamsResult:
        def __init__(self, data):
            self.data = data
    teams_res = TeamsResult(all_teams_data)

    teams_by_plan: Dict[str, List[Dict[str, Any]]] = {}
    for t in (teams_res.data or []):
        pid = t.get("plan_id")
        if pid:
            teams_by_plan.setdefault(pid, []).append(t)

    out: List[Dict[str, Any]] = []
    for plan in plans:
        pid = plan["id"]
        teams_detail: List[Dict[str, Any]] = []
        strategies: List[str] = []
        for team in teams_by_plan.get(pid, []):
            teams_detail.append({
                "flags": team.get("target_flags", []),
                "personnel": team.get("personnel", 0),
                "strategy": team.get("strategy", ""),
                "lock_level": team.get("lock_level", "NONE"),
                "cycle": team.get("cycle_mode", "M1"),
            })
            strategies.append(team.get("strategy", ""))

        out.append({
            "id": pid,
            "depo_id": plan.get("depo_id"),
            "plan_name": plan.get("plan_name", f"Plan_{pid}"),
            "effective_date": plan.get("effective_date", ""),
            "created_at": plan.get("created_at", ""),
            "status": plan.get("status") or "draft",
            "version": plan.get("version") or 1,
            "store_count": int(plan.get("store_count") or 0),
            "strategies": " + ".join(list(set(strategies))) if strategies else "Unknown",
            "teams": teams_detail,
        })
    return out


