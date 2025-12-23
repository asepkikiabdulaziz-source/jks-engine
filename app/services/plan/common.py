from __future__ import annotations

from datetime import date
from typing import Any, Dict, List, Optional

import numpy as np
import pandas as pd
from fastapi import HTTPException

from app.core.config import settings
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
    s: str = (raw or "").strip().upper()
    return "CROSSDOCK" if s == "DONUT" else s


def compute_pool_features(df_pool: pd.DataFrame, depo_lat: float, depo_lon: float) -> pd.DataFrame:
    """
    Add computed columns required by engines:
    - C_LAT, C_LONG, C_DIST, C_ANG
    """
    work: pd.DataFrame = df_pool.copy()
    work["latitude"] = pd.to_numeric(work.get("latitude"), errors="coerce")
    work["longitude"] = pd.to_numeric(work.get("longitude"), errors="coerce")
    work = work.dropna(subset=["latitude", "longitude"]).reset_index(drop=True)

    lats: np.ndarray = work["latitude"].to_numpy(dtype=float)
    lons: np.ndarray = work["longitude"].to_numpy(dtype=float)
    work["C_LAT"] = lats
    work["C_LONG"] = lons
    work["C_DIST"] = np.array([haversine_distance(depo_lat, depo_lon, la, lo) for la, lo in zip(lats, lons)], dtype=float)
    work["C_ANG"] = np.array([calculate_bearing(depo_lat, depo_lon, la, lo) for la, lo in zip(lats, lons)], dtype=float)

    work["kecamatan"] = (work["kecamatan"].fillna("").astype(str) if "kecamatan" in work.columns else "")
    work["kelurahan"] = (work["kelurahan"].fillna("").astype(str) if "kelurahan" in work.columns else "")
    return work


