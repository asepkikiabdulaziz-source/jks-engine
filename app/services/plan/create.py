from __future__ import annotations

from typing import Any, Callable, Dict, List, Optional, Tuple

import pandas as pd
from fastapi import HTTPException
from supabase import Client

from app.core.logger import logger
from app.engine import process_sales_team_routes
from app.models.routing import PlanRequest, TeamConfig
from app.models.enums import EngineVersion
from app.services.plan.common import ensure_effective_date, normalize_strategy, compute_pool_features, safe_error
from app.services.plan.persist import insert_route_plan_draft, insert_generated_routes, insert_sales_teams, update_plan_store_count
from app.services.plan.read import fetch_plan_data_rows
from app.services.plan.progress import set_progress, clear_progress
from app.auth import can_access_all_regions

# Constants untuk engine version management
DEFAULT_ENGINE_VERSION_FLAG_NAME = "default_engine_version"
DEFAULT_ENGINE_VERSION_FALLBACK = EngineVersion.CURRENT.value
# Note: Untuk check ADMIN_HQ, gunakan can_access_all_regions() yang database-driven
# Constant ini hanya untuk dokumentasi/reference, tidak digunakan untuk comparison


def fetch_depo_coords(supabase: Client, depo_id: str) -> Tuple[float, float]:
    d_res = supabase.table("master_depos").select("depo_id, lat, lon").eq("depo_id", depo_id).execute()
    if not d_res.data:
        raise HTTPException(404, f"Depo dengan ID {depo_id} tidak ditemukan di database")
    depo = d_res.data[0]
    try:
        return (float(depo.get("lat")), float(depo.get("lon")))
    except Exception as e:
        raise HTTPException(400, f"Koordinat depo {depo_id} tidak valid: {e}")


def fetch_master_stores_df(supabase: Client, depo_id: str) -> pd.DataFrame:
    """
    Fetch master stores from database.
    Uses div_sls instead of role_type (role_type column removed from master_stores).
    Note: Supabase PostgREST has default limit of 1000 rows, so we use pagination to fetch all records.
    FIXED: Menggunakan cursor-based pagination dengan customer_code untuk menghindari limit 1000 rows.
    """
    # Fetch all records using cursor-based pagination (lebih reliable daripada range)
    # Menggunakan customer_code sebagai cursor untuk pagination
    all_data: List[Dict[str, Any]] = []
    page_size = 1000
    last_customer_code = None
    
    while True:
        # Create new query object in each iteration
        query = supabase.table("master_stores").select(
            "id, customer_code, customer_name, latitude, longitude, div_sls, kecamatan, kelurahan"
        ).eq("depo_id", depo_id).order("customer_code")
        
        # Use cursor-based pagination: fetch next page after last_customer_code
        if last_customer_code:
            query = query.gt("customer_code", last_customer_code)
        
        # Limit to page_size
        s_res = query.limit(page_size).execute()
        
        if not s_res.data or len(s_res.data) == 0:
            break
        
        all_data.extend(s_res.data)
        
        # If we got less than page_size, we've reached the end
        if len(s_res.data) < page_size:
            break
        
        # Update cursor untuk next page
        last_customer_code = s_res.data[-1].get("customer_code")
        
        # Safety limit to prevent infinite loop
        if len(all_data) > 100000:
            logger.warning(f"Pagination safety limit reached at {len(all_data)} records")
            break
    
    df_master: pd.DataFrame = pd.DataFrame(all_data)
    if df_master.empty:
        raise HTTPException(400, "Toko Kosong")
    if "customer_code" not in df_master.columns or "id" not in df_master.columns:
        raise HTTPException(500, "Format master_stores tidak sesuai (missing id/customer_code)")
    
    # Validate div_sls - wajib tidak boleh kosong
    if "div_sls" not in df_master.columns:
        raise HTTPException(500, "Format master_stores tidak sesuai (missing div_sls column)")
    
    # Check for empty div_sls values
    empty_div_sls = df_master["div_sls"].isna() | (df_master["div_sls"].astype(str).str.strip() == '')
    if empty_div_sls.any():
        empty_count = empty_div_sls.sum()
        logger.error(f"[PLAN] Found {empty_count} stores with empty div_sls in depo {depo_id}")
        raise HTTPException(400, f"Data tidak valid: {empty_count} toko memiliki div_sls kosong. Harap perbaiki data terlebih dahulu.")
    
    # Create role_type column from div_sls for backward compatibility with engine
    df_master["role_type"] = df_master["div_sls"]
    
    return df_master


def compute_plan_name(supabase: Client, depo_id: str, effective_date: str) -> Tuple[str, int]:
    date_str: str = effective_date.replace("-", "")
    depo_upper: str = depo_id.upper().replace(" ", "_")
    existing = supabase.table("route_plans").select("version").eq("depo_id", depo_id).eq("effective_date", effective_date).execute()
    max_version: int = max([p.get("version", 0) for p in (existing.data or [])], default=0)
    next_version: int = max_version + 1
    return (f"{depo_upper}_{date_str}_V{next_version}", next_version)


def get_default_engine_version(supabase: Client) -> str:
    """
    Get default engine version from sys_feature_flags.
    Returns DEFAULT_ENGINE_VERSION_FALLBACK if not set or on error.
    Engine version disimpan di field 'description'.
    
    Args:
        supabase: Supabase client instance
        
    Returns:
        Engine version string ("CURRENT" or "NEXT")
        
    Raises:
        Logs warning but does not raise exception (fail-safe fallback)
    """
    try:
        if not supabase:
            logger.error("[ENGINE] Supabase client is None, using fallback engine version")
            return DEFAULT_ENGINE_VERSION_FALLBACK
        
        # Select description field untuk mendapatkan engine version
        res = supabase.table("sys_feature_flags").select("description").eq("flag_name", DEFAULT_ENGINE_VERSION_FLAG_NAME).execute()
        
        if res.data and len(res.data) > 0:
            desc = res.data[0].get("description", "")
            if desc and desc.strip():
                engine_version = desc.strip().upper()
                # Validasi menggunakan enum
                if EngineVersion.is_valid(engine_version):
                    logger.info(f"[ENGINE] Default engine version loaded from database: {engine_version}")
                    return engine_version
                else:
                    logger.error(f"[ENGINE] Invalid engine version in database: '{engine_version}', expected {EngineVersion.get_all_values()}, using fallback")
                    return DEFAULT_ENGINE_VERSION_FALLBACK
            else:
                logger.warning(f"[ENGINE] Default engine description is empty in database, using fallback: {DEFAULT_ENGINE_VERSION_FALLBACK}")
                return DEFAULT_ENGINE_VERSION_FALLBACK
        else:
            logger.warning(f"[ENGINE] Default engine version flag not found in database, using fallback: {DEFAULT_ENGINE_VERSION_FALLBACK}")
            return DEFAULT_ENGINE_VERSION_FALLBACK
    except Exception as e:
        logger.error(f"[ENGINE] Failed to get default engine version from database: {e}", exc_info=True)
        return DEFAULT_ENGINE_VERSION_FALLBACK


def set_default_engine_version(supabase: Client, engine_version: str) -> bool:
    """
    Set default engine version in sys_feature_flags.
    Only ADMIN_HQ can call this (permission check harus dilakukan di router).
    
    Args:
        supabase: Supabase client instance
        engine_version: Engine version string ("CURRENT" or "NEXT")
        
    Returns:
        True if successful, False otherwise
        
    Raises:
        ValueError: If engine_version is not valid
    """
    if not supabase:
        logger.error("[ENGINE] Supabase client is None, cannot set default engine version")
        return False
    
    # Normalize dan validasi engine version
    engine_version = str(engine_version or DEFAULT_ENGINE_VERSION_FALLBACK).strip().upper()
    if not EngineVersion.is_valid(engine_version):
        valid_values = ", ".join(EngineVersion.get_all_values())
        error_msg = f"engine_version must be one of: {valid_values}, got: '{engine_version}'"
        logger.error(f"[ENGINE] {error_msg}")
        raise ValueError(error_msg)
    
    try:
        # Check if record exists first
        check_res = supabase.table("sys_feature_flags").select("id").eq("flag_name", DEFAULT_ENGINE_VERSION_FLAG_NAME).execute()
        
        if check_res.data and len(check_res.data) > 0:
            # Update existing record
            record_id = check_res.data[0].get("id")
            if not record_id:
                logger.error(f"[ENGINE] Record exists but missing id for flag '{DEFAULT_ENGINE_VERSION_FLAG_NAME}'")
                return False
            
            update_res = supabase.table("sys_feature_flags").update({
                "flag_value": True,  # Just a flag to indicate it's set
                "description": engine_version,
            }).eq("id", record_id).execute()
            
            if update_res.data:
                logger.info(f"[ENGINE] Default engine version updated to {engine_version}")
                return True
            else:
                logger.error(f"[ENGINE] Update query returned no data for flag '{DEFAULT_ENGINE_VERSION_FLAG_NAME}'")
                return False
        else:
            # Insert new record
            insert_res = supabase.table("sys_feature_flags").insert({
                "flag_name": DEFAULT_ENGINE_VERSION_FLAG_NAME,
                "flag_value": True,  # Just a flag to indicate it's set
                "description": engine_version,
            }).execute()
            
            if insert_res.data:
                logger.info(f"[ENGINE] Default engine version inserted as {engine_version}")
                return True
            else:
                logger.error(f"[ENGINE] Insert query returned no data for flag '{DEFAULT_ENGINE_VERSION_FLAG_NAME}'")
                return False
    except ValueError:
        raise  # Re-raise ValueError as-is
    except Exception as e:
        logger.error(f"[ENGINE] Failed to set default engine version: {e}", exc_info=True)
        return False


def pick_engine_fn(engine_version: str, current_user: Any = None, supabase: Client = None) -> Callable[..., Any]:
    """
    Pick engine function based on engine_version and user role.
    
    Rules:
    - ADMIN_HQ: Can override with engine_version from payload (for testing/research)
    - Non-ADMIN_HQ: Must use default engine version set by ADMIN_HQ (ignores payload engine_version)
    
    Args:
        engine_version: Engine version from payload (may be ignored for non-ADMIN_HQ)
        current_user: Current user object (to check role_level)
        supabase: Supabase client (to get default engine version)
    """
    # Check if user is ADMIN_HQ
    is_admin_hq: bool = False
    if current_user and supabase:
        try:
            role_level: str = getattr(current_user, "role_level", "") or getattr(current_user, "role", "")
            is_admin_hq = can_access_all_regions(role_level) if role_level else False
        except Exception as e:
            logger.warning(f"[ENGINE] Failed to check user role: {e}")
    
    # Non-ADMIN_HQ: Use default engine version (ignore payload)
    if not is_admin_hq and supabase:
        engine_version = get_default_engine_version(supabase)
        logger.info(f"[ENGINE] Non-ADMIN_HQ user: using default engine version '{engine_version}'")
    else:
        # ADMIN_HQ: Can use payload engine_version (or default if not provided)
        if not engine_version or engine_version.strip() == "":
            if supabase:
                engine_version = get_default_engine_version(supabase)
            else:
                engine_version = "CURRENT"
        logger.info(f"[ENGINE] ADMIN_HQ user: using engine version '{engine_version}' from payload")
    
    use_next: bool = str(engine_version or DEFAULT_ENGINE_VERSION_FALLBACK).strip().upper() == EngineVersion.NEXT.value
    if not use_next:
        return process_sales_team_routes
    try:
        from app.engine_next import process_sales_team_routes_next  # local import
        return process_sales_team_routes_next
    except Exception as e:
        logger.warning(f"[ENGINE] Failed to import engine_next, fallback to CURRENT: {e}")
        return process_sales_team_routes


def rollback_plan(supabase: Client, plan_id: Optional[str]) -> None:
    if not plan_id:
        return
    try:
        supabase.table("generated_routes").delete().eq("plan_id", plan_id).execute()
        supabase.table("sales_teams").delete().eq("plan_id", plan_id).execute()
        supabase.table("route_plans").delete().eq("id", plan_id).execute()
    except Exception as rb_err:
        logger.error(f"Rollback failed for plan {plan_id}: {rb_err}", exc_info=True)


def generate_routes_for_team(
    df_master: pd.DataFrame,
    depo_id: str,
    depo_lat: float,
    depo_lon: float,
    plan_id: str,
    team: TeamConfig,
    work_days: int,
    target_buffer_percent: int,
    engine_fn: Callable[..., Any],
) -> List[Dict[str, Any]]:
    if int(team.personnel) <= 0:
        return []
    flags: List[str] = team.flags if isinstance(team.flags, list) else [str(team.flags)]

    # Use div_sls from master_stores (role_type column removed)
    if "div_sls" in df_master.columns:
        df_pool_raw: pd.DataFrame = df_master[df_master["div_sls"].astype(str).isin([str(f) for f in flags])].copy()
    else:
        logger.warning(f"No div_sls column found, using all stores for flags={flags}")
        df_pool_raw = df_master.copy()

    if df_pool_raw.empty:
        logger.warning(f"Skipping team flags={flags}: no stores matched in master_stores")
        return []

    df_pool: pd.DataFrame = compute_pool_features(df_pool_raw, depo_lat, depo_lon)
    if df_pool.empty:
        logger.warning(f"Skipping team flags={flags}: no stores with valid coordinates")
        return []

    team.strategy = normalize_strategy(team.strategy)
    rr, _ = engine_fn(
        df_pool=df_pool,
        df_master=df_master,
        depo_id=depo_id,
        depo_lat=depo_lat,
        depo_lon=depo_lon,
        plan_id=plan_id,
        team=team,
        work_days=int(work_days),
        target_buffer_percent=int(target_buffer_percent),
    )
    return list(rr or [])


def create_plan_service(supabase: Client, payload: PlanRequest, current_user: Any) -> Dict[str, Any]:
    plan_id: Optional[str] = None
    # Use job_id from payload if provided, otherwise generate one
    import time
    job_id = payload.job_id or f"create-plan-{payload.depo_id}-{int(time.time() * 1000)}"
    
    try:
        set_progress(job_id, "🚀 Memulai pembuatan plan routing...")
        
        payload.effective_date = ensure_effective_date(payload.effective_date)
        set_progress(job_id, "📍 Mengambil koordinat depo...")
        d_lat, d_lon = fetch_depo_coords(supabase, payload.depo_id)
        
        set_progress(job_id, "📊 Memuat data toko dari database...")
        df_master = fetch_master_stores_df(supabase, payload.depo_id)
        set_progress(job_id, f"✅ Ditemukan {len(df_master)} toko")

        set_progress(job_id, "📝 Membuat draft plan...")
        plan_name, next_version = compute_plan_name(supabase, payload.depo_id, payload.effective_date)
        created_by: Optional[str] = getattr(current_user, "login_code", None)
        plan_id = insert_route_plan_draft(
            supabase=supabase,
            depo_id=payload.depo_id,
            plan_name=plan_name,
            effective_date=payload.effective_date,
            version=next_version,
            created_by=created_by,
        )
        set_progress(job_id, f"✅ Plan draft dibuat: {plan_name}")

        set_progress(job_id, "⚙️ Memilih engine routing...")
        engine_fn = pick_engine_fn(
            getattr(payload, "engine_version", DEFAULT_ENGINE_VERSION_FALLBACK),
            current_user=current_user,
            supabase=supabase
        )
        engine_name = "NEXT" if "next" in str(engine_fn).lower() else "CURRENT"
        set_progress(job_id, f"✅ Menggunakan engine: {engine_name}")
        
        route_rows_all: List[Dict[str, Any]] = []
        total_teams = len(payload.sales_teams)
        set_progress(job_id, f"🔄 Memproses {total_teams} tim...", current=0, total=total_teams)
        
        for idx, team in enumerate(payload.sales_teams, 1):
            team_flags = team.flags if isinstance(team.flags, list) else [str(team.flags)]
            team_flags_str = ", ".join(team_flags)
            set_progress(job_id, f"📋 Memproses tim {idx}/{total_teams}: {team_flags_str} ({team.personnel} sales)", current=idx, total=total_teams)
            
            routes = generate_routes_for_team(
                df_master=df_master,
                depo_id=payload.depo_id,
                depo_lat=float(d_lat),
                depo_lon=float(d_lon),
                plan_id=str(plan_id),
                team=team,
                work_days=int(payload.work_days),
                target_buffer_percent=int(payload.target_buffer_percent),
                engine_fn=engine_fn,
            )
            route_rows_all.extend(routes)
            set_progress(job_id, f"✅ Tim {team_flags_str} selesai: {len(routes)} rute dibuat", current=idx, total=total_teams)

        if not route_rows_all:
            set_progress(job_id, "❌ Tidak ada rute yang bisa dibuat")
            raise HTTPException(400, "Tidak ada rute yang bisa dibuat (cek team config / data toko)")

        set_progress(job_id, f"💾 Menyimpan {len(route_rows_all)} rute ke database...")
        insert_generated_routes(supabase, route_rows_all)
        insert_sales_teams(supabase, str(plan_id), payload.sales_teams)
        update_plan_store_count(supabase, str(plan_id), len(route_rows_all))
        
        set_progress(job_id, "📊 Memuat data plan...")
        data = fetch_plan_data_rows(supabase, str(plan_id))
        
        set_progress(job_id, f"✅ Plan berhasil dibuat! {len(data)} toko ter-assign")
        
        # Clear progress after completion (with delay to allow frontend to read it)
        # Progress will be cleared by frontend after reading
        
        return {"status": "success", "plan_id": str(plan_id), "plan_name": plan_name, "data": data, "job_id": job_id}
    except HTTPException:
        rollback_plan(supabase, plan_id)
        raise
    except Exception as e:
        rollback_plan(supabase, plan_id)
        raise safe_error("Gagal membuat plan", details=str(e))


