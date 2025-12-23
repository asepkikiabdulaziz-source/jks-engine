# CORE LOGIC - DO NOT REFACTOR WITHOUT APPROVAL
import math
import numpy as np
import pandas as pd
from scipy.spatial.distance import cdist
from k_means_constrained import KMeansConstrained
from ortools.constraint_solver import routing_enums_pb2
from ortools.constraint_solver import pywrapcp

from app.models.enums import SplitDirection
from app.core.config import settings
from app.core.logger import logger

# ========================================
# CONSTANTS
# ========================================

# Geographic conversion
KM_PER_DEGREE = 111.0  # Average km per degree (lat/long)
EARTH_RADIUS_KM = 6371.0  # Earth radius in kilometers
METERS_PER_KM = 1000  # Meter conversion factor
BEARING_NORMALIZE = 360  # Bearing normalization (degrees)

# Clustering constraints
SALES_CLUSTER_MIN_RATIO = 0.7  # Min 70% of average per sales
SALES_CLUSTER_MAX_RATIO = 1.3  # Max 130% of average per sales
DAY_CLUSTER_MIN_RATIO = 0.4    # Min 40% for bi-weekly split
DAY_CLUSTER_MAX_RATIO = 0.6    # Max 60% for bi-weekly split

# Strategy weighting
BLOCKING_DOMINANT_WEIGHT = 100.0  # Weight for dominant dimension in BLOCKING strategy
BLOCKING_SECONDARY_WEIGHT = 1.0   # Weight for secondary dimension
# PIZZA_ANGLE_WEIGHT deprecated: SECTOR strategy now uses slice-based assignment, not clustering

# TSP parameters - Use config value (can be overridden via environment)
TSP_TIME_LIMIT_SECONDS = settings.tsp_time_limit_seconds

# K-Means random state (for reproducibility)
KMEANS_RANDOM_STATE = 42

# Day names mapping
DAY_NAMES = {
    0: 'Senin', 1: 'Selasa', 2: 'Rabu', 
    3: 'Kamis', 4: 'Jumat', 5: 'Sabtu', 6: 'Minggu'
}

# Default sales name fallback
DEFAULT_SALES_NAME = "SALES"

# ========================================
# HELPER FUNCTIONS
# ========================================

def _resolve_balance_ratio(team) -> float:
    """
    Resolve balance ratio from team config safely.
    Range: 0.5 .. 1.0
    """
    try:
        raw: float = float(getattr(team, "balance_ratio", 0.8) or 0.8)
    except Exception as e:
        logger.warning(f"Failed to parse balance_ratio for team, using default 0.8: {e}")
        raw = 0.8
    return max(0.5, min(1.0, raw))


def _resolve_split_dir_value(team) -> str:
    """
    Resolve split direction to the legacy SplitDirection.value strings used in engine:
    - NORTH_SOUTH -> "Utara-Selatan"
    - EAST_WEST -> "Timur-Barat"
    """
    # New field (requested): "NORTH_SOUTH" / "EAST_WEST"
    split_direction_raw = getattr(team, "split_direction", None)
    if split_direction_raw is not None:
        s: str = str(split_direction_raw).strip().upper().replace("-", "_").replace(" ", "_")
        if s in ("EAST_WEST", "HORIZONTAL", "Timur-Barat", "TIMUR-BARAT"):
            return SplitDirection.HORIZONTAL.value
        return SplitDirection.VERTICAL.value

    # Legacy field: "Utara-Selatan" / "Timur-Barat"
    legacy = getattr(team, "split_dir", None)
    if legacy in (SplitDirection.VERTICAL.value, SplitDirection.HORIZONTAL.value, 
                  "Utara-Selatan", "Timur-Barat", "NORTH_SOUTH", "EAST_WEST"):
        # Normalize legacy values
        if legacy in ("Utara-Selatan", "NORTH_SOUTH"):
            return SplitDirection.VERTICAL.value
        elif legacy in ("Timur-Barat", "EAST_WEST"):
            return SplitDirection.HORIZONTAL.value
        return str(legacy)
    return SplitDirection.VERTICAL.value


def _resolve_admin_lock(team) -> str:
    """
    Resolve admin lock from team config.
    Valid values: TOKO, KELURAHAN, KECAMATAN
    Legacy support: NONE maps to TOKO
    """
    raw = getattr(team, "admin_lock", None)
    if raw is None:
        raw = getattr(team, "lock_level", None)
    s: str = str(raw or "TOKO").strip().upper()
    # Support legacy NONE, map to TOKO
    if s == "NONE":
        s = "TOKO"
    if s in ("KELURAHAN", "KECAMATAN"):
        return s
    return "TOKO"


def _cluster_size_bounds(n_points: int, n_clusters: int, balance_ratio: float) -> tuple[int, int]:
    """
    Compute KMeansConstrained size bounds from balance_ratio.
    Uses symmetric max_ratio = (2 - balance_ratio) so:
    - balance_ratio=0.7 -> max_ratio=1.3 (matches legacy defaults)
    - balance_ratio=1.0 -> perfectly balanced (min=max=avg)
    """
    if n_clusters <= 0:
        return (0, max(0, n_points))
    avg: float = n_points / float(n_clusters)
    min_ratio: float = max(0.5, min(1.0, balance_ratio))
    max_ratio: float = max(1.0, 2.0 - min_ratio)
    size_min: int = max(1, int(avg * min_ratio))
    size_max: int = max(size_min, int(math.ceil(avg * max_ratio)))
    return (size_min, size_max)


def _ensure_output_columns(df_temp: pd.DataFrame) -> pd.DataFrame:
    """
    Ensure output columns exist to prevent KeyError at the end of the engine.
    """
    try:
        defaults = {
            "Sales_Name": "",
            "Hari": "",
            "Visit_Ganjil": False,
            "Visit_Genap": False,
            "Urutan_Ganjil": 0,
            "Urutan_Genap": 0,
        }
        for col, default in defaults.items():
            if col not in df_temp.columns:
                df_temp[col] = default
        return df_temp
    except Exception as e:
        logger.error(f"[ENGINE] Failed to ensure output columns: {e}", exc_info=True)
        return df_temp


def _admin_lock_labels(
    df_pool: pd.DataFrame,
    lock_col: str,
    n_sales: int,
    strategy: str,
    split_dir_value: str,
    depo_lat: float,
    depo_lon: float,
    balance_ratio: float,
) -> np.ndarray:
    """
    Enforce admin lock (super-dot) by grouping stores first, then assigning groups
    to sales clusters without splitting groups.
    """
    from app.core.logger import logger

    try:
        if lock_col not in df_pool.columns:
            logger.warning(f"Admin lock requested but column '{lock_col}' missing; skipping admin lock.")
            return np.zeros(len(df_pool), dtype=int)

        # Normalize key to avoid NaN mapping issues
        key_series: pd.Series = df_pool[lock_col].fillna("UNKNOWN").astype(str)
        work_df: pd.DataFrame = df_pool.copy()
        work_df["_admin_key"] = key_series

        groups = []
        for g_key, g_df in work_df.groupby("_admin_key", dropna=False):
            weight: int = int(len(g_df))
            if weight <= 0:
                continue
            c_lat: float = float(g_df["C_LAT"].mean())
            c_lon: float = float(g_df["C_LONG"].mean())
            groups.append({"key": g_key, "w": weight, "lat": c_lat, "lon": c_lon})

        if not groups:
            return np.zeros(len(df_pool), dtype=int)

        strat: str = (strategy or "").upper()
        # Determine ordering key based on chosen geometric strategy
        if "BLOCKING" in strat:
            if split_dir_value in (SplitDirection.VERTICAL.value, "VERTICAL", "Utara-Selatan", "NORTH_SOUTH"):
                groups.sort(key=lambda x: x["lat"])
            else:
                groups.sort(key=lambda x: x["lon"])
        elif "SECTOR" in strat or "PIZZA" in strat:  # Support legacy PIZZA
            # Sort by angle untuk sector slice pattern
            groups.sort(
                key=lambda x: (
                    calculate_bearing(depo_lat, depo_lon, x["lat"], x["lon"]),
                    haversine_distance(depo_lat, depo_lon, x["lat"], x["lon"]),
                )
            )
        else:
            # NATURAL (fallback): sort by bearing to form stable geographic sectors
            groups.sort(
                key=lambda x: (
                    calculate_bearing(depo_lat, depo_lon, x["lat"], x["lon"]),
                    haversine_distance(depo_lat, depo_lon, x["lat"], x["lon"]),
                )
            )

        total_w: int = int(sum(g["w"] for g in groups))
        target: float = total_w / float(max(1, n_sales))
        min_sz: int = max(1, int(target * balance_ratio))
        max_sz: int = max(min_sz, int(math.ceil(target * (2.0 - balance_ratio))))

        mapping: dict[str, int] = {}
        idx: int = 0
        for cluster_id in range(max(1, n_sales)):
            cur: int = 0
            assigned_any: bool = False
            while idx < len(groups):
                g = groups[idx]
                next_w: int = int(g["w"])
                # leave enough groups for remaining clusters (soft constraint)
                remaining_groups: int = len(groups) - idx
                remaining_clusters: int = max(1, n_sales) - cluster_id
                must_take: bool = remaining_groups <= remaining_clusters

                if (not must_take) and assigned_any and (cur >= min_sz) and (cur + next_w > max_sz):
                    break
                mapping[g["key"]] = cluster_id
                cur += next_w
                assigned_any = True
                idx += 1

                if (not must_take) and (cur >= target) and (cur >= min_sz):
                    break

            # Ensure at least one group per cluster when possible
            if (not assigned_any) and idx < len(groups):
                g = groups[idx]
                mapping[g["key"]] = cluster_id
                idx += 1

        # Map keys to cluster IDs, unmapped keys get 0 (safety fallback)
        mapped: pd.Series = key_series.map(mapping)
        unmapped_count: int = int(mapped.isna().sum())
        if unmapped_count > 0:
            logger.warning(f"Admin lock: {unmapped_count} groups unmapped, assigning to cluster 0")
        labels: np.ndarray = mapped.fillna(0).astype(int).to_numpy()
        return labels
    except Exception as e:
        logger.error(f"Admin lock labeling failed, falling back to no-lock: {e}", exc_info=True)
        return np.zeros(len(df_pool), dtype=int)


def normalize_coords_to_km(coords, scale_factor=KM_PER_DEGREE):
    """Convert lat/long coordinates to approximate kilometers"""
    result = coords.copy()
    result[:,0] *= scale_factor
    result[:,1] *= scale_factor
    return result

def normalize_coords_weighted(coords, lat_weight=1.0, lon_weight=1.0):
    """
    Normalize coordinates with custom weighting for directional clustering.
    Used in BLOCKING strategy to make K-Means split along straight lines.
    """
    lat_range = coords[:,0].max() - coords[:,0].min() or 1
    lon_range = coords[:,1].max() - coords[:,1].min() or 1
    
    result = coords.copy()
    result[:,0] = (result[:,0] - result[:,0].min()) / lat_range * lat_weight
    result[:,1] = (result[:,1] - result[:,1].min()) / lon_range * lon_weight
    return result
def haversine_distance(lat1, lon1, lat2, lon2):
    """Calculate great circle distance between two points on Earth (in km)"""
    R = EARTH_RADIUS_KM
    a = math.sin(math.radians(lat2-lat1)/2)**2 + math.cos(math.radians(lat1)) * math.cos(math.radians(lat2)) * math.sin(math.radians(lon2-lon1)/2)**2
    return R * 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))

def calculate_bearing(lat1, lon1, lat2, lon2):
    """Calculate bearing (direction) from point 1 to point 2 in degrees"""
    dLon = (lon2 - lon1)
    x = math.cos(math.radians(lat2)) * math.sin(math.radians(dLon))
    y = math.cos(math.radians(lat1)) * math.sin(math.radians(lat2)) - math.sin(math.radians(lat1)) * math.cos(math.radians(lat2)) * math.cos(math.radians(dLon))
    brng = np.degrees(np.arctan2(x, y))
    return (brng + BEARING_NORMALIZE) % BEARING_NORMALIZE

def spatial_sort_fallback(coords, n_clusters):
    """
    Spatial Sort Fallback: Membagi data secara geografis dengan sorting dan chunking.
    Digunakan ketika KMeansConstrained gagal untuk memastikan pembagian wilayah tetap rapi.
    
    Args:
        coords: numpy array dengan shape [n, 2], kolom 0 = latitude, kolom 1 = longitude
        n_clusters: jumlah cluster yang diinginkan
    
    Returns:
        labels: numpy array dengan shape [n] berisi label cluster (0..n_clusters-1)
    """
    n_points = len(coords)
    if n_points == 0:
        return np.array([], dtype=int)
    if n_clusters <= 0:
        return np.zeros(n_points, dtype=int)
    if n_clusters >= n_points:
        return np.arange(n_points, dtype=int)
    
    # Hitung variansi untuk menentukan dimensi mana yang lebih dominan
    lat_variance = np.var(coords[:, 0])
    lon_variance = np.var(coords[:, 1])
    
    # Sort berdasarkan dimensi dengan variansi lebih besar
    if lat_variance >= lon_variance:
        # Sort by latitude (vertikal split)
        sort_indices = np.argsort(coords[:, 0])
    else:
        # Sort by longitude (horizontal split)
        sort_indices = np.argsort(coords[:, 1])
    
    # Split menjadi n_clusters chunks yang rata
    sorted_indices = np.array_split(sort_indices, n_clusters)
    
    # Assign label berdasarkan chunk
    labels = np.zeros(n_points, dtype=int)
    for cluster_id, chunk_indices in enumerate(sorted_indices):
        labels[chunk_indices] = cluster_id
    
    return labels

def solve_tsp(df_subset, start_lat, start_long):
    """
    Menghitung rute terpendek (TSP).
    ✅ DISABLED: TSP algorithm disabled untuk future development.
    """
    # ✅ DISABLED: Return empty list immediately
    logger.warning("TSP algorithm is disabled for future development")
    return []
    
    # Original implementation (commented for future reference):
    # if len(df_subset) < 1: return []
    
    # [STABILITAS] Urutkan data berdasarkan Kode Toko agar input selalu sama
    df_run = df_subset.sort_values(by='customer_code').reset_index(drop=True)
    
    depo_df = pd.DataFrame({'latitude': [start_lat], 'longitude': [start_long]})
    coords = pd.concat([depo_df, df_run[['latitude', 'longitude']]], ignore_index=True).values
    
    # Hitung matriks jarak (euclidean distance converted to meters)
    dist_mx = (cdist(coords, coords, metric='euclidean') * KM_PER_DEGREE * METERS_PER_KM).astype(int)
    
    manager = pywrapcp.RoutingIndexManager(len(coords), 1, 0)
    routing = pywrapcp.RoutingModel(manager)
    
    def dist_cb(i, j): return dist_mx[manager.IndexToNode(i)][manager.IndexToNode(j)]
    routing.SetArcCostEvaluatorOfAllVehicles(routing.RegisterTransitCallback(dist_cb))
    
    search = pywrapcp.DefaultRoutingSearchParameters()
    search.first_solution_strategy = routing_enums_pb2.FirstSolutionStrategy.PATH_CHEAPEST_ARC
    search.local_search_metaheuristic = routing_enums_pb2.LocalSearchMetaheuristic.GUIDED_LOCAL_SEARCH
    search.time_limit.seconds = TSP_TIME_LIMIT_SECONDS
    search.log_search = False 
    
    sol = routing.SolveWithParameters(search)
    
    ordered = []
    if sol:
        idx = routing.Start(0); idx = sol.Value(routing.NextVar(idx))
        while not routing.IsEnd(idx):
            node_idx = manager.IndexToNode(idx)
            if node_idx > 0: ordered.append(df_run.iloc[node_idx-1]['customer_code'])
            idx = sol.Value(routing.NextVar(idx))
    return ordered

# --- CORE ROUTING LOGIC ---
def process_sales_team_routes(df_pool, df_master, depo_id, depo_lat, depo_lon, plan_id, team, work_days, target_buffer_percent):
    """
    Process sales team routes with clustering only (NO TSP).
    TSP optimization is available separately via /api/reoptimize-plan endpoint.
    Routes are sorted by latitude (North-South) for database consistency.
    """
    nama_hari = DAY_NAMES
    route_rows = []
    
    # [PERFORMANCE] Create O(1) lookup dictionary for UUID mapping (Critical Fix!)
    # This prevents O(n²) complexity when building route_rows
    code_to_uuid = df_master.set_index('customer_code')['id'].to_dict()
    
    # [STABILITAS] Urutkan df_pool di awal proses agar K-Means selalu menerima input urut
    df_pool = df_pool.sort_values(by='customer_code').reset_index(drop=True)

    n_toko = len(df_pool)
    n_sales = team.personnel
    
    labels = np.zeros(n_toko, dtype=int)
    kel_sorted = [] 
    use_labels = False
    balance_ratio = _resolve_balance_ratio(team)
    split_dir_value = _resolve_split_dir_value(team)
    admin_lock = _resolve_admin_lock(team)
    
    # --- STEP 1: PEMBAGIAN WILAYAH (CLUSTERING) ---
    if n_sales > 1:
        X = None

        # --- Admin Lock FIRST (Super-dot grouping) ---
        if admin_lock not in ("NONE", "TOKO"):  # Support legacy NONE
            lock_col = "kelurahan" if admin_lock == "KELURAHAN" else "kecamatan"
            labels = _admin_lock_labels(
                df_pool=df_pool,
                lock_col=lock_col,
                n_sales=int(n_sales),
                strategy=str(getattr(team, "strategy", "")),
                split_dir_value=split_dir_value,
                depo_lat=float(depo_lat),
                depo_lon=float(depo_lon),
                balance_ratio=float(balance_ratio),
            )
            use_labels = True
        
        # Strategi Natural: Pakai Lat/Long Geografis
        if (not use_labels) and ("NATURAL" in team.strategy): 
            X = normalize_coords_to_km(df_pool[['C_LAT','C_LONG']].values)
            
        # Strategi Blocking: Pembagian Linear dengan Pembobotan Dimensi
        # Tujuan: Membuat K-Means membagi berdasarkan garis lurus (vertikal/horizontal)
        # Implementasi: Normalisasi + pembobotan relatif (100:1)
        #   - Dimensi dominan: *100 (untuk arah pembagian)
        #   - Dimensi sekunder: *1 (diabaikan)
        elif (not use_labels) and ("BLOCKING" in team.strategy): 
            coords = df_pool[['C_LAT','C_LONG']].values
            
            if split_dir_value in (SplitDirection.VERTICAL.value, "VERTICAL", "Utara-Selatan", "NORTH_SOUTH"): 
                # Lat dominan (vertikal split), Long minimal
                X = normalize_coords_weighted(coords, BLOCKING_DOMINANT_WEIGHT, BLOCKING_SECONDARY_WEIGHT)
            else: 
                # Long dominan (horizontal split), Lat minimal
                X = normalize_coords_weighted(coords, BLOCKING_SECONDARY_WEIGHT, BLOCKING_DOMINANT_WEIGHT)
            
        # Strategi SECTOR: Hanya SEQUENTIAL dan ALTERNATING (slice-based)
        # SECTOR murni tidak lagi didukung, gunakan SECTOR SEQUENTIAL atau SECTOR ALTERNATING
        elif (not use_labels) and (("SECTOR" in team.strategy) or ("PIZZA" in team.strategy)):  # Support legacy PIZZA
            # SECTOR SEQUENTIAL/ALTERNATING akan di-handle di logika assignment (deterministik)
            # Tidak perlu clustering di sini
            pass

        if X is not None:
            try: 
                # [STABILITAS] random_state fixed memastikan start cluster selalu sama
                size_min, size_max = _cluster_size_bounds(n_toko, n_sales, balance_ratio)
                labels = KMeansConstrained(
                    n_clusters=n_sales, 
                    size_min=size_min, 
                    size_max=size_max, 
                    random_state=KMEANS_RANDOM_STATE
                ).fit_predict(X)
                use_labels = True
            except Exception as e:
                # Fallback to spatial sort if clustering fails
                from app.core.logger import logger
                logger.warning(f"K-Means clustering failed for sales assignment, using spatial sort fallback: {e}")
                labels = spatial_sort_fallback(df_pool[['C_LAT','C_LONG']].values, n_sales)
                use_labels = True

        # Strategi SECTOR: Sortir Berdasarkan Sudut
        if "SECTOR" in team.strategy or "PIZZA" in team.strategy:  # Support legacy PIZZA
            sort_col = df_pool.columns[df_pool.columns.isin(['kecamatan', 'kelurahan'])].tolist()
            sort_col = sort_col[0] if sort_col else 'customer_code' 
            # [STABILITAS] Sortir dulu by code agar jika sudut sama, urutannya tetap
            kel_sorted = df_pool.sort_values(by=['C_ANG', 'customer_code']).drop_duplicates(sort_col)[sort_col].values

    df_temp = df_pool.copy() 
    df_temp = _ensure_output_columns(df_temp)
    
    # --- STEP 2: LOOP PER SALES ---
    for i in range(n_sales):
        base_name = team.flags[0] if team.flags else DEFAULT_SALES_NAME
        s_name = f"{depo_id}-{base_name}-{i+1:02d}"
        s_ids = []
        
        # Logika Assignment ID ke Sales
        if n_sales > 1:
            if "SECTOR" in team.strategy or "PIZZA" in team.strategy:  # Support legacy PIZZA
                filter_col = df_pool.columns[df_pool.columns.isin(['kecamatan', 'kelurahan'])].tolist()
                filter_col = filter_col[0] if filter_col else 'customer_code' 
                my_kels = []
                if "SEQUENTIAL" in team.strategy or "WIPER" in team.strategy:  # Support legacy WIPER
                    chunks = np.array_split(kel_sorted, n_sales)
                    my_kels = chunks[i] if i < len(chunks) else []
                elif "ALTERNATING" in team.strategy or "BELANG" in team.strategy:  # Support legacy BELANG
                    my_kels = kel_sorted[i::n_sales]
                s_ids = df_pool[df_pool[filter_col].isin(my_kels)]['customer_code'].tolist()
            elif use_labels:
                if len(labels) == len(df_pool): s_ids = df_pool.iloc[labels==i]['customer_code'].tolist()
                else: s_ids = df_pool['customer_code'].tolist()
            else: s_ids = df_pool['customer_code'].tolist()
        else: 
            s_ids = df_pool['customer_code'].tolist()
        
        if not s_ids: continue
        
        # Tandai Sales Name di DataFrame Temporary
        df_temp.loc[df_temp['customer_code'].isin(s_ids), 'Sales_Name'] = s_name 
        
        # Ambil data khusus sales ini untuk dibagi hari
        data_s = df_temp[df_temp['customer_code'].isin(s_ids)].copy()
        
        # [STABILITAS] Urutkan lagi sebelum K-Means Hari
        data_s = data_s.sort_values(by='customer_code')
        
        avg = len(data_s)/work_days
        h_min = max(1, int(avg*(1-target_buffer_percent/100)))
        h_max = int(math.ceil(avg*(1+target_buffer_percent/100)))

        # --- STEP 3: BAGI HARI (K-MEANS LAGI) ---
        try:
            Xh = normalize_coords_to_km(data_s[['C_LAT','C_LONG']].values)
            d_lbl = KMeansConstrained(
                n_clusters=work_days, 
                size_min=h_min, 
                size_max=h_max, 
                random_state=KMEANS_RANDOM_STATE  # Kunci Random State untuk konsistensi
            ).fit_predict(Xh)
        except Exception as e:
            # Fallback to spatial sort if clustering fails
            from app.core.logger import logger
            logger.warning(f"K-Means clustering failed for day assignment, using spatial sort fallback: {e}")
            d_lbl = spatial_sort_fallback(data_s[['C_LAT','C_LONG']].values, work_days)
        
        tmp = data_s.copy(); tmp['d'] = d_lbl
        # Urutkan hari berdasarkan sudut rata-rata agar rute hariannya berputar rapi
        day_ord = tmp.groupby('d')['C_ANG'].mean().sort_values().index
        map_d = {o: n for n, o in enumerate(day_ord)}

        for idx_val, d_val in zip(data_s.index, d_lbl):
            sid = data_s.at[idx_val, 'customer_code']
            # Map day label to day name with safe fallback
            day_idx: int = int(d_val)
            mapped_day: int = map_d.get(day_idx, 0)
            h_str: str = nama_hari.get(mapped_day, nama_hari.get(0, "Senin"))
            df_temp.loc[df_temp['customer_code'] == sid, 'Hari'] = h_str
            # Default Visit Cycle
            if 'M1' in team.cycle: df_temp.loc[df_temp['customer_code'] == sid, ['Visit_Ganjil', 'Visit_Genap']] = True
            else: df_temp.loc[df_temp['customer_code'] == sid, 'Visit_Ganjil'] = True

        # Logika M2 (Bi-Weekly)
        if 'M2' in team.cycle:
            for h_str in nama_hari.values():
                mask_h = (df_temp['customer_code'].isin(s_ids)) & (df_temp['Hari'] == h_str)
                d_h = df_temp[mask_h]
                if len(d_h) >= 2:
                    try:
                        # Pecah 2 sub-cluster untuk Ganjil vs Genap
                        p_lbl = KMeansConstrained(
                            n_clusters=2, 
                            size_min=int(len(d_h) * DAY_CLUSTER_MIN_RATIO), 
                            size_max=int(len(d_h) * DAY_CLUSTER_MAX_RATIO), 
                            random_state=KMEANS_RANDOM_STATE
                        ).fit_predict(d_h[['latitude', 'longitude']].values)
                        
                        m1 = d_h.iloc[p_lbl==0]['customer_code']
                        m2 = d_h.iloc[p_lbl==1]['customer_code']
                        
                        df_temp.loc[df_temp['customer_code'].isin(m1), ['Visit_Ganjil', 'Visit_Genap']] = [True, False]
                        df_temp.loc[df_temp['customer_code'].isin(m2), ['Visit_Ganjil', 'Visit_Genap']] = [False, True]
                    except Exception as e:
                        # Fallback to spatial sort if clustering fails
                        from app.core.logger import logger
                        logger.warning(f"Bi-weekly clustering failed for {h_str}, using spatial sort fallback: {e}")
                        p_lbl = spatial_sort_fallback(d_h[['latitude', 'longitude']].values, 2)
                        
                        m1 = d_h.iloc[p_lbl==0]['customer_code']
                        m2 = d_h.iloc[p_lbl==1]['customer_code']
                        
                        df_temp.loc[df_temp['customer_code'].isin(m1), ['Visit_Ganjil', 'Visit_Genap']] = [True, False]
                        df_temp.loc[df_temp['customer_code'].isin(m2), ['Visit_Ganjil', 'Visit_Genap']] = [False, True]
        
        # --- STEP 4: URUTKAN KUNJUNGAN (SORTING GEOGRAFIS, BUKAN TSP) ---
        # Note: TSP tidak dijalankan saat create_plan. Hanya sorting geografis untuk konsistensi database.
        # TSP optimization tersedia via endpoint /api/reoptimize-plan terpisah.
        phases = []
        if 'M1' in team.cycle: phases = [('M1_Combined', True, True)] 
        else: phases = [('Visit_Ganjil', True, False), ('Visit_Genap', False, True)]

        for p_name, is_ganjil, is_genap in phases:
            for h_str in nama_hari.values():
                # Filter subset toko
                if 'M1' in team.cycle: 
                    sub = df_temp[(df_temp['customer_code'].isin(s_ids)) & (df_temp['Hari'] == h_str)]
                else: 
                    col = 'Visit_Ganjil' if is_ganjil else 'Visit_Genap'
                    sub = df_temp[(df_temp['customer_code'].isin(s_ids)) & (df_temp['Hari'] == h_str) & (df_temp[col] == True)]

                if len(sub) > 0:
                    # SELALU gunakan sorting geografis (North to South berdasarkan latitude)
                    # Ini memastikan data rapi di database tanpa perlu TSP yang berat
                    sub_sorted = sub.sort_values(by='latitude', ascending=False)
                    ordered = sub_sorted['customer_code'].tolist()
                    order_map = {uid: no for no, uid in enumerate(ordered, 1)}
                    mask_order = df_temp['customer_code'].isin(ordered)
                    if is_ganjil:
                        df_temp.loc[mask_order, 'Urutan_Ganjil'] = (
                            df_temp.loc[mask_order, 'customer_code'].map(order_map).fillna(0).astype(int)
                        )
                    if is_genap:
                        df_temp.loc[mask_order, 'Urutan_Genap'] = (
                            df_temp.loc[mask_order, 'customer_code'].map(order_map).fillna(0).astype(int)
                        )
                    
                    # Assign visit_order secara sequential (1, 2, 3, ...)
                    for no, uid in enumerate(ordered, 1):
                        # [PERFORMANCE FIX] O(1) dictionary lookup instead of O(n) DataFrame query
                        s_uuid = code_to_uuid[uid]
                        route_rows.append({
                            "plan_id": str(plan_id), "store_id": str(s_uuid),
                            "sales_person_name": s_name, "day_of_week": h_str, "visit_cycle": team.cycle,
                            "visit_ganjil": is_ganjil, "visit_genap": is_genap, "visit_order": no
                        })

    return route_rows, df_temp[['customer_code', 'Sales_Name', 'Hari', 'Visit_Ganjil', 'Visit_Genap', 'Urutan_Ganjil', 'Urutan_Genap']].copy()