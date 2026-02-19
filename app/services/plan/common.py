from __future__ import annotations

from datetime import date
from typing import Any, Dict, List, Optional

import numpy as np
import pandas as pd
from fastapi import HTTPException

from app.core.config import settings
from app.core.supabase_singleton import supabase
from app.core.logger import logger
from app.engine import haversine_distance, calculate_bearing


def safe_error(message: str, status_code: int = 500, details: Optional[str] = None) -> HTTPException:
    """
    Hide internals in production but keep `detail` string for frontend compatibility.
    """
    if settings.is_production:
        return HTTPException(status_code=status_code, detail=message)
    error_detail: str = message if not details else f"{message}: {details}"
    return HTTPException(status_code=status_code, detail=error_detail)


def ensure_effective_date(raw: Optional[str]) -> str:
    return raw or str(date.today())


def chunked(items: List[Dict[str, Any]], chunk_size: int) -> List[List[Dict[str, Any]]]:
    if chunk_size <= 0:
        return [items]
    return [items[i : i + chunk_size] for i in range(0, len(items), chunk_size)]


def normalize_strategy(raw: str) -> str:
    """Normalize strategy name for persistence. DONUT/CROSSDOCK (unimplemented) → NATURAL."""
    s: str = (raw or "").strip().upper()
    if s in ("DONUT", "CROSSDOCK"):
        return "NATURAL"
    return s


def get_max_distance_km(depo_id: str) -> float:
    """
    Get maksimum jarak dari depo (dalam km) untuk validasi.
    
    Priority:
    1. max_distance_km dari master_depos table (jika ada)
    2. default_max_distance_km dari config (default: 100 km)
    
    Args:
        depo_id: ID depo
        
    Returns:
        Maksimum jarak dalam km (float)
    """
    from app.core.supabase_singleton import supabase
    from app.core.logger import logger
    
    try:
        depo_res = supabase.table("master_depos").select("max_distance_km").eq("depo_id", depo_id).single().execute()
        if depo_res.data and depo_res.data.get("max_distance_km") is not None:
            max_dist = float(depo_res.data.get("max_distance_km"))
            if max_dist > 0:
                logger.debug(f"[GET_MAX_DISTANCE] Using depo-specific max_distance_km={max_dist} km for depo {depo_id}")
                return max_dist
    except Exception as e:
        # Column mungkin belum ada di database, atau depo tidak ditemukan
        logger.debug(f"[GET_MAX_DISTANCE] Could not fetch max_distance_km from database for depo {depo_id}: {e}. Using default.")
    
    # Fallback ke config default
    default = settings.default_max_distance_km
    logger.debug(f"[GET_MAX_DISTANCE] Using default max_distance_km={default} km for depo {depo_id}")
    return default


def compute_pool_features(df_pool: pd.DataFrame, depo_lat: float, depo_lon: float, depo_id: Optional[str] = None) -> pd.DataFrame:
    """
    Add computed columns required by engines:
    - C_LAT, C_LONG, C_DIST, C_ANG
    ✅ FIX: Filter out invalid coordinates (NaN, inf, 0,0) untuk mencegah warning dari k_means_constrained.
    
    Args:
        df_pool: DataFrame dengan kolom latitude, longitude
        depo_lat: Latitude depo
        depo_lon: Longitude depo
        depo_id: Optional depo_id untuk mendapatkan max_distance_km dari database
    """
    import numpy as np
    from app.core.logger import logger
    
    work: pd.DataFrame = df_pool.copy()
    work["latitude"] = pd.to_numeric(work.get("latitude"), errors="coerce")
    work["longitude"] = pd.to_numeric(work.get("longitude"), errors="coerce")
    
    # ✅ FIX: Filter NaN dan inf sebelum dropna
    initial_count = len(work)
    work = work.dropna(subset=["latitude", "longitude"]).reset_index(drop=True)
    dropped_nan = initial_count - len(work)
    if dropped_nan > 0:
        logger.warning(f"[COMPUTE_FEATURES] Dropped {dropped_nan} stores: latitude/longitude kosong atau bukan angka")

    # ✅ FIX: Filter koordinat invalid (0,0 atau inf)
    if len(work) > 0:
        valid_coords = (
            (work["latitude"] != 0) | (work["longitude"] != 0)  # Bukan (0,0)
        ) & (
            np.isfinite(work["latitude"]) & np.isfinite(work["longitude"])  # Bukan inf
        )
        invalid_count = (~valid_coords).sum()
        if invalid_count > 0:
            logger.warning(f"[COMPUTE_FEATURES] Dropped {invalid_count} stores: koordinat (0,0) atau inf. Perbaiki latitude/longitude di data toko.")
            work = work[valid_coords].reset_index(drop=True)

    total_dropped_coords = initial_count - len(work)
    if total_dropped_coords > 0:
        logger.info(f"[COMPUTE_FEATURES] Total tidak ikut routing karena koordinat invalid: {total_dropped_coords} dari {initial_count} toko")

    if len(work) == 0:
        logger.error(f"[COMPUTE_FEATURES] No valid coordinates after filtering! Initial count: {initial_count}")
        return work

    lats: np.ndarray = work["latitude"].to_numpy(dtype=float)
    lons: np.ndarray = work["longitude"].to_numpy(dtype=float)
    
    # ✅ FIX: Validasi final sebelum assign
    if np.any(~np.isfinite(lats)) or np.any(~np.isfinite(lons)):
        logger.error(f"[COMPUTE_FEATURES] Found non-finite values after filtering! This should not happen.")
        valid_mask = np.isfinite(lats) & np.isfinite(lons)
        work = work[valid_mask].reset_index(drop=True)
        lats = lats[valid_mask]
        lons = lons[valid_mask]
    
    work["C_LAT"] = lats
    work["C_LONG"] = lons
    work["C_DIST"] = np.array([haversine_distance(depo_lat, depo_lon, la, lo) for la, lo in zip(lats, lons)], dtype=float)
    work["C_ANG"] = np.array([calculate_bearing(depo_lat, depo_lon, la, lo) for la, lo in zip(lats, lons)], dtype=float)

    # ✅ NEW: Filter toko yang terlalu jauh dari depo (outlier detection)
    MAX_DISTANCE_KM = get_max_distance_km(depo_id) if depo_id else settings.default_max_distance_km
    if len(work) > 0:
        valid_distance = work["C_DIST"] <= MAX_DISTANCE_KM
        outlier_count = (~valid_distance).sum()
        if outlier_count > 0:
            outlier_stores = work[~valid_distance][['customer_code', 'C_DIST']].head(10)
            logger.warning(
                f"[COMPUTE_FEATURES] Dropped {outlier_count} stores: jarak dari depo > {MAX_DISTANCE_KM} km. "
                f"Sample: {outlier_stores.to_string()}"
            )
            work = work[valid_distance].reset_index(drop=True)
        else:
            logger.debug(f"[COMPUTE_FEATURES] Batas jarak {MAX_DISTANCE_KM} km: tidak ada toko yang di-drop (semua dalam jangkauan)")

    work["kecamatan"] = (work["kecamatan"].fillna("").astype(str) if "kecamatan" in work.columns else "")
    work["kelurahan"] = (work["kelurahan"].fillna("").astype(str) if "kelurahan" in work.columns else "")
    return work


