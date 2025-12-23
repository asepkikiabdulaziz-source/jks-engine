from __future__ import annotations

from typing import Tuple

import numpy as np
import pandas as pd

from app.core.logger import logger
from app.engine import calculate_bearing, haversine_distance


def ensure_required_columns(df_pool: pd.DataFrame) -> pd.DataFrame:
    """
    Ensure expected columns exist to avoid KeyError.
    """
    work: pd.DataFrame = df_pool.copy()
    if "kecamatan" not in work.columns:
        work["kecamatan"] = ""
    if "kelurahan" not in work.columns:
        work["kelurahan"] = ""
    return work


def compute_features_if_missing(
    df_pool: pd.DataFrame,
    depo_lat: float,
    depo_lon: float,
) -> pd.DataFrame:
    """
    Ensure df_pool contains: C_LAT, C_LONG, C_DIST, C_ANG.
    If missing, compute from latitude/longitude with depot reference.
    """
    work: pd.DataFrame = ensure_required_columns(df_pool)

    required: Tuple[str, ...] = ("C_LAT", "C_LONG", "C_DIST", "C_ANG")
    if all(col in work.columns for col in required):
        return work

    if "latitude" not in work.columns or "longitude" not in work.columns:
        logger.warning("[engine_next] df_pool missing latitude/longitude; cannot compute features safely.")
        return work

    work["latitude"] = pd.to_numeric(work["latitude"], errors="coerce")
    work["longitude"] = pd.to_numeric(work["longitude"], errors="coerce")
    work = work.dropna(subset=["latitude", "longitude"]).reset_index(drop=True)

    lats: np.ndarray = work["latitude"].to_numpy(dtype=float)
    lons: np.ndarray = work["longitude"].to_numpy(dtype=float)

    work["C_LAT"] = lats
    work["C_LONG"] = lons
    work["C_DIST"] = np.array([haversine_distance(depo_lat, depo_lon, la, lo) for la, lo in zip(lats, lons)], dtype=float)
    work["C_ANG"] = np.array([calculate_bearing(depo_lat, depo_lon, la, lo) for la, lo in zip(lats, lons)], dtype=float)

    work["kecamatan"] = work["kecamatan"].fillna("").astype(str)
    work["kelurahan"] = work["kelurahan"].fillna("").astype(str)
    return work


