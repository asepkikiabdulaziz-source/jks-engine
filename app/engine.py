# ==============================================================================
# JKS SFA ENGINE - FRESH START (CLEAN ARCHITECTURE)
# ==============================================================================
import math
import numpy as np
import pandas as pd
from scipy.spatial.distance import cdist

# KMeansConstrained: Voronoi-like partitions, no overlap (sklearn not required)
try:
    from k_means_constrained import KMeansConstrained
except ImportError:
    KMeansConstrained = None

from app.core import constants
from app.core.logger import logger

# Re-export (must match app.core.constants)
DEFAULT_SALES_NAME = getattr(constants, "DEFAULT_SALES_NAME", "SALES")
DAY_NAMES = getattr(constants, "DAY_NAMES", {0: "Senin", 1: "Selasa", 2: "Rabu", 3: "Kamis", 4: "Jumat", 5: "Sabtu", 6: "Minggu"})
KMEANS_RANDOM_STATE = getattr(constants, "KMEANS_RANDOM_STATE", 42)
KM_PER_DEGREE = getattr(constants, "KM_PER_DEGREE", 111.0)

# Bi-weekly split bounds
DAY_CLUSTER_MIN_RATIO = getattr(constants, "DAY_CLUSTER_MIN_RATIO", 0.4)   # min 40% per cluster
DAY_CLUSTER_MAX_RATIO = getattr(constants, "DAY_CLUSTER_MAX_RATIO", 0.6)   # max 60% per cluster

# Day-of-week clustering: min/max ratio of avg stores per day (untuk hindari rute Senin melewati zona Selasa)
DAY_SPLIT_MIN_RATIO = 0.5   # min 50% dari rata-rata toko/hari
DAY_SPLIT_MAX_RATIO = 1.5   # max 150%

# ==============================================================================
# 1. MATH CORE (Jantung Matematika - Jangan Diubah)
# ==============================================================================

def haversine(lat1, lon1, lat2, lon2):
    """Jarak Bola Bumi (KM)"""
    R = 6371.0
    lat1, lon1, lat2, lon2 = map(np.radians, [lat1, lon1, lat2, lon2])
    a = np.sin((lat2 - lat1)/2)**2 + np.cos(lat1) * np.cos(lat2) * np.sin((lon2 - lon1)/2)**2
    return R * 2 * np.arcsin(np.sqrt(a))

def bearing(lat1, lon1, lat2, lon2):
    """Sudut Arah Jarum Jam (0-360)"""
    lat1, lon1, lat2, lon2 = map(np.radians, [lat1, lon1, lat2, lon2])
    dLon = lon2 - lon1
    y = np.sin(dLon) * np.cos(lat2)
    x = np.cos(lat1) * np.sin(lat2) - np.sin(lat1) * np.cos(lat2) * np.cos(dLon)
    deg = np.degrees(np.arctan2(y, x))
    return (deg + 360) % 360

# Aliases for imports (e.g. app.services.plan.common)
haversine_distance = haversine
calculate_bearing = bearing


def normalize_coords_to_km(coords: np.ndarray, scale_factor: float = None) -> np.ndarray:
    """
    Scale lat/lon (deg) to approximate km for KMeans.
    col0 = lat * scale_factor; col1 = lon * scale_factor * cos(lat).
    """
    if scale_factor is None:
        scale_factor = KM_PER_DEGREE
    coords = np.asarray(coords, dtype=float)
    if coords.size == 0:
        return coords
    out = coords.copy()
    out[:, 0] = coords[:, 0] * scale_factor
    out[:, 1] = coords[:, 1] * scale_factor * np.cos(np.radians(coords[:, 0]))
    return out


def normalize_coords_weighted(coords: np.ndarray, lat_weight: float = 1.0, lon_weight: float = 1.0) -> np.ndarray:
    """
    Weight lat/lon columns (e.g. for coordinate scaling).
    """
    coords = np.asarray(coords, dtype=float)
    if coords.size == 0:
        return coords
    out = coords.copy()
    out[:, 0] *= lat_weight
    out[:, 1] *= lon_weight
    return out


def spatial_sort_fallback(coords: np.ndarray, n_clusters: int) -> np.ndarray:
    """
    Fallback when KMeansConstrained fails: sort by latitude, split into n_clusters contiguous chunks.
    Returns label array (0 .. n_clusters-1) of length len(coords).
    """
    coords = np.asarray(coords, dtype=float)
    n = len(coords)
    if n == 0 or n_clusters <= 0:
        return np.array([], dtype=int)
    if n_clusters >= n:
        return np.minimum(np.arange(n), n_clusters - 1)
    order = np.argsort(coords[:, 0])
    labels = np.zeros(n, dtype=int)
    size = n // n_clusters
    remainder = n % n_clusters
    start = 0
    for k in range(n_clusters):
        count = size + (1 if k < remainder else 0)
        end = start + count
        labels[order[start:end]] = k
        start = end
    return labels


def solve_tsp(df_subset: pd.DataFrame, start_lat: float, start_long: float) -> list:
    """
    Return visit order (list of customer_code) for a subset of stores.
    Nearest-neighbor TSP: mulai dari depo, selalu ke toko terdekat yang belum dikunjungi.
    Lebih optimal daripada radial sort karena mempertimbangkan jalur aktual.
    """
    if df_subset is None or len(df_subset) == 0:
        return []
    if len(df_subset) == 1:
        return df_subset["customer_code"].astype(str).tolist()
    lat_col = "latitude" if "latitude" in df_subset.columns else "C_LAT"
    lon_col = "longitude" if "longitude" in df_subset.columns else "C_LONG"
    pts = df_subset[[lat_col, lon_col]].astype(float).values
    codes = df_subset["customer_code"].astype(str).tolist()
    n = len(pts)
    visited = np.zeros(n, dtype=bool)
    ordered_codes: list = []
    curr_lat, curr_lon = float(start_lat), float(start_long)
    for _ in range(n):
        best_j = -1
        best_d = np.inf
        for j in range(n):
            if visited[j]:
                continue
            d = haversine(curr_lat, curr_lon, pts[j, 0], pts[j, 1])
            if d < best_d:
                best_d = d
                best_j = j
        if best_j < 0:
            break
        visited[best_j] = True
        ordered_codes.append(codes[best_j])
        curr_lat, curr_lon = pts[best_j, 0], pts[best_j, 1]
    return ordered_codes


def solve_tsp_road(df_subset: pd.DataFrame, depo_lat: float, depo_lon: float) -> list:
    """
    TSP dengan jarak jalan raya (OSRM). Fallback ke haversine jika OSRM gagal.
    Return visit order (list of customer_code).
    """
    if df_subset is None or len(df_subset) == 0:
        return []
    if len(df_subset) == 1:
        return df_subset["customer_code"].astype(str).tolist()
    lat_col = "latitude" if "latitude" in df_subset.columns else "C_LAT"
    lon_col = "longitude" if "longitude" in df_subset.columns else "C_LONG"
    store_coords = [(float(r[lat_col]), float(r[lon_col])) for _, r in df_subset.iterrows()]

    try:
        from app.services.osrm_client import fetch_full_matrix_for_tsp

        matrix = fetch_full_matrix_for_tsp(depo_lat, depo_lon, store_coords)
        if matrix is None or len(matrix) < 2:
            raise RuntimeError("OSRM matrix unavailable")
        n = len(store_coords) + 1
        codes = df_subset["customer_code"].astype(str).tolist()
        visited = np.zeros(n, dtype=bool)
        visited[0] = True
        ordered_codes: list = []
        curr = 0
        for _ in range(n - 1):
            best_j = -1
            best_d = np.inf
            row = matrix[curr]
            for j in range(1, n):
                if visited[j]:
                    continue
                d = row[j] if row and j < len(row) and row[j] is not None else np.inf
                if d < best_d:
                    best_d = d
                    best_j = j
            if best_j < 0:
                break
            visited[best_j] = True
            ordered_codes.append(codes[best_j - 1])
            curr = best_j
        return ordered_codes
    except Exception as e:
        logger.warning(f"[engine] solve_tsp_road failed, fallback haversine: {e}")
        return solve_tsp(df_subset, depo_lat, depo_lon)


# ==============================================================================
# 2. PARTITIONING ENGINE (Otak Pembagi Wilayah)
# ==============================================================================

def _calculate_bounds(n_total, n_sales, balance_ratio):
    """Menghitung target jumlah toko per sales dengan Toleransi"""
    if n_sales <= 0: return 0, n_total
    avg = n_total / n_sales

    # Jika user minta 100% rata, kita perketat, tapi tetap beri sedikit napas agar feasible
    if balance_ratio >= 0.95:
        mn = max(1, int(math.floor(avg)) - 1)
        mx = min(n_total, int(math.ceil(avg)) + 2)
        return mn, max(mx, mn)

    # Default: min/max mengikuti rasio SIMETRIS:
    # balance_ratio=0.8 -> [0.8*avg, 1.2*avg]
    mn = max(1, int(math.floor(avg * float(balance_ratio))))
    mx = min(n_total, int(math.ceil(avg * float(2 - balance_ratio))))
    mx = max(mx, mn)  # safety
    return mn, mx

def _day_bounds_from_buffer(n_total: int, work_days: int, target_buffer_percent: int) -> tuple[int, int]:
    """
    Hitung size_min/size_max pembagian HARI dari slider BUFFER HARIAN.
    Contoh: avg=50, buffer=15% -> min=42, max=58 (dibulatkan).
    """
    d = max(1, int(work_days))
    n = max(0, int(n_total))
    if d <= 0:
        return (0, n)
    if n == 0:
        return (0, 0)
    buf = max(0, min(100, int(target_buffer_percent)))
    avg = n / float(d)
    size_min = max(1, int(math.floor(avg * (1.0 - buf / 100.0))))
    size_max = max(size_min, int(math.ceil(avg * (1.0 + buf / 100.0))))
    return (size_min, min(n, size_max))

def _compute_chunk_sizes(n_total: int, n_clusters: int, size_min: int, size_max: int) -> list[int]:
    """
    Buat daftar ukuran chunk (panjang = n_clusters) dengan:
    - sum(sizes) = n_total
    - tiap size dalam [size_min, size_max] jika memungkinkan
    Fallback: equal split jika constraint tidak feasible.
    """
    n = int(n_total)
    k = max(1, int(n_clusters))
    if n <= 0:
        return [0] * k
    mn = max(0, int(size_min))
    mx = max(mn, int(size_max))
    # Feasibility check
    if mn * k > n or mx * k < n:
        base = n // k
        rem = n % k
        return [(base + (1 if i < rem else 0)) for i in range(k)]
    sizes = [mn] * k
    remaining = n - mn * k
    i = 0
    while remaining > 0:
        add = min(mx - sizes[i], remaining)
        sizes[i] += add
        remaining -= add
        i = (i + 1) % k
    return sizes

def _labels_from_sorted_order(n_points: int, order: np.ndarray, sizes: list[int]) -> np.ndarray:
    """Buat label 0..k-1 dari urutan index dan sizes yang sudah dihitung."""
    labels = np.zeros(n_points, dtype=int)
    start = 0
    for k, sz in enumerate(sizes):
        end = min(n_points, start + int(sz))
        labels[order[start:end]] = k
        start = end
    return labels

def _chunks_from_sorted_indices(sorted_indices, sizes: list[int]) -> list[list]:
    """Split sorted indices into chunks with given sizes."""
    idx_list = list(sorted_indices)
    out: list[list] = []
    start = 0
    for sz in sizes:
        end = min(len(idx_list), start + int(sz))
        out.append(idx_list[start:end])
        start = end
    return out

def _validate_counts(labels: np.ndarray, n_clusters: int, size_min: int, size_max: int) -> bool:
    """True jika semua cluster memenuhi [size_min,size_max]."""
    counts = np.bincount(labels.astype(int), minlength=max(1, int(n_clusters)))
    mn = int(size_min)
    mx = int(size_max)
    return bool(np.all(counts >= mn) and np.all(counts <= mx))


def _resolve_admin_lock(team) -> str:
    """Admin lock: TOKO, KELURAHAN, KECAMATAN. Legacy NONE → TOKO."""
    raw = getattr(team, "admin_lock", None)
    if raw is None:
        raw = getattr(team, "lock_level", None)
    s = str(raw or "TOKO").strip().upper()
    if s == "NONE":
        s = "TOKO"
    return s if s in ("TOKO", "KELURAHAN", "KECAMATAN") else "TOKO"


def _resolve_balance_ratio(team, default=0.8) -> float:
    """Balance ratio 0.5–1.0 dari team config."""
    try:
        v = float(getattr(team, "balance_ratio", default))
    except Exception:
        v = default
    return max(0.5, min(1.0, v))


def _cluster_bounds(n_points: int, n_clusters: int, balance_ratio: float):
    """Size min/max per cluster (constants-based, untuk admin lock)."""
    if n_clusters <= 0:
        return (0, max(0, n_points))
    avg = n_points / float(n_clusters)
    min_ratio = max(getattr(constants, "MIN_BALANCE_RATIO", 0.0), min(getattr(constants, "MAX_BALANCE_RATIO", 1.0), float(balance_ratio)))
    if min_ratio < 0.1:
        return (1, n_points)
    max_ratio = getattr(constants, "SYMMETRIC_RATIO_BASE", 2.0) - min_ratio
    size_min = max(1, int(avg * min_ratio))
    size_max = max(size_min, int(math.ceil(avg * max_ratio)))
    return (size_min, size_max)


def _admin_lock_labels(df_pool: pd.DataFrame, lock_col: str, n_sales: int, strategy: str, balance_ratio: float) -> np.ndarray:
    """
    Hard lock: group stores by admin (kelurahan/kecamatan), assign groups to sales without splitting.
    KMeans pada centroid kelompok (bukan greedy) agar konsisten dengan TRAFFIC dan bounds terjamin.
    Returns label array 0..n_sales-1.
    """
    try:
        if lock_col not in df_pool.columns:
            return np.zeros(len(df_pool), dtype=int)
        key_series = df_pool[lock_col].fillna("UNKNOWN").astype(str)
        groups = []
        for g_key, g_df in df_pool.assign(_k=key_series).groupby("_k", dropna=False):
            w = int(len(g_df))
            if w <= 0:
                continue
            groups.append({
                "key": str(g_key),
                "w": w,
                "lat": float(g_df["C_LAT"].mean()),
                "lon": float(g_df["C_LONG"].mean()),
            })
        if not groups:
            return np.zeros(len(df_pool), dtype=int)
        total_w = int(sum(g["w"] for g in groups))
        min_sz, max_sz = _cluster_bounds(total_w, max(1, n_sales), balance_ratio)
        labels = _traffic_groups_assign_kmeans(groups, max(1, n_sales), min_sz, max_sz)
        mapping = {g["key"]: int(labels[i]) for i, g in enumerate(groups)}
        mapped = key_series.map(mapping)
        unmapped = int(mapped.isna().sum())
        if unmapped > 0:
            logger.warning(f"[engine] {unmapped} admin groups unmapped, assigning to cluster 0")
        return mapped.fillna(0).astype(int).to_numpy()
    except Exception as e:
        logger.error(f"[engine] admin lock failed: {e}", exc_info=True)
        return np.zeros(len(df_pool), dtype=int)


def knn_majority_smoothing(coords: np.ndarray, labels: np.ndarray, n_clusters: int, size_min: int, size_max: int, k_neighbors: int) -> np.ndarray:
    """Anti-confetti: smooth labels by KNN majority, respecting size_min/size_max."""
    try:
        n_points = int(len(labels))
        if n_points == 0 or n_clusters <= 1:
            return labels
        if coords.shape[0] != n_points:
            return labels
        k = max(3, min(50, int(k_neighbors)))
        if n_points <= k:
            return labels
        counts = np.bincount(labels.astype(int), minlength=n_clusters)
        out = labels.copy()
        for i in range(n_points):
            d = np.sum((coords - coords[i]) ** 2, axis=1)
            nn_idx = np.argpartition(d, k + 1)[: k + 1]
            nn_labels = out[nn_idx]
            maj = int(np.bincount(nn_labels.astype(int), minlength=n_clusters).argmax())
            cur = int(out[i])
            if maj == cur:
                continue
            if counts[cur] - 1 < size_min:
                continue
            if counts[maj] + 1 > size_max:
                continue
            out[i] = maj
            counts[cur] -= 1
            counts[maj] += 1
        return out
    except Exception as e:
        logger.warning(f"[engine] smoothing failed: {e}")
        return labels


def _assign_days_geographic(sub: pd.DataFrame, work_days: int, target_buffer_percent: int = 15) -> np.ndarray:
    """
    Assign setiap toko ke satu hari (0..work_days-1) — KMeans geografis.
    Jika balance_ratio diberikan, pakai toleransi (agar tidak ada 1 hari ratusan toko).
    Returns: array of length len(sub), nilai 0..work_days-1.
    """
    n_sub = len(sub)
    work_days_actual = max(1, int(work_days))
    if n_sub <= work_days_actual:
        return np.minimum(np.arange(n_sub), work_days_actual - 1)
    coords = sub[["C_LAT", "C_LONG"]].values.astype(float)
    # Pakai BUFFER HARIAN untuk batas pembagian hari (sesuai UI)
    size_min, size_max = _day_bounds_from_buffer(n_sub, work_days_actual, target_buffer_percent)
    if KMeansConstrained is not None:
        try:
            lbl = KMeansConstrained(
                n_clusters=work_days_actual,
                size_min=size_min,
                size_max=size_max,
                random_state=42,
            ).fit_predict(coords)
            # Safety: jika (entah kenapa) melanggar bounds, fallback strict order
            if _validate_counts(lbl, work_days_actual, size_min, size_max):
                return lbl
            logger.warning("[engine] Day labels violated bounds, falling back to strict angle slicing")
        except Exception as e:
            logger.warning(f"[engine] Day geographic clustering failed: {e}, fallback by angle")
    # Fallback strict: urutkan berdasarkan sudut dari centroid, lalu potong sesuai bounds
    ct = coords.mean(axis=0)
    angles = np.array([
        bearing(ct[0], ct[1], coords[j, 0], coords[j, 1]) for j in range(n_sub)
    ])
    order = np.argsort(angles)
    sizes = _compute_chunk_sizes(n_sub, work_days_actual, size_min, size_max)
    return _labels_from_sorted_order(n_sub, order, sizes)


def _assign_days_radial(sub: pd.DataFrame, work_days: int, depo_lat: float, depo_lon: float) -> np.ndarray:
    """
    Assign setiap toko ke satu hari (0..work_days-1) berdasarkan sektor radial dari depo.
    Sudut (bearing) dari depo ke toko diurutkan; tiap hari = satu slice (pie) yang berurutan.
    Satu hari = satu sektor — rute per hari tidak melewati wilayah hari lain.
    Returns: array of length len(sub), nilai 0..work_days-1.
    """
    n_sub = len(sub)
    work_days_actual = max(1, int(work_days))
    if n_sub <= work_days_actual:
        return np.minimum(np.arange(n_sub), work_days_actual - 1)
    coords = sub[["C_LAT", "C_LONG"]].values.astype(float)
    angles = np.array([
        bearing(depo_lat, depo_lon, coords[j, 0], coords[j, 1]) for j in range(n_sub)
    ])
    order = np.argsort(angles)
    day_labels = np.zeros(n_sub, dtype=int)
    for d in range(work_days_actual):
        start = (d * n_sub) // work_days_actual
        end = ((d + 1) * n_sub) // work_days_actual
        day_labels[order[start:end]] = d
    return day_labels


def smart_slice(df_sorted, n_sales, min_sz, max_sz):
    """
    Memotong urutan toko berdasarkan CELAH TERBESAR (Gap).
    Digunakan untuk Traffic, Sector, Blocking.
    """
    pts = df_sorted[['C_LAT', 'C_LONG']].values
    n_pts = len(pts)
    if n_sales <= 1: return [df_sorted.index.tolist()]

    # Hitung jarak antar titik berurutan
    gaps = np.sqrt(np.sum((pts[:-1] - pts[1:])**2, axis=1))
    
    cuts = [0]
    curr = 0
    target = n_pts / n_sales
    
    for i in range(n_sales - 1):
        ideal = curr + int(target)
        # Cari celah terbaik di sekitar target ideal (Window Search)
        # Window dibatasi oleh min_size dan max_size
        start = max(curr + min_sz, ideal - int(target*0.2))
        end = min(curr + max_sz, ideal + int(target*0.2))
        
        # Safety bounds
        start = max(curr + 1, start)
        rem_sales = n_sales - 1 - i
        end = min(n_pts - rem_sales, end)
        
        if start >= end:
            best = ideal # Terpaksa potong ideal
        else:
            # Potong di GAP TERBESAR dalam window
            w_gaps = gaps[start:end]
            if len(w_gaps) > 0:
                best = start + np.argmax(w_gaps) + 1
            else:
                best = ideal
        
        cuts.append(best)
        curr = best
    
    cuts.append(n_pts)
    
    # Convert cuts to indices
    chunks = []
    for i in range(len(cuts)-1):
        chunks.append(df_sorted.iloc[cuts[i]:cuts[i+1]].index.tolist())
    return chunks

# ==============================================================================
# 3. STRATEGY DEFINITIONS (Wajah Algoritma)
# ==============================================================================

def run_strategy_natural(df, n_sales, bounds, team=None):
    """
    Strategi: GUMPALAN (Blobs).
    Menggunakan Voronoi/KMeans untuk menjamin NO OVERLAP.
    Jika team.enable_smoothing=True, opsi smoothing KNN diterapkan.
    Fallback: jika KMeans gagal atau melanggar bounds → strict slice (sudut dari centroid) tetap dalam bounds.
    """
    coords = df[["C_LAT", "C_LONG"]].values.astype(float)
    n = len(coords)
    min_sz, max_sz = bounds

    if KMeansConstrained is None:
        raise RuntimeError("k_means_constrained is required for NATURAL strategy. Install: pip install k-means-constrained")

    labels = None
    try:
        labels = KMeansConstrained(
            n_clusters=n_sales, size_min=min_sz, size_max=max_sz, random_state=42
        ).fit_predict(coords)
        if _validate_counts(labels, n_sales, min_sz, max_sz):
            if team and getattr(team, "enable_smoothing", False):
                k = max(3, min(50, int(getattr(team, "smoothing_neighbors", 15) or 15)))
                labels = knn_majority_smoothing(coords, labels, n_sales, min_sz, max_sz, k)
            return [df.index[labels == k].tolist() for k in range(n_sales)], "CENTROID"
        logger.warning("[engine] NATURAL sales labels violated bounds, falling back to strict angle slicing")
    except Exception as e:
        logger.warning(f"[engine] NATURAL sales KMeans failed: {e}, falling back to strict angle slicing")

    # Fallback strict: urut berdasarkan sudut dari centroid, potong sesuai bounds
    ct = coords.mean(axis=0)
    angles = np.array([
        bearing(ct[0], ct[1], coords[j, 0], coords[j, 1]) for j in range(n)
    ])
    order = np.argsort(angles)
    sizes = _compute_chunk_sizes(n, n_sales, min_sz, max_sz)
    labels = _labels_from_sorted_order(n, order, sizes)
    return [df.index[labels == k].tolist() for k in range(n_sales)], "CENTROID"

def run_strategy_traffic(df, n_sales, bounds, center):
    """Strategi: BINTANG (Star). Dari Gudang menyebar ke luar."""
    lat, lon = center
    df['_score'] = df.apply(lambda r: haversine(lat, lon, r['C_LAT'], r['C_LONG']), axis=1)
    df_sorted = df.sort_values('_score')
    return smart_slice(df_sorted, n_sales, bounds[0], bounds[1]), "_score"

def run_strategy_sector(df, n_sales, bounds, center):
    """Strategi: RADAR (Sweep). Memutar seperti jarum jam."""
    lat, lon = center
    df['_score'] = df.apply(lambda r: bearing(lat, lon, r['C_LAT'], r['C_LONG']), axis=1)
    df_sorted = df.sort_values('_score')
    return smart_slice(df_sorted, n_sales, bounds[0], bounds[1]), "_score"


def _sector_alternating_blocks(
    df: pd.DataFrame,
    n_sales: int,
    work_days: int,
    depo_lat: float,
    depo_lon: float,
    ratio: float,
    lock_col: str | None,
) -> list[tuple[int, int, list]]:
    """
    Bagi wilayah menjadi n_sales * work_days blok (urut bearing), assign round-robin:
    blok 0→(S0,D0), blok 1→(S1,D0), ..., blok 6→(S0,D1), ... (ALTERNATING).
    Return: list of (sales_i, day_idx, index_list) per blok.
    Lock: jika lock_col (kelurahan/kecamatan), kelompok tidak dipecah; urut centroid by bearing.
    """
    n_blocks = n_sales * max(1, int(work_days))
    if n_blocks <= 0:
        return []

    if lock_col is None or lock_col not in df.columns:
        # Tanpa lock: urut toko by bearing, potong jadi n_blocks chunk
        df = df.copy()
        df["_bearing"] = df.apply(
            lambda r: bearing(depo_lat, depo_lon, float(r["C_LAT"]), float(r["C_LONG"])), axis=1
        )
        df_sorted = df.sort_values("_bearing")
        n = len(df_sorted)
        size_min, size_max = _calculate_bounds(n, n_blocks, ratio)
        sizes = _compute_chunk_sizes(n, n_blocks, size_min, size_max)
        chunks = _chunks_from_sorted_indices(df_sorted.index.tolist(), sizes)
        out = []
        for b, idx_list in enumerate(chunks):
            sales_i = b % n_sales
            day_idx = b // n_sales
            out.append((sales_i, day_idx, idx_list))
        return out

    # Lock KELURAHAN/KECAMATAN: KMeans pada centroid kelompok (bukan greedy), konsisten dengan strategi lain
    key_series = df[lock_col].fillna("UNKNOWN").astype(str)
    groups = []
    for g_key, g_df in df.groupby(key_series, dropna=False):
        w = len(g_df)
        if w <= 0:
            continue
        groups.append({
            "key": str(g_key),
            "idxs": g_df.index.tolist(),
            "w": w,
            "lat": float(g_df["C_LAT"].mean()),
            "lon": float(g_df["C_LONG"].mean()),
        })
    if not groups:
        return []
    min_sz, max_sz = _cluster_bounds(len(groups), n_blocks, ratio)
    block_labels = _traffic_groups_assign_kmeans(groups, n_blocks, min_sz, max_sz)
    bins_idxs = [[] for _ in range(n_blocks)]
    for i, g in enumerate(groups):
        b = int(block_labels[i])
        bins_idxs[b].append(g)
    out = []
    for b in range(n_blocks):
        idx_list = []
        for g in bins_idxs[b]:
            idx_list.extend(g["idxs"])
        sales_i = b % n_sales
        day_idx = b // n_sales
        out.append((sales_i, day_idx, idx_list))
    return out


def _traffic_groups_assign_kmeans(groups, n_clusters, size_min, size_max):
    """Assign each group to cluster 0..n_clusters-1 via KMeans on group centroids. Returns array (one label per group, same order as groups)."""
    if not groups or n_clusters <= 0:
        return np.array([], dtype=int)
    n_g = len(groups)
    if n_clusters >= n_g:
        return np.minimum(np.arange(n_g), n_clusters - 1)
    centroids = np.array([[g["lat"], g["lon"]] for g in groups], dtype=float)
    smin = max(1, size_min)
    smax = max(smin + 1, min(n_g, size_max))
    if KMeansConstrained is not None:
        try:
            lbl = KMeansConstrained(
                n_clusters=n_clusters, size_min=smin, size_max=smax, random_state=42
            ).fit_predict(centroids)
            if _validate_counts(lbl, n_clusters, smin, smax):
                return lbl
            logger.warning("[engine] Centroid group labels violated bounds, falling back to strict angle slicing")
        except Exception as e:
            logger.warning(f"[engine] Centroid KMeans failed: {e}, falling back to strict angle slicing with bounds")
    # Fallback: urut centroid berdasarkan sudut dari centroid global, potong sesuai bounds
    ct = centroids.mean(axis=0)
    angles = np.array([
        bearing(ct[0], ct[1], centroids[j, 0], centroids[j, 1]) for j in range(n_g)
    ])
    order = np.argsort(angles)
    sizes = _compute_chunk_sizes(n_g, n_clusters, smin, smax)
    return _labels_from_sorted_order(n_g, order, sizes)


def _process_traffic_day_first(df, df_master, depo_id, depo_lat, depo_lon, plan_id, team, work_days, ratio, target_buffer_percent, sales_index_offset):
    """
    TRAFFIC: KMeans di semua level. Mendukung lock KELURAHAN/KECAMATAN.
    1. Semua toko (atau kelompok lock) dibagi work_days hari — KMeans geografis.
    2. Setiap hari dibagi n sales — KMeans pada toko/kelompok hari itu.
    3. Setiap blok (hari, sales) dibagi 2 pekan (M2) — KMeans 2 untuk visit_ganjil/visit_genap.
    """
    results = []
    uuid_map = df_master.set_index("customer_code")["id"].to_dict()
    day_names = constants.DAY_NAMES
    base_name = getattr(team, "flags", [constants.DEFAULT_SALES_NAME])[0] if getattr(team, "flags", None) else constants.DEFAULT_SALES_NAME
    n_sales = team.personnel
    work_days_actual = max(1, int(work_days))
    cycle = str(getattr(team, "cycle", "M1")).upper()
    is_m2 = "M2" in cycle
    admin_lock = _resolve_admin_lock(team)
    use_lock = admin_lock in ("KELURAHAN", "KECAMATAN")
    lock_col = "kelurahan" if admin_lock == "KELURAHAN" else "kecamatan" if use_lock else None

    # 1. Bagi jadi work_days hari — KMeans geografis per TOKO dengan toleransi (balance_ratio).
    #    Lock tidak dipakai di level hari: hari tetap boleh dipecah agar beban per hari merata.
    day_labels = _assign_days_geographic(df, work_days_actual, target_buffer_percent)

    for d_idx in range(work_days_actual):
        mask = day_labels == d_idx
        if not np.any(mask):
            continue
        day_sub = df.loc[mask].copy()
        n_day = len(day_sub)

        # 2. Hari ini dibagi jadi n sales — KMeans. Jika lock: KMeans pada kelompok (kelurahan/kecamatan).
        if n_sales <= 1:
            sales_chunks = [day_sub.index.tolist()]
        elif n_day <= n_sales:
            sales_chunks = [[day_sub.index[i]] for i in range(n_day)] + [[] for _ in range(n_sales - n_day)]
        elif use_lock and lock_col and lock_col in day_sub.columns:
            key_d = day_sub[lock_col].fillna("UNKNOWN").astype(str)
            groups_d = []
            key_to_grp = {}
            for g_key, g_df in day_sub.assign(_k=key_d).groupby("_k", dropna=False):
                idxs = g_df.index.tolist()
                groups_d.append({
                    "key": str(g_key), "idxs": idxs,
                    "lat": float(g_df["C_LAT"].mean()), "lon": float(g_df["C_LONG"].mean()),
                })
                key_to_grp[str(g_key)] = len(groups_d) - 1
            n_gd = len(groups_d)
            if n_gd >= n_sales:
                bounds_day = _calculate_bounds(n_day, n_sales, ratio)
                bounds_grp = _cluster_bounds(n_gd, n_sales, ratio)
                sales_labels_grp = _traffic_groups_assign_kmeans(groups_d, n_sales, bounds_grp[0], bounds_grp[1])
            else:
                sales_labels_grp = np.minimum(np.arange(n_gd), n_sales - 1)
            sales_chunks = [[] for _ in range(n_sales)]
            for g, s in zip(groups_d, sales_labels_grp):
                sales_chunks[s].extend(g["idxs"])
        elif KMeansConstrained is not None:
            bounds_day = _calculate_bounds(n_day, n_sales, ratio)
            coords = day_sub[["C_LAT", "C_LONG"]].values.astype(float)
            try:
                labels = KMeansConstrained(
                    n_clusters=n_sales,
                    size_min=bounds_day[0],
                    size_max=bounds_day[1],
                    random_state=42,
                ).fit_predict(coords)
                if _validate_counts(labels, n_sales, bounds_day[0], bounds_day[1]):
                    sales_chunks = [day_sub.index[labels == k].tolist() for k in range(n_sales)]
                else:
                    raise RuntimeError("sales labels violated bounds")
            except Exception as e:
                logger.warning(f"[engine] TRAFFIC sales split fallback (KMeans failed/violated): {e}")
                day_sub["_score"] = day_sub.apply(
                    lambda r: haversine(depo_lat, depo_lon, r["C_LAT"], r["C_LONG"]), axis=1
                )
                block_sorted = day_sub.sort_values("_score")
                sizes = _compute_chunk_sizes(n_day, n_sales, bounds_day[0], bounds_day[1])
                sales_chunks = _chunks_from_sorted_indices(block_sorted.index, sizes)
        else:
            bounds_day = _calculate_bounds(n_day, n_sales, ratio)
            day_sub["_score"] = day_sub.apply(
                lambda r: haversine(depo_lat, depo_lon, r["C_LAT"], r["C_LONG"]), axis=1
            )
            block_sorted = day_sub.sort_values("_score")
            sizes = _compute_chunk_sizes(n_day, n_sales, bounds_day[0], bounds_day[1])
            sales_chunks = _chunks_from_sorted_indices(block_sorted.index, sizes)

        # 3. Setiap (hari, sales) dibagi 2 pekan (jika M2) — tentukan visit_ganjil / visit_genap
        for sales_i, idxs in enumerate(sales_chunks):
            if not idxs:
                continue
            sub = day_sub.loc[idxs].copy()
            sub["_score"] = sub.apply(
                lambda r: haversine(depo_lat, depo_lon, r["C_LAT"], r["C_LONG"]), axis=1
            )
            n_sub = len(sub)

            if is_m2 and n_sub >= 2:
                if use_lock and lock_col and lock_col in sub.columns:
                    key_s = sub[lock_col].fillna("UNKNOWN").astype(str)
                    groups_m2 = []
                    for g_key, g_df in sub.assign(_k=key_s).groupby("_k", dropna=False):
                        groups_m2.append({
                            "key": str(g_key), "idxs": g_df.index.tolist(),
                            "lat": float(g_df["C_LAT"].mean()), "lon": float(g_df["C_LONG"].mean()),
                        })
                    if len(groups_m2) >= 2:
                        smin, smax = _cluster_bounds(len(groups_m2), 2, ratio)
                        lbl_grp = _traffic_groups_assign_kmeans(groups_m2, 2, smin, smax)
                        key_to_lbl = {g["key"]: lbl_grp[j] for j, g in enumerate(groups_m2)}
                        sub["_ganjil"] = [key_to_lbl.get(key_s.loc[i], 0) == 0 for i in sub.index]
                        sub["_genap"] = [key_to_lbl.get(key_s.loc[i], 0) == 1 for i in sub.index]
                    else:
                        sub["_ganjil"] = True
                        sub["_genap"] = False
                elif KMeansConstrained is not None:
                    try:
                        coords = sub[["C_LAT", "C_LONG"]].values.astype(float)
                        m2_min, m2_max = _calculate_bounds(n_sub, 2, ratio)
                        lbl = KMeansConstrained(
                            n_clusters=2, size_min=m2_min, size_max=m2_max, random_state=42
                        ).fit_predict(coords)
                        sub["_ganjil"] = lbl == 0
                        sub["_genap"] = lbl == 1
                    except Exception as e:
                        logger.warning(f"[engine] TRAFFIC M2 per (hari,sales) failed: {e}, fallback ganjil-only")
                        sub["_ganjil"] = True
                        sub["_genap"] = False
                else:
                    mid = n_sub // 2
                    sub["_ganjil"] = np.arange(n_sub) < mid
                    sub["_genap"] = np.arange(n_sub) >= mid
            else:
                sub["_ganjil"] = True
                sub["_genap"] = True if not is_m2 else (n_sub == 0)

            sub = sub.sort_values("_score")
            s_name = f"{depo_id}-{base_name}-{sales_i + 1 + sales_index_offset:02d}"
            for order, (_, row) in enumerate(sub.iterrows(), 1):
                uid = row["customer_code"]
                results.append({
                    "plan_id": str(plan_id),
                    "store_id": str(uuid_map.get(uid, uid)),
                    "sales_person_name": s_name,
                    "day_of_week": day_names.get(d_idx % 7, "Senin"),
                    "visit_cycle": getattr(team, "cycle", "M1"),
                    "visit_ganjil": bool(row["_ganjil"]),
                    "visit_genap": bool(row["_genap"]),
                    "visit_order": order,
                })

    return results


# ==============================================================================
# 3.5 ROAD STRATEGY (Jalan Raya via OSRM)
# ==============================================================================

def _process_road_day_first(df, df_master, depo_id, depo_lat, depo_lon, plan_id, team, work_days, ratio, target_buffer_percent, sales_index_offset):
    """
    ROAD: Seperti TRAFFIC tapi pakai jarak jalan raya (OSRM).
    1. Urut toko berdasarkan driving distance dari depo (concentric by road).
    2. Bagi ke work_days hari → n_sales per hari (sama struktur TRAFFIC).
    3. Visit order: solve_tsp_road (TSP jalan raya) per (sales, day).
    Fallback ke TRAFFIC (haversine) jika OSRM gagal.
    """
    try:
        from app.services.osrm_client import fetch_depo_to_stores_distances
    except ImportError:
        logger.warning("[engine] OSRM client not available, ROAD fallback to TRAFFIC")
        return _process_traffic_day_first(df, df_master, depo_id, depo_lat, depo_lon, plan_id, team, work_days, ratio, target_buffer_percent, sales_index_offset)

    store_coords = [(float(r["C_LAT"]), float(r["C_LONG"])) for _, r in df.iterrows()]
    distances = fetch_depo_to_stores_distances(depo_lat, depo_lon, store_coords)
    if distances is None or len(distances) != len(df):
        logger.warning("[engine] OSRM depo-to-stores failed, ROAD fallback to TRAFFIC")
        return _process_traffic_day_first(df, df_master, depo_id, depo_lat, depo_lon, plan_id, team, work_days, ratio, target_buffer_percent, sales_index_offset)

    df = df.copy()
    df["_score"] = distances
    df_sorted = df.sort_values("_score").reset_index(drop=True)

    results = []
    uuid_map = df_master.set_index("customer_code")["id"].to_dict()
    day_names = constants.DAY_NAMES
    base_name = getattr(team, "flags", [constants.DEFAULT_SALES_NAME])[0] if getattr(team, "flags", None) else constants.DEFAULT_SALES_NAME
    n_sales = team.personnel
    work_days_actual = max(1, int(work_days))
    cycle = str(getattr(team, "cycle", "M1")).upper()
    is_m2 = "M2" in cycle
    admin_lock = _resolve_admin_lock(team)
    use_lock = admin_lock in ("KELURAHAN", "KECAMATAN")
    lock_col = "kelurahan" if admin_lock == "KELURAHAN" else "kecamatan" if use_lock else None

    day_labels = _assign_days_geographic(df_sorted, work_days_actual, target_buffer_percent)

    for d_idx in range(work_days_actual):
        mask = day_labels == d_idx
        if not np.any(mask):
            continue
        day_sub = df_sorted.loc[mask].copy()
        n_day = len(day_sub)

        if n_sales <= 1:
            sales_chunks = [day_sub.index.tolist()]
        elif n_day <= n_sales:
            sales_chunks = [[day_sub.index[i]] for i in range(n_day)] + [[] for _ in range(n_sales - n_day)]
        elif use_lock and lock_col and lock_col in day_sub.columns:
            key_d = day_sub[lock_col].fillna("UNKNOWN").astype(str)
            groups_d = []
            for g_key, g_df in day_sub.assign(_k=key_d).groupby("_k", dropna=False):
                idxs = g_df.index.tolist()
                groups_d.append({
                    "key": str(g_key), "idxs": idxs,
                    "lat": float(g_df["C_LAT"].mean()), "lon": float(g_df["C_LONG"].mean()),
                })
            n_gd = len(groups_d)
            if n_gd >= n_sales:
                bounds_grp = _cluster_bounds(n_gd, n_sales, ratio)
                sales_labels_grp = _traffic_groups_assign_kmeans(groups_d, n_sales, bounds_grp[0], bounds_grp[1])
            else:
                sales_labels_grp = np.minimum(np.arange(n_gd), n_sales - 1)
            sales_chunks = [[] for _ in range(n_sales)]
            for g, s in zip(groups_d, sales_labels_grp):
                sales_chunks[s].extend(g["idxs"])
        else:
            bounds_day = _calculate_bounds(n_day, n_sales, ratio)
            day_sub_sorted = day_sub.sort_values("_score")
            sizes = _compute_chunk_sizes(n_day, n_sales, bounds_day[0], bounds_day[1])
            sales_chunks = _chunks_from_sorted_indices(day_sub_sorted.index, sizes)

        for sales_i, idxs in enumerate(sales_chunks):
            if not idxs:
                continue
            sub = day_sub.loc[idxs].copy()
            n_sub = len(sub)

            if is_m2 and n_sub >= 2 and KMeansConstrained is not None:
                try:
                    coords = sub[["C_LAT", "C_LONG"]].values.astype(float)
                    m2_min, m2_max = _calculate_bounds(n_sub, 2, ratio)
                    lbl = KMeansConstrained(
                        n_clusters=2, size_min=m2_min, size_max=m2_max, random_state=42
                    ).fit_predict(coords)
                    sub["_ganjil"] = lbl == 0
                    sub["_genap"] = lbl == 1
                except Exception as e:
                    logger.warning(f"[engine] ROAD M2 split failed: {e}, fallback ganjil-only")
                    sub["_ganjil"] = True
                    sub["_genap"] = False
            elif is_m2 and n_sub >= 2:
                mid = n_sub // 2
                sub["_ganjil"] = np.arange(n_sub) < mid
                sub["_genap"] = np.arange(n_sub) >= mid
            else:
                sub["_ganjil"] = True
                sub["_genap"] = True if not is_m2 else (n_day == 0)

            sub_df = sub.copy()
            sub_df["latitude"] = sub_df["C_LAT"]
            sub_df["longitude"] = sub_df["C_LONG"]
            ordered_codes = solve_tsp_road(sub_df, depo_lat, depo_lon)
            code_to_row = sub.set_index("customer_code")
            s_name = f"{depo_id}-{base_name}-{sales_i + 1 + sales_index_offset:02d}"

            for order, code in enumerate(ordered_codes, 1):
                if code not in code_to_row.index:
                    continue
                row = code_to_row.loc[code]
                uid = row["customer_code"]
                results.append({
                    "plan_id": str(plan_id),
                    "store_id": str(uuid_map.get(uid, uid)),
                    "sales_person_name": s_name,
                    "day_of_week": day_names.get(d_idx % 7, "Senin"),
                    "visit_cycle": getattr(team, "cycle", "M1"),
                    "visit_ganjil": bool(row["_ganjil"]),
                    "visit_genap": bool(row["_genap"]),
                    "visit_order": order,
                })

    return results


# ==============================================================================
# 4. MAIN PIPELINE (Pabrik Rute)
# ==============================================================================

def _process_sector_alternating(
    df: pd.DataFrame,
    df_master: pd.DataFrame,
    depo_id: str,
    depo_lat: float,
    depo_lon: float,
    plan_id: str,
    team,
    work_days: int,
    ratio: float,
    sales_index_offset: int,
) -> tuple[list, pd.DataFrame]:
    """
    SECTOR ALTERNATING: 36 blok (n_sales * work_days), round-robin blok→(sales, day).
    Menghormati lock KELURAHAN/KECAMATAN (kelompok utuh, urut centroid by bearing).
    """
    n_sales = team.personnel
    work_days_actual = max(1, int(work_days))
    admin_lock = _resolve_admin_lock(team)
    lock_col = None
    if admin_lock in ("KELURAHAN", "KECAMATAN"):
        lock_col = "kelurahan" if admin_lock == "KELURAHAN" else "kecamatan"

    blocks = _sector_alternating_blocks(
        df, n_sales, work_days_actual, depo_lat, depo_lon, ratio, lock_col
    )

    results = []
    uuid_map = df_master.set_index("customer_code")["id"].to_dict()
    day_names = constants.DAY_NAMES
    base_name = getattr(team, "flags", [constants.DEFAULT_SALES_NAME])[0] if getattr(team, "flags", None) else constants.DEFAULT_SALES_NAME
    cycle = str(getattr(team, "cycle", "M1")).upper()
    is_m2 = "M2" in cycle

    for sales_i, day_idx, idx_list in blocks:
        if not idx_list:
            continue
        day_sub = df.loc[idx_list].copy()
        day_sub["_score"] = day_sub.apply(
            lambda r: bearing(depo_lat, depo_lon, float(r["C_LAT"]), float(r["C_LONG"])), axis=1
        )
        day_sub = day_sub.sort_values("_score")
        n_day = len(day_sub)
        s_name = f"{depo_id}-{base_name}-{sales_i + 1 + sales_index_offset:02d}"

        if is_m2 and n_day >= 2 and KMeansConstrained is not None:
            try:
                coords = day_sub[["C_LAT", "C_LONG"]].values.astype(float)
                m2_min, m2_max = _calculate_bounds(n_day, 2, ratio)
                lbl = KMeansConstrained(
                    n_clusters=2, size_min=m2_min, size_max=m2_max, random_state=42
                ).fit_predict(coords)
                day_sub["_ganjil"] = lbl == 0
                day_sub["_genap"] = lbl == 1
            except Exception as e:
                logger.warning(f"[engine] SECTOR ALTERNATING M2 failed for (sales,day) chunk: {e}, fallback ganjil-only")
                day_sub["_ganjil"] = True
                day_sub["_genap"] = False
        elif is_m2 and n_day >= 2:
            mid = n_day // 2
            day_sub["_ganjil"] = np.arange(n_day) < mid
            day_sub["_genap"] = np.arange(n_day) >= mid
        else:
            day_sub["_ganjil"] = True
            day_sub["_genap"] = True if not is_m2 else (n_day == 0)

        order = 1
        for _, row in day_sub.iterrows():
            uid = row["customer_code"]
            results.append({
                "plan_id": str(plan_id),
                "store_id": str(uuid_map.get(uid, uid)),
                "sales_person_name": s_name,
                "day_of_week": day_names.get(day_idx % 7, "Senin"),
                "visit_cycle": getattr(team, "cycle", "M1"),
                "visit_ganjil": bool(row["_ganjil"]),
                "visit_genap": bool(row["_genap"]),
                "visit_order": order,
            })
            order += 1

    return results, df


def process_sales_team_routes(df_pool, df_master, depo_id, depo_lat, depo_lon, plan_id, team, work_days, target_buffer_percent, sales_index_offset=0):
    """
    Fungsi Utama yang bersih dari legacy code spaghetti.
    """
    # A. CONFIGURATION — deduplikasi customer_code agar satu toko hanya masuk satu hari (cegah overlap)
    df = df_pool.copy()
    if "customer_code" in df.columns:
        before = len(df)
        df = df.drop_duplicates(subset=["customer_code"], keep="first").reset_index(drop=True)
        if len(df) < before:
            logger.warning(f"[engine] Dropped {before - len(df)} duplicate customer_code rows to prevent day overlap")
    else:
        df = df.reset_index(drop=True)
    strat = str(getattr(team, "strategy", "NATURAL")).upper()
    n_sales = team.personnel
    ratio = _resolve_balance_ratio(team, 0.9)
    admin_lock = _resolve_admin_lock(team)

    logger.info(f"START: {strat} | Sales: {n_sales} | Stores: {len(df)} | Lock: {admin_lock}")

    if len(df) == 0: return [], df

    # B. EXECUTE STRATEGY (PARTITIONING)
    bounds = _calculate_bounds(len(df), n_sales, ratio)
    chunks = []
    sort_col = "C_LAT"

    # Admin lock (KELURAHAN/KECAMATAN): hanya di level SALES (satu kelompok utuh per sales).
    # Level hari tetap dipecah per toko dengan toleransi (balance_ratio) di semua strategi.
    if admin_lock in ("KELURAHAN", "KECAMATAN") and "TRAFFIC" not in strat:
        lock_col = "kelurahan" if admin_lock == "KELURAHAN" else "kecamatan"
        labels = _admin_lock_labels(df, lock_col, n_sales, strat, ratio)
        chunks = [df.index[labels == k].tolist() for k in range(n_sales)]
        sort_col = "C_ANG" if ("SECTOR" in strat or "PIZZA" in strat) else "C_LAT"
    elif "ROAD" in strat:
        results = _process_road_day_first(df, df_master, depo_id, depo_lat, depo_lon, plan_id, team, work_days, ratio, target_buffer_percent, sales_index_offset)
        return results, df
    elif "TRAFFIC" in strat:
        results = _process_traffic_day_first(df, df_master, depo_id, depo_lat, depo_lon, plan_id, team, work_days, ratio, target_buffer_percent, sales_index_offset)
        return results, df
    elif ("SECTOR" in strat or "PIZZA" in strat) and "ALTERNATING" in strat:
        res, df_out = _process_sector_alternating(
            df, df_master, depo_id, depo_lat, depo_lon, plan_id, team, work_days, ratio, sales_index_offset
        )
        return res, df_out
    elif "SECTOR" in strat or "PIZZA" in strat:
        chunks, sort_col = run_strategy_sector(df, n_sales, bounds, (depo_lat, depo_lon))
    else:  # NATURAL
        chunks, sort_col = run_strategy_natural(df, n_sales, bounds, team)

    # C. SEQUENCING & FORMATTING (VISUALIZATION)
    results = []
    uuid_map = df_master.set_index('customer_code')['id'].to_dict()
    day_names = constants.DAY_NAMES
    base_name = getattr(team, "flags", [constants.DEFAULT_SALES_NAME])[0] if getattr(team, "flags", None) else constants.DEFAULT_SALES_NAME

    for i, idxs in enumerate(chunks):
        if not idxs: continue
        
        # 1. Ambil Data Sales Ini
        sub = df.loc[idxs].copy()
        s_name = f"{depo_id}-{base_name}-{i+1+sales_index_offset:02d}"
        
        # 2. Urutkan Lagi untuk Kunjungan (PENTING!)
        if sort_col == "CENTROID":
            ct = sub[['C_LAT', 'C_LONG']].mean()
            sub['_final_sort'] = sub.apply(lambda r: haversine(ct[0], ct[1], r['C_LAT'], r['C_LONG']), axis=1)
            sub = sub.sort_values('_final_sort')
        elif sort_col in sub.columns:
            sub = sub.sort_values(sort_col)
        else:
            sub = sub.sort_values('C_LAT', ascending=False)
            
        # 3. PEMBAGIAN: (1) Block sales → work_days zona hari; (2) tiap blok hari → ganjil-genap bila M2
        cycle = str(getattr(team, "cycle", "M1")).upper()
        is_m2 = "M2" in cycle
        work_days_actual = max(1, int(work_days))
        day_labels = _assign_days_geographic(sub, work_days_actual, target_buffer_percent)

        for d_idx in range(work_days_actual):
            mask = (day_labels == d_idx)
            if not np.any(mask):
                continue
            day_sub = sub.iloc[mask].copy()

            if sort_col == "CENTROID":
                dct = day_sub[["C_LAT", "C_LONG"]].mean()
                day_sub["_final_sort"] = day_sub.apply(
                    lambda r: haversine(dct[0], dct[1], r["C_LAT"], r["C_LONG"]), axis=1
                )
                day_sub = day_sub.sort_values("_final_sort")
            elif sort_col in day_sub.columns:
                day_sub = day_sub.sort_values(sort_col)

            n_day = len(day_sub)
            if is_m2 and n_day >= 2 and KMeansConstrained is not None:
                try:
                    coords = day_sub[["C_LAT", "C_LONG"]].values.astype(float)
                    m2_min, m2_max = _calculate_bounds(n_day, 2, ratio)
                    lbl = KMeansConstrained(
                        n_clusters=2,
                        size_min=m2_min,
                        size_max=m2_max,
                        random_state=42,
                    ).fit_predict(coords)
                    day_sub["_ganjil"] = lbl == 0
                    day_sub["_genap"] = lbl == 1
                except Exception as e:
                    logger.warning(f"[engine] M2 bi-weekly split failed for day chunk: {e}, fallback ganjil-only")
                    day_sub["_ganjil"] = True
                    day_sub["_genap"] = False
            elif is_m2 and n_day >= 2:
                mid = n_day // 2
                day_sub["_ganjil"] = np.arange(n_day) < mid
                day_sub["_genap"] = np.arange(n_day) >= mid
            else:
                day_sub["_ganjil"] = True
                day_sub["_genap"] = True if not is_m2 else (n_day == 0)

            order = 1
            for _, row in day_sub.iterrows():
                uid = row["customer_code"]
                results.append({
                    "plan_id": str(plan_id),
                    "store_id": str(uuid_map.get(uid, uid)),
                    "sales_person_name": s_name,
                    "day_of_week": day_names.get(d_idx % 7, "Senin"),
                    "visit_cycle": getattr(team, "cycle", "M1"),
                    "visit_ganjil": bool(row["_ganjil"]),
                    "visit_genap": bool(row["_genap"]),
                    "visit_order": order,
                })
                order += 1

    return results, df

# ==============================================================================
# 5. WRAPPER UNTUK FLEET (Agar support Multi-Fleet)
# ==============================================================================

def process_fleet_partition_strategy(df_pool, df_master, depo_id, depo_lat, depo_lon, plan_id, team, work_days, target_buffer_percent, n_fleets, sales_index_offset=0):
    # Jika n_fleets > 1, kita potong dulu secara Geometris Sederhana (Blocking)
    # Lalu setiap potongan dijalankan sebagai tim terpisah
    if n_fleets <= 1:
        return process_sales_team_routes(df_pool, df_master, depo_id, depo_lat, depo_lon, plan_id, team, work_days, target_buffer_percent, sales_index_offset)
    
    # Simple Latitude Split for Fleets
    df_pool = df_pool.sort_values('C_LAT', ascending=False)
    splits = np.array_split(df_pool, n_fleets)
    
    all_res = []
    curr_off = sales_index_offset
    per_fleet = max(1, int(team.personnel / n_fleets))
    
    for part in splits:
        # Clone team config
        class SubTeam:
            def __init__(self, p): self.__dict__ = p.__dict__.copy()
        s_team = SubTeam(team)
        s_team.personnel = per_fleet
        inner = team.strategy.replace("FLEET", "").replace("PARTITION", "").replace("_", "").strip() or "NATURAL"
        s_team.strategy = "NATURAL" if "HILBERT" in (inner or "") else (inner if inner else "NATURAL")
        
        res, _ = process_sales_team_routes(part, df_master, depo_id, depo_lat, depo_lon, plan_id, s_team, work_days, target_buffer_percent, curr_off)
        all_res.extend(res)
        curr_off += per_fleet
        
    return all_res, df_pool