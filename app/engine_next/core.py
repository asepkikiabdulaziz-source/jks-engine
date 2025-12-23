from __future__ import annotations

from typing import Any, Dict, List, Tuple

import math
import numpy as np
import pandas as pd
from k_means_constrained import KMeansConstrained

from app.core.logger import logger
from app.engine import (
    BLOCKING_DOMINANT_WEIGHT,
    BLOCKING_SECONDARY_WEIGHT,
    DEFAULT_SALES_NAME,
    DAY_CLUSTER_MAX_RATIO,
    DAY_CLUSTER_MIN_RATIO,
    DAY_NAMES,
    KMEANS_RANDOM_STATE,
    normalize_coords_to_km,
    normalize_coords_weighted,
    spatial_sort_fallback,
    solve_tsp,
)
from app.models.enums import SplitDirection

from .preprocess import compute_features_if_missing
from .resolvers import (
    resolve_admin_lock,
    resolve_balance_ratio,
    resolve_split_dir_value,
    resolve_visit_order_mode,
    resolve_smoothing,
)
from .smoothing import knn_majority_smoothing


def _cluster_bounds(n_points: int, n_clusters: int, balance_ratio: float) -> Tuple[int, int]:
    if n_clusters <= 0:
        return (0, max(0, n_points))
    avg: float = n_points / float(n_clusters)
    min_ratio: float = max(0.5, min(1.0, float(balance_ratio)))
    max_ratio: float = max(1.0, 2.0 - min_ratio)
    size_min: int = max(1, int(avg * min_ratio))
    size_max: int = max(size_min, int(math.ceil(avg * max_ratio)))
    return (size_min, size_max)


def _admin_lock_labels(
    df_pool: pd.DataFrame,
    lock_col: str,
    n_sales: int,
    split_dir_value: str,
    strategy: str,
    balance_ratio: float,
) -> np.ndarray:
    """
    Hard lock: group stores by admin name, then assign groups to clusters without splitting.
    """
    try:
        if lock_col not in df_pool.columns:
            return np.zeros(len(df_pool), dtype=int)

        key_series: pd.Series = df_pool[lock_col].fillna("UNKNOWN").astype(str)
        groups: List[Dict[str, Any]] = []
        for g_key, g_df in df_pool.assign(_k=key_series).groupby("_k", dropna=False):
            w: int = int(len(g_df))
            if w <= 0:
                continue
            groups.append(
                {
                    "key": str(g_key),
                    "w": w,
                    "lat": float(g_df["C_LAT"].mean()),
                    "lon": float(g_df["C_LONG"].mean()),
                }
            )

        if not groups:
            return np.zeros(len(df_pool), dtype=int)

        strat: str = (strategy or "").upper()
        if "BLOCKING" in strat:
            if split_dir_value in (SplitDirection.VERTICAL.value, "VERTICAL", "Utara-Selatan", "NORTH_SOUTH"):
                groups.sort(key=lambda x: x["lat"])
            else:
                groups.sort(key=lambda x: x["lon"])
        elif "SECTOR" in strat or "PIZZA" in strat:  # Support legacy PIZZA
            # Sort by angle untuk sector slice pattern
            groups.sort(key=lambda x: (x["lat"], x["lon"]))  # Fallback to lat/lon
        else:
            # NATURAL: sort by lat/lon
            groups.sort(key=lambda x: (x["lat"], x["lon"]))

        total_w: int = int(sum(g["w"] for g in groups))
        target: float = total_w / float(max(1, n_sales))
        min_sz: int = max(1, int(target * balance_ratio))
        max_sz: int = max(min_sz, int(math.ceil(target * (2.0 - balance_ratio))))

        mapping: Dict[str, int] = {}
        idx: int = 0
        for cluster_id in range(max(1, n_sales)):
            cur: int = 0
            took: bool = False
            while idx < len(groups):
                g = groups[idx]
                w = int(g["w"])
                remaining_groups: int = len(groups) - idx
                remaining_clusters: int = max(1, n_sales) - cluster_id
                must_take: bool = remaining_groups <= remaining_clusters

                if (not must_take) and took and (cur >= min_sz) and (cur + w > max_sz):
                    break

                mapping[g["key"]] = cluster_id
                cur += w
                took = True
                idx += 1

                if (not must_take) and (cur >= target) and (cur >= min_sz):
                    break

            if (not took) and idx < len(groups):
                g = groups[idx]
                mapping[g["key"]] = cluster_id
                idx += 1

        # Map keys to cluster IDs, unmapped keys get 0 (safety fallback)
        mapped: pd.Series = key_series.map(mapping)
        # Check for unmapped keys and log warning
        unmapped_count: int = int(mapped.isna().sum())
        if unmapped_count > 0:
            logger.warning(f"[engine_next] {unmapped_count} admin groups unmapped, assigning to cluster 0")
        labels: np.ndarray = mapped.fillna(0).astype(int).to_numpy()
        return labels
    except Exception as e:
        logger.error(f"[engine_next] admin lock failed, skipping: {e}", exc_info=True)
        return np.zeros(len(df_pool), dtype=int)


def _compute_sales_labels(df_pool: pd.DataFrame, team: Any) -> Tuple[np.ndarray, bool]:
    """
    Return (labels, has_labels). If has_labels=False, caller should assign all to one.
    """
    n_toko: int = int(len(df_pool))
    n_sales: int = int(getattr(team, "personnel", 1) or 1)
    if n_sales <= 1 or n_toko == 0:
        return (np.zeros(n_toko, dtype=int), False)

    strategy: str = str(getattr(team, "strategy", "")).upper()
    split_dir_value: str = resolve_split_dir_value(team)
    admin_lock: str = resolve_admin_lock(team)
    balance_ratio: float = resolve_balance_ratio(team)

    # Admin lock FIRST (hard lock)
    if admin_lock not in ("NONE", "TOKO"):  # Support legacy NONE
        lock_col: str = "kelurahan" if admin_lock == "KELURAHAN" else "kecamatan"
        labels = _admin_lock_labels(df_pool, lock_col, n_sales, split_dir_value, strategy, balance_ratio)
        return (labels, True)

    # Geometric clustering
    X: np.ndarray | None = None
    if "NATURAL" in strategy:
        X = normalize_coords_to_km(df_pool[["C_LAT", "C_LONG"]].to_numpy(dtype=float))
    elif "BLOCKING" in strategy:
        coords = df_pool[["C_LAT", "C_LONG"]].to_numpy(dtype=float)
        if split_dir_value in (SplitDirection.VERTICAL.value, "VERTICAL", "Utara-Selatan", "NORTH_SOUTH"):
            X = normalize_coords_weighted(coords, BLOCKING_DOMINANT_WEIGHT, BLOCKING_SECONDARY_WEIGHT)
        else:
            X = normalize_coords_weighted(coords, BLOCKING_SECONDARY_WEIGHT, BLOCKING_DOMINANT_WEIGHT)
    # SECTOR SEQUENTIAL/ALTERNATING: handled separately via slice-based assignment
    # Return False untuk trigger slice-based logic di process_sales_team_routes_next
    if "SECTOR" in strategy or "PIZZA" in strategy:  # Support legacy PIZZA
        return (np.zeros(n_toko, dtype=int), False)

    if X is None:
        # Safety fallback: NEVER allow "all stores assigned to all sales".
        # Use spatial sort labels to ensure disjoint assignment.
        coords = df_pool[["C_LAT", "C_LONG"]].to_numpy(dtype=float)
        labels = spatial_sort_fallback(coords, n_sales)
        return (labels, True)

    size_min, size_max = _cluster_bounds(n_toko, n_sales, balance_ratio)
    try:
        labels = KMeansConstrained(
            n_clusters=n_sales,
            size_min=size_min,
            size_max=size_max,
            random_state=KMEANS_RANDOM_STATE,
        ).fit_predict(X)

        smoothing_enabled, k_neighbors = resolve_smoothing(team)
        if smoothing_enabled:
            coords = df_pool[["C_LAT", "C_LONG"]].to_numpy(dtype=float)
            labels = knn_majority_smoothing(coords, labels, n_sales, size_min, size_max, k_neighbors)

        return (labels, True)
    except Exception as e:
        logger.warning(f"[engine_next] KMeansConstrained failed, using spatial sort: {e}")
        labels = spatial_sort_fallback(df_pool[["C_LAT", "C_LONG"]].to_numpy(dtype=float), n_sales)
        return (labels, True)


def _create_sector_slices(
    df_pool: pd.DataFrame,
    n_sales: int,
    work_days: int,
) -> np.ndarray:
    """
    Buat slices berdasarkan angle dari depo.
    Total slices = n_sales × work_days
    
    Stores diurutkan berdasarkan C_ANG (angle), lalu dibagi menjadi slices.
    Returns: array of slice indices (0 to total_slices-1) untuk setiap store
    """
    try:
        total_slices: int = n_sales * work_days
        if total_slices <= 0 or len(df_pool) == 0:
            return np.zeros(len(df_pool), dtype=int)
        
        if "C_ANG" not in df_pool.columns:
            logger.warning("[engine_next] SECTOR: C_ANG missing, using customer_code sort")
            df_sorted = df_pool.sort_values(by="customer_code").reset_index(drop=True)
        else:
            # Sort berdasarkan angle (C_ANG), lalu customer_code untuk deterministik
            df_sorted = df_pool.sort_values(by=["C_ANG", "customer_code"]).reset_index(drop=True)
        
        # Bagi menjadi slices (deterministik split)
        slice_labels = np.zeros(len(df_sorted), dtype=int)
        n_stores = len(df_sorted)
        
        for slice_idx in range(total_slices):
            start_idx = int(slice_idx * n_stores / total_slices)
            end_idx = int((slice_idx + 1) * n_stores / total_slices) if slice_idx < total_slices - 1 else n_stores
            slice_labels[start_idx:end_idx] = slice_idx
        
        # Map kembali ke original index order (df_pool masih punya original index)
        result = np.zeros(len(df_pool), dtype=int)
        # df_sorted sudah reset_index, jadi kita perlu map berdasarkan customer_code
        code_to_slice = dict(zip(df_sorted["customer_code"].astype(str), slice_labels))
        unmapped_count: int = 0
        for idx in df_pool.index:
            code = str(df_pool.at[idx, "customer_code"])
            if code in code_to_slice:
                result[idx] = code_to_slice[code]
            else:
                # Safety fallback: assign to slice 0, but log warning
                unmapped_count += 1
                result[idx] = 0
        
        if unmapped_count > 0:
            logger.warning(f"[engine_next] SECTOR: {unmapped_count} stores unmapped in slice assignment, assigned to slice 0")
        
        return result
    except Exception as e:
        logger.error(f"[engine_next] _create_sector_slices failed: {e}", exc_info=True)
        return np.zeros(len(df_pool), dtype=int)


def _assign_sector_slice_to_sales_day(
    slice_idx: int,
    n_sales: int,
    work_days: int,
    mode: str,  # "SEQUENTIAL" atau "ALTERNATING"
) -> Tuple[int, int]:
    """
    Assign slice ke (sales_idx, day_idx) berdasarkan mode.
    
    SEQUENTIAL:
        Sales 0: slice 0-5 (hari 0-5)
        Sales 1: slice 6-11 (hari 0-5)
    
    ALTERNATING:
        Sales 0: slice 0, 2, 4, 6, 8, 10 (hari 0-5)
        Sales 1: slice 1, 3, 5, 7, 9, 11 (hari 0-5)
    
    Returns: (sales_idx, day_idx)
    """
    mode = mode.upper()
    
    if "SEQUENTIAL" in mode or "WIPER" in mode:  # Support legacy WIPER
        # Sequential: Sales i dapat slice (i * work_days) sampai ((i+1) * work_days - 1)
        sales_idx = slice_idx // work_days
        day_idx = slice_idx % work_days
    elif "ALTERNATING" in mode or "BELANG" in mode:  # Support legacy BELANG
        # Round-robin: Sales i dapat slice i, i+n_sales, i+2*n_sales, ...
        sales_idx = slice_idx % n_sales
        day_idx = slice_idx // n_sales
    else:
        # Default: sama seperti SEQUENTIAL
        sales_idx = slice_idx // work_days
        day_idx = slice_idx % work_days
    
    return (sales_idx, day_idx)


def _select_ids_for_sales(
    df_pool: pd.DataFrame,
    team: Any,
    i: int,
    labels: np.ndarray,
    has_labels: bool,
    kel_sorted: np.ndarray,  # Deprecated: kept for backward compatibility, not used anymore
) -> List[str]:
    n_sales: int = int(getattr(team, "personnel", 1) or 1)
    if n_sales <= 1:
        return df_pool["customer_code"].astype(str).tolist()

    # SECTOR sekarang pakai clustering labels (via has_labels), tidak perlu logika deterministik

    if has_labels and len(labels) == len(df_pool):
        return df_pool.iloc[labels == i]["customer_code"].astype(str).tolist()

    return df_pool["customer_code"].astype(str).tolist()


def _day_labels(data_s: pd.DataFrame, work_days: int, target_buffer_percent: int) -> np.ndarray:
    try:
        avg: float = len(data_s) / float(max(1, work_days))
        h_min: int = max(1, int(avg * (1 - target_buffer_percent / 100.0)))
        h_max: int = int(math.ceil(avg * (1 + target_buffer_percent / 100.0)))
        Xh: np.ndarray = normalize_coords_to_km(data_s[["C_LAT", "C_LONG"]].to_numpy(dtype=float))
        return KMeansConstrained(
            n_clusters=work_days,
            size_min=h_min,
            size_max=h_max,
            random_state=KMEANS_RANDOM_STATE,
        ).fit_predict(Xh)
    except Exception as e:
        logger.warning(f"[engine_next] day clustering failed, using spatial sort: {e}")
        return spatial_sort_fallback(data_s[["C_LAT", "C_LONG"]].to_numpy(dtype=float), work_days)


def _order_customer_codes(
    df_subset: pd.DataFrame,
    depo_lat: float,
    depo_lon: float,
    visit_order_mode: str,
) -> List[str]:
    if len(df_subset) <= 1:
        return df_subset["customer_code"].astype(str).tolist()
    # IMPORTANT:
    # Generate-time ordering is intentionally kept FAST and deterministic.
    # TSP optimization must be triggered as a separate post-plan step (per requirement).
    # Default: stable lat sort (North -> South)
    return df_subset.sort_values(by="latitude", ascending=False)["customer_code"].astype(str).tolist()


def process_sales_team_routes_next(
    df_pool: pd.DataFrame,
    df_master: pd.DataFrame,
    depo_id: str,
    depo_lat: float,
    depo_lon: float,
    plan_id: Any,
    team: Any,
    work_days: int,
    target_buffer_percent: int,
) -> Tuple[List[Dict[str, Any]], pd.DataFrame]:
    """
    Engine NEXT (backup): same signature + same output shape as current engine.
    """
    try:
        # O(1) lookup for UUID mapping
        code_to_uuid: Dict[str, Any] = df_master.set_index("customer_code")["id"].to_dict()

        df_pool = df_pool.sort_values(by="customer_code").reset_index(drop=True)
        df_pool = compute_features_if_missing(df_pool, float(depo_lat), float(depo_lon))

        n_sales: int = int(getattr(team, "personnel", 1) or 1)
        strategy: str = str(getattr(team, "strategy", "")).upper()
        visit_order_mode: str = resolve_visit_order_mode(team)

        labels, has_labels = _compute_sales_labels(df_pool, team)
        kel_sorted: np.ndarray = np.array([], dtype=str)

        df_temp: pd.DataFrame = df_pool.copy()
        # Ensure expected output columns exist
        for col in ["Sales_Name", "Hari", "Visit_Ganjil", "Visit_Genap", "Urutan_Ganjil", "Urutan_Genap"]:
            if col not in df_temp.columns:
                df_temp[col] = "" if col in ("Sales_Name", "Hari") else False if "Visit_" in col else 0

        route_rows: List[Dict[str, Any]] = []

        # --- SECTOR SEQUENTIAL/ALTERNATING: Slice-based assignment ---
        is_sector = "SECTOR" in strategy or "PIZZA" in strategy  # Support legacy PIZZA
        is_sequential = "SEQUENTIAL" in strategy or "WIPER" in strategy  # Support legacy WIPER
        is_alternating = "ALTERNATING" in strategy or "BELANG" in strategy  # Support legacy BELANG
        
        if is_sector and (is_sequential or is_alternating):
            work_days_int: int = int(work_days)
            if work_days_int > 0 and n_sales > 1:
                # Extract mode from strategy for clarity
                sector_mode: str = "SEQUENTIAL" if is_sequential else "ALTERNATING"
                
                # Buat slices berdasarkan angle
                slice_labels = _create_sector_slices(df_pool, n_sales, work_days_int)
                
                # Group stores by (sales_idx, day_idx) berdasarkan slice assignment
                sales_day_groups: Dict[Tuple[int, int], List[int]] = {}
                for store_idx, slice_idx in enumerate(slice_labels):
                    sales_idx, day_idx = _assign_sector_slice_to_sales_day(
                        slice_idx, n_sales, work_days_int, sector_mode
                    )
                    key = (sales_idx, day_idx)
                    if key not in sales_day_groups:
                        sales_day_groups[key] = []
                    sales_day_groups[key].append(store_idx)
                
                # Assign stores ke (sales, hari) dan build route_rows
                for (sales_idx, day_idx), store_indices in sales_day_groups.items():
                    base_name: str = str(team.flags[0]) if getattr(team, "flags", None) else DEFAULT_SALES_NAME
                    s_name: str = f"{depo_id}-{base_name}-{sales_idx+1:02d}"
                    h_str: str = DAY_NAMES.get(day_idx, DAY_NAMES.get(0, "Senin"))
                    
                    # Get store codes
                    store_codes = df_pool.iloc[store_indices]["customer_code"].astype(str).tolist()
                    
                    # Update df_temp
                    df_temp.loc[df_temp["customer_code"].astype(str).isin(store_codes), "Sales_Name"] = s_name
                    df_temp.loc[df_temp["customer_code"].astype(str).isin(store_codes), "Hari"] = h_str
                    
                    # Set visit cycle
                    if "M1" in str(team.cycle):
                        df_temp.loc[df_temp["customer_code"].astype(str).isin(store_codes), ["Visit_Ganjil", "Visit_Genap"]] = True
                    else:
                        df_temp.loc[df_temp["customer_code"].astype(str).isin(store_codes), "Visit_Ganjil"] = True
                    
                    # Handle bi-weekly split (M2) if needed
                    if "M2" in str(team.cycle) and len(store_codes) >= 2:
                        try:
                            d_h = df_temp[df_temp["customer_code"].astype(str).isin(store_codes)]
                            p_lbl = KMeansConstrained(
                                n_clusters=2,
                                size_min=int(len(d_h) * DAY_CLUSTER_MIN_RATIO),
                                size_max=int(len(d_h) * DAY_CLUSTER_MAX_RATIO),
                                random_state=KMEANS_RANDOM_STATE,
                            ).fit_predict(d_h[["latitude", "longitude"]].to_numpy(dtype=float))
                            
                            m1 = d_h.iloc[p_lbl == 0]["customer_code"].astype(str)
                            m2 = d_h.iloc[p_lbl == 1]["customer_code"].astype(str)
                            df_temp.loc[df_temp["customer_code"].astype(str).isin(m1), ["Visit_Ganjil", "Visit_Genap"]] = [True, False]
                            df_temp.loc[df_temp["customer_code"].astype(str).isin(m2), ["Visit_Ganjil", "Visit_Genap"]] = [False, True]
                        except Exception as e:
                            logger.warning(f"[engine_next] SECTOR bi-weekly split failed: {e}")
                            # Fallback: semua ganjil
                            df_temp.loc[df_temp["customer_code"].astype(str).isin(store_codes), ["Visit_Ganjil", "Visit_Genap"]] = [True, False]
                    
                    # Build route_rows
                    phases: List[Tuple[str, bool, bool]] = [("M1_Combined", True, True)] if "M1" in str(team.cycle) else [
                        ("Visit_Ganjil", True, False),
                        ("Visit_Genap", False, True),
                    ]
                    
                    for _, is_ganjil, is_genap in phases:
                        if "M1" in str(team.cycle):
                            sub = df_temp[(df_temp["customer_code"].astype(str).isin(store_codes)) & (df_temp["Hari"] == h_str)]
                        else:
                            col = "Visit_Ganjil" if is_ganjil else "Visit_Genap"
                            sub = df_temp[
                                (df_temp["customer_code"].astype(str).isin(store_codes))
                                & (df_temp["Hari"] == h_str)
                                & (df_temp[col] == True)
                            ]
                        
                        if len(sub) == 0:
                            continue
                        
                        ordered_codes: List[str] = _order_customer_codes(sub, float(depo_lat), float(depo_lon), visit_order_mode)
                        for no, code in enumerate(ordered_codes, 1):
                            s_uuid = code_to_uuid.get(code)
                            if not s_uuid:
                                continue
                            route_rows.append(
                                {
                                    "plan_id": str(plan_id),
                                    "store_id": str(s_uuid),
                                    "sales_person_name": s_name,
                                    "day_of_week": h_str,
                                    "visit_cycle": str(team.cycle),
                                    "visit_ganjil": bool(is_ganjil),
                                    "visit_genap": bool(is_genap),
                                    "visit_order": int(no),
                                }
                            )
                
                # Return early untuk SECTOR SEQUENTIAL/ALTERNATING
                out_df: pd.DataFrame = df_temp[
                    ["customer_code", "Sales_Name", "Hari", "Visit_Ganjil", "Visit_Genap", "Urutan_Ganjil", "Urutan_Genap"]
                ].copy()
                return route_rows, out_df

        # --- Per-salesperson loop (untuk NATURAL, BLOCKING, dll) ---
        for i in range(max(1, n_sales)):
            base_name: str = str(team.flags[0]) if getattr(team, "flags", None) else DEFAULT_SALES_NAME
            s_name: str = f"{depo_id}-{base_name}-{i+1:02d}"

            s_ids: List[str] = _select_ids_for_sales(df_pool, team, i, labels, has_labels, kel_sorted)
            if not s_ids:
                continue

            df_temp.loc[df_temp["customer_code"].astype(str).isin(s_ids), "Sales_Name"] = s_name
            data_s: pd.DataFrame = df_temp[df_temp["customer_code"].astype(str).isin(s_ids)].copy()
            data_s = data_s.sort_values(by="customer_code")

            d_lbl: np.ndarray = _day_labels(data_s, int(work_days), int(target_buffer_percent)) if work_days > 0 else np.zeros(len(data_s), dtype=int)
            tmp: pd.DataFrame = data_s.copy()
            tmp["d"] = d_lbl
            day_ord = tmp.groupby("d")["C_ANG"].mean().sort_values().index
            map_d: Dict[Any, int] = {o: n for n, o in enumerate(day_ord)}

            for idx_val, d_val in zip(data_s.index, d_lbl):
                sid: str = str(data_s.at[idx_val, "customer_code"])
                # Map day label to day name with safe fallback
                day_idx: int = int(d_val)
                mapped_day: int = map_d.get(day_idx, 0)
                h_str: str = DAY_NAMES.get(mapped_day, DAY_NAMES.get(0, "Senin"))
                df_temp.loc[df_temp["customer_code"].astype(str) == sid, "Hari"] = h_str

                if "M1" in str(team.cycle):
                    df_temp.loc[df_temp["customer_code"].astype(str) == sid, ["Visit_Ganjil", "Visit_Genap"]] = True
                else:
                    df_temp.loc[df_temp["customer_code"].astype(str) == sid, "Visit_Ganjil"] = True

            # Bi-weekly split (M2)
            if "M2" in str(team.cycle):
                for h_str in DAY_NAMES.values():
                    mask_h = (df_temp["customer_code"].astype(str).isin(s_ids)) & (df_temp["Hari"] == h_str)
                    d_h = df_temp[mask_h]
                    if len(d_h) < 2:
                        continue
                    try:
                        p_lbl = KMeansConstrained(
                            n_clusters=2,
                            size_min=int(len(d_h) * DAY_CLUSTER_MIN_RATIO),
                            size_max=int(len(d_h) * DAY_CLUSTER_MAX_RATIO),
                            random_state=KMEANS_RANDOM_STATE,
                        ).fit_predict(d_h[["latitude", "longitude"]].to_numpy(dtype=float))
                    except Exception as e:
                        logger.warning(f"[engine_next] bi-weekly split failed, fallback spatial sort: {e}")
                        p_lbl = spatial_sort_fallback(d_h[["latitude", "longitude"]].to_numpy(dtype=float), 2)

                    m1 = d_h.iloc[p_lbl == 0]["customer_code"].astype(str)
                    m2 = d_h.iloc[p_lbl == 1]["customer_code"].astype(str)
                    df_temp.loc[df_temp["customer_code"].astype(str).isin(m1), ["Visit_Ganjil", "Visit_Genap"]] = [True, False]
                    df_temp.loc[df_temp["customer_code"].astype(str).isin(m2), ["Visit_Ganjil", "Visit_Genap"]] = [False, True]

            # --- Visit ordering & route_rows ---
            phases: List[Tuple[str, bool, bool]] = [("M1_Combined", True, True)] if "M1" in str(team.cycle) else [
                ("Visit_Ganjil", True, False),
                ("Visit_Genap", False, True),
            ]

            for _, is_ganjil, is_genap in phases:
                for h_str in DAY_NAMES.values():
                    if "M1" in str(team.cycle):
                        sub = df_temp[(df_temp["customer_code"].astype(str).isin(s_ids)) & (df_temp["Hari"] == h_str)]
                    else:
                        col = "Visit_Ganjil" if is_ganjil else "Visit_Genap"
                        sub = df_temp[
                            (df_temp["customer_code"].astype(str).isin(s_ids))
                            & (df_temp["Hari"] == h_str)
                            & (df_temp[col] == True)
                        ]

                    if len(sub) == 0:
                        continue

                    ordered_codes: List[str] = _order_customer_codes(sub, float(depo_lat), float(depo_lon), visit_order_mode)
                    for no, code in enumerate(ordered_codes, 1):
                        s_uuid = code_to_uuid.get(code)
                        if not s_uuid:
                            continue
                        route_rows.append(
                            {
                                "plan_id": str(plan_id),
                                "store_id": str(s_uuid),
                                "sales_person_name": s_name,
                                "day_of_week": h_str,
                                "visit_cycle": str(team.cycle),
                                "visit_ganjil": bool(is_ganjil),
                                "visit_genap": bool(is_genap),
                                "visit_order": int(no),
                            }
                        )

        out_df: pd.DataFrame = df_temp[
            ["customer_code", "Sales_Name", "Hari", "Visit_Ganjil", "Visit_Genap", "Urutan_Ganjil", "Urutan_Genap"]
        ].copy()
        return route_rows, out_df
    except Exception as e:
        logger.error(f"[engine_next] process_sales_team_routes_next failed: {e}", exc_info=True)
        return [], df_pool.copy()


