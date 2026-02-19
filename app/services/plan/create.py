from __future__ import annotations

from typing import Any, Callable, Dict, List, Optional, Set, Tuple

import numpy as np
import pandas as pd
from fastapi import HTTPException
from supabase import Client

from app.core.logger import logger
from app.engine import process_sales_team_routes
from app.models.routing import PlanRequest, TeamConfig
from app.models.enums import EngineVersion
from app.services.plan.common import ensure_effective_date, normalize_strategy, compute_pool_features, get_max_distance_km, safe_error
from app.engine import haversine_distance
from app.services.plan.persist import insert_route_plan_draft, insert_generated_routes, insert_sales_teams, update_plan_store_count
from app.services.plan.read import fetch_plan_data_rows
from app.services.plan.progress import set_progress, clear_progress

# Constants untuk engine version management
DEFAULT_ENGINE_VERSION_FLAG_NAME = "default_engine_version"
DEFAULT_ENGINE_VERSION_FALLBACK = EngineVersion.CURRENT.value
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
    Returns the single supported engine version (CURRENT).
    Engine NEXT has been removed; all routing uses app.engine.
    """
    return EngineVersion.CURRENT.value


def set_default_engine_version(supabase: Client, engine_version: str) -> bool:
    """
    Only CURRENT is supported. Writes to DB for UI consistency; NEXT is no longer available.
    """
    v = str(engine_version or "").strip().upper()
    if v == EngineVersion.NEXT.value:
        raise ValueError("Engine NEXT has been removed. Only CURRENT is supported.")
    if not EngineVersion.is_valid(v):
        raise ValueError(f"engine_version must be one of: {', '.join(EngineVersion.get_all_values())}, got: '{engine_version}'")
    if not supabase:
        return False
    try:
        res = supabase.table("sys_feature_flags").select("id").eq("flag_name", DEFAULT_ENGINE_VERSION_FLAG_NAME).execute()
        payload = {"flag_value": True, "description": v}
        if res.data and len(res.data) > 0 and res.data[0].get("id"):
            supabase.table("sys_feature_flags").update(payload).eq("id", res.data[0]["id"]).execute()
        else:
            supabase.table("sys_feature_flags").insert({"flag_name": DEFAULT_ENGINE_VERSION_FLAG_NAME, **payload}).execute()
        return True
    except Exception as e:
        logger.error(f"[ENGINE] set_default_engine_version failed: {e}", exc_info=True)
        return False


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
    already_assigned: Optional[Set[str]] = None,
) -> Tuple[List[Dict[str, Any]], Set[str]]:
    """
    Generate route rows for one team. Toko hanya diambil yang div_sls-nya masuk flags tim ini.
    Jika already_assigned diberikan, toko yang sudah di-assign ke tim sebelumnya di-exclude
    sehingga tidak ada overlap: setiap toko hanya masuk satu tim (divisi).
    Returns (route_rows, set of customer_code yang di-assign tim ini).
    """
    if int(team.personnel) <= 0:
        return [], set()
    flags: List[str] = team.flags if isinstance(team.flags, list) else [str(team.flags)]
    assigned_this_team: Set[str] = set()
    if already_assigned is None:
        already_assigned = set()

    # Filter: hanya toko yang div_sls-nya ada di flags tim ini (case-insensitive agar TX2DA = tx2da)
    if "div_sls" in df_master.columns:
        flags_upper = {str(f).strip().upper() for f in flags}
        df_pool_raw = df_master[df_master["div_sls"].astype(str).str.strip().str.upper().isin(flags_upper)].copy()
    else:
        logger.warning(f"No div_sls column found, using all stores for flags={flags}")
        df_pool_raw = df_master.copy()

    # Exclude toko yang sudah di-assign ke tim lain (cegah overlap antar tim jika flags overlap)
    if "customer_code" in df_pool_raw.columns and already_assigned:
        before = len(df_pool_raw)
        df_pool_raw = df_pool_raw[~df_pool_raw["customer_code"].astype(str).isin(already_assigned)]
        if len(df_pool_raw) < before:
            logger.info(f"Team flags={flags}: excluded {before - len(df_pool_raw)} stores already assigned to prior team(s)")

    if df_pool_raw.empty:
        logger.warning(f"Skipping team flags={flags}: no stores matched (or all already assigned)")
        return [], set()

    df_pool: pd.DataFrame = compute_pool_features(df_pool_raw, depo_lat, depo_lon, depo_id)
    if df_pool.empty:
        logger.warning(f"Skipping team flags={flags}: no stores with valid coordinates")
        return [], set()

    assigned_this_team = set(df_pool["customer_code"].astype(str).tolist())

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
    return list(rr or []), assigned_this_team


def _diagnose_no_routes(
    df_master: pd.DataFrame,
    sales_teams: List[TeamConfig],
    depo_lat: float,
    depo_lon: float,
) -> str:
    """
    Menghasilkan kalimat penyebab singkat ketika tidak ada rute yang terbentuk.
    Dipanggil setelah semua tim diproses dan route_rows_all kosong.
    """
    if df_master.empty:
        return " Data toko kosong untuk depo ini."
    all_flags: Set[str] = set()
    for t in sales_teams:
        f = t.flags if isinstance(t.flags, list) else [str(t.flags)]
        all_flags.update(str(x) for x in f)
    if "div_sls" not in df_master.columns:
        return " Kolom div_sls tidak ada di data toko."
    matching = df_master[df_master["div_sls"].astype(str).isin(all_flags)]
    if matching.empty:
        return " Tidak ada toko yang div_sls-nya cocok dengan flags tim. Pastikan flags tim (mis. AEGDA) sama dengan nilai div_sls di data toko."
    pool = compute_pool_features(matching.copy(), depo_lat, depo_lon, None)
    if pool.empty:
        return " Toko yang cocok dengan tim tidak memiliki koordinat valid (latitude/longitude). Periksa upload data toko."
    return " Cek konfigurasi tim (flags, personnel) dan data toko (div_sls, koordinat)."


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
        total_stores = len(df_master)
        set_progress(job_id, f"✅ Ditemukan {total_stores} toko")

        # Hitung berapa toko yang div_sls-nya cocok dengan konfigurasi tim (agar user paham jika ada yang tidak ter-routing)
        all_team_flags: Set[str] = set()
        for t in payload.sales_teams:
            f = t.flags if isinstance(t.flags, list) else [str(t.flags)]
            all_team_flags.update(str(x).strip().upper() for x in f)
        if "div_sls" in df_master.columns:
            df_matched_flags = df_master[df_master["div_sls"].astype(str).str.strip().str.upper().isin(all_team_flags)]
            stores_matched_flags = len(df_matched_flags)
        else:
            stores_matched_flags = total_stores
        stores_excluded_by_flags = total_stores - stores_matched_flags
        # Nilai div_sls yang dimiliki toko yang TIDAK cocok flags (agar user tahu kenapa tidak ikut)
        excluded_div_sls_values: List[str] = []
        if stores_excluded_by_flags > 0 and "div_sls" in df_master.columns:
            df_excl = df_master[~df_master["div_sls"].astype(str).str.strip().str.upper().isin(all_team_flags)]
            excluded_div_sls_values = sorted(df_excl["div_sls"].astype(str).str.strip().str.upper().unique().tolist())[:20]
        df_matched = df_master[df_master["div_sls"].astype(str).str.strip().str.upper().isin(all_team_flags)].copy() if "div_sls" in df_master.columns else df_master.copy()
        df_after_coords = compute_pool_features(df_matched, float(d_lat), float(d_lon), payload.depo_id)
        stores_with_valid_coords = len(df_after_coords)
        stores_excluded_by_coords = stores_matched_flags - stores_with_valid_coords

        # Pecah penyebab: berapa toko di-drop karena koordinat invalid vs jarak > max_km (jika div_sls sama, biasanya jarak)
        max_distance_km_used: float = get_max_distance_km(payload.depo_id)
        stores_excluded_by_invalid_coords: int = 0
        stores_excluded_by_distance: int = 0
        if stores_excluded_by_coords > 0 and not df_matched.empty:
            work = df_matched.copy()
            work["latitude"] = pd.to_numeric(work.get("latitude"), errors="coerce")
            work["longitude"] = pd.to_numeric(work.get("longitude"), errors="coerce")
            work = work.dropna(subset=["latitude", "longitude"])
            valid_coords = ((work["latitude"] != 0) | (work["longitude"] != 0)) & (
                np.isfinite(work["latitude"].astype(float)) & np.isfinite(work["longitude"].astype(float))
            )
            work_valid = work[valid_coords]
            n_after_invalid = len(work_valid)
            stores_excluded_by_invalid_coords = stores_matched_flags - n_after_invalid
            if n_after_invalid > 0:
                dists = [haversine_distance(float(d_lat), float(d_lon), float(la), float(lo)) for la, lo in zip(work_valid["latitude"], work_valid["longitude"])]
                stores_excluded_by_distance = sum(1 for d in dists if d > max_distance_km_used)
            else:
                stores_excluded_by_distance = 0

        # Sampel customer_code yang tidak ikut karena koordinat/jarak (untuk diagnosa)
        excluded_coords_sample: List[str] = []
        if stores_excluded_by_coords > 0 and "customer_code" in df_matched.columns:
            in_after = set(df_after_coords["customer_code"].astype(str).tolist())
            excluded_coords_sample = [str(c) for c in df_matched["customer_code"] if str(c) not in in_after][:20]
        if stores_excluded_by_flags > 0 or stores_excluded_by_coords > 0:
            logger.info(
                f"[PLAN] Toko: total={total_stores}, cocok flags={stores_matched_flags}, koordinat valid={stores_with_valid_coords}; "
                f"tidak masuk: {stores_excluded_by_flags} (div_sls), {stores_excluded_by_invalid_coords} (koordinat invalid), {stores_excluded_by_distance} (jarak > {max_distance_km_used} km)"
            )

        # Validasi: minimal satu tim dengan personnel > 0
        if all(int(getattr(t, "personnel", 0) or 0) <= 0 for t in payload.sales_teams):
            set_progress(job_id, "❌ Tidak ada tim dengan sales")
            raise HTTPException(
                400,
                "Tidak ada rute yang bisa dibuat: semua tim memiliki jumlah sales 0. "
                "Atur personnel minimal 1 di konfigurasi tim (Step 3)."
            )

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

        route_rows_all: List[Dict[str, Any]] = []
        assigned_customer_codes: Set[str] = set()  # Cegah overlap: toko yang sudah di-assign tidak masuk tim lain
        total_teams = len(payload.sales_teams)
        set_progress(job_id, f"🔄 Memproses {total_teams} tim...", current=0, total=total_teams)
        
        for idx, team in enumerate(payload.sales_teams, 1):
            team_flags = team.flags if isinstance(team.flags, list) else [str(team.flags)]
            team_flags_str = ", ".join(team_flags)
            set_progress(job_id, f"📋 Memproses tim {idx}/{total_teams}: {team_flags_str} ({team.personnel} sales)", current=idx, total=total_teams)
            
            routes, new_assigned = generate_routes_for_team(
                df_master=df_master,
                depo_id=payload.depo_id,
                depo_lat=float(d_lat),
                depo_lon=float(d_lon),
                plan_id=str(plan_id),
                team=team,
                work_days=int(payload.work_days),
                target_buffer_percent=int(payload.target_buffer_percent),
                engine_fn=process_sales_team_routes,
                already_assigned=assigned_customer_codes,
            )
            route_rows_all.extend(routes)
            assigned_customer_codes |= new_assigned
            set_progress(job_id, f"✅ Tim {team_flags_str} selesai: {len(routes)} rute dibuat", current=idx, total=total_teams)

        if not route_rows_all:
            set_progress(job_id, "❌ Tidak ada rute yang bisa dibuat")
            detail = _diagnose_no_routes(df_master, payload.sales_teams, float(d_lat), float(d_lon))
            raise HTTPException(400, "Tidak ada rute yang bisa dibuat (cek team config / data toko)." + detail)

        set_progress(job_id, f"💾 Menyimpan {len(route_rows_all)} rute ke database...")
        insert_generated_routes(supabase, route_rows_all)
        insert_sales_teams(supabase, str(plan_id), payload.sales_teams)
        stores_assigned = len(assigned_customer_codes)
        update_plan_store_count(supabase, str(plan_id), len(route_rows_all))
        
        set_progress(job_id, "📊 Memuat data plan...")
        data = fetch_plan_data_rows(supabase, str(plan_id))
        
        set_progress(job_id, f"✅ Plan berhasil dibuat! {stores_assigned} toko ter-assign")
        
        # Ringkasan agar user paham jika total outlet > yang ter-routing
        summary = {
            "total_stores": total_stores,
            "stores_assigned": stores_assigned,
            "stores_excluded_by_flags": stores_excluded_by_flags,
            "stores_excluded_by_coords": stores_excluded_by_coords,
            "stores_excluded_by_invalid_coords": stores_excluded_by_invalid_coords,
            "stores_excluded_by_distance": stores_excluded_by_distance,
            "max_distance_km_used": max_distance_km_used,
            "excluded_coords_sample": excluded_coords_sample,
            "excluded_div_sls_values": excluded_div_sls_values,
            "team_flags": list(all_team_flags),
        }
        if stores_excluded_by_flags > 0 or stores_excluded_by_coords > 0:
            logger.info(f"[PLAN] Summary: {summary}")
        
        return {
            "status": "success",
            "plan_id": str(plan_id),
            "plan_name": plan_name,
            "data": data,
            "job_id": job_id,
            "summary": summary,
        }
    except HTTPException:
        rollback_plan(supabase, plan_id)
        raise
    except Exception as e:
        rollback_plan(supabase, plan_id)
        err_str = str(e).lower()
        if "connection" in err_str or "10054" in err_str or "forcibly closed" in err_str or "reset" in err_str or "timeout" in err_str:
            raise safe_error(
                "Koneksi ke database terputus saat memproses. Silakan coba lagi. (Timeout client sudah diperpanjang; restart server jika baru diubah.)",
                details=str(e),
            )
        raise safe_error("Gagal membuat plan", details=str(e))


