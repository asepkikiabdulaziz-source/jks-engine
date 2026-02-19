"""
OSRM Client - Distance matrix & routing untuk strategi ROAD.
Menggunakan OSRM Table API untuk jarak jalan raya.
"""

from typing import List, Optional, Tuple

import httpx
from app.core.config import settings
from app.core.logger import logger

OSRM_PUBLIC = "https://router.project-osrm.org"
OSRM_TABLE_MAX_COORDS = 100  # Batas public OSRM
REQUEST_DELAY_SEC = 1.0  # Throttle untuk public OSRM


def _get_base() -> str:
    return getattr(settings, "osrm_routing_url", None) or OSRM_PUBLIC


def _coords_str(lat_lons: List[Tuple[float, float]]) -> str:
    """Format [[lat,lon],...] -> lon1,lat1;lon2,lat2;..."""
    return ";".join(f"{lon},{lat}" for lat, lon in lat_lons)


def fetch_distance_matrix(
    lat_lons: List[Tuple[float, float]],
    sources: Optional[List[int]] = None,
    destinations: Optional[List[int]] = None,
) -> Optional[List[List[float]]]:
    """
    OSRM Table API. Mengembalikan matrix jarak (meter).
    lat_lons: [(lat, lon), ...] - depo di index 0, lalu toko.
    sources/destinations: index (default semua).
    """
    if len(lat_lons) < 2:
        return None
    if len(lat_lons) > OSRM_TABLE_MAX_COORDS:
        logger.warning(f"[OSRM] Too many coordinates ({len(lat_lons)}), max {OSRM_TABLE_MAX_COORDS}")
        return None
    base = _get_base()
    coords = _coords_str(lat_lons)
    url = f"{base}/table/v1/driving/{coords}?annotations=distance"
    if sources is not None:
        url += f"&sources={';'.join(map(str, sources))}"
    if destinations is not None:
        url += f"&destinations={';'.join(map(str, destinations))}"
    try:
        import time
        with httpx.Client(timeout=30.0) as client:
            resp = client.get(url)
            time.sleep(REQUEST_DELAY_SEC)
            if resp.status_code != 200:
                logger.warning(f"[OSRM] Table API returned {resp.status_code}")
                return None
            data = resp.json()
            if data.get("code") != "Ok" or "distances" not in data:
                return None
            return data["distances"]
    except Exception as e:
        logger.warning(f"[OSRM] Table fetch failed: {e}")
        return None


def fetch_depo_to_stores_distances(
    depo_lat: float,
    depo_lon: float,
    store_coords: List[Tuple[float, float]],
    batch_size: int = 50,
) -> Optional[List[float]]:
    """
    Jarak jalan (meter) dari depo ke tiap toko.
    store_coords: [(lat, lon), ...]
    Returns: [d0, d1, ...] atau None jika gagal.
    """
    if not store_coords:
        return []
    all_distances: List[float] = []
    for i in range(0, len(store_coords), batch_size):
        batch = store_coords[i : i + batch_size]
        lat_lons = [(depo_lat, depo_lon)] + batch
        if len(lat_lons) > OSRM_TABLE_MAX_COORDS:
            batch = batch[: OSRM_TABLE_MAX_COORDS - 1]
            lat_lons = [(depo_lat, depo_lon)] + batch
        matrix = fetch_distance_matrix(lat_lons, sources=[0], destinations=list(range(1, len(lat_lons))))
        if matrix is None or not matrix:
            return None
        row0 = matrix[0]
        for j, d in enumerate(row0):
            all_distances.append(float(d) if d is not None else 1e9)
        if i + batch_size < len(store_coords) and batch_size > 0:
            import time

            time.sleep(REQUEST_DELAY_SEC)
    if len(all_distances) != len(store_coords):
        logger.warning(f"[OSRM] Distance count mismatch: got {len(all_distances)}, expected {len(store_coords)}")
        return None
    return all_distances


def fetch_full_matrix_for_tsp(
    depo_lat: float,
    depo_lon: float,
    store_coords: List[Tuple[float, float]],
) -> Optional[List[List[float]]]:
    """
    Full distance matrix untuk TSP: depo + stores.
    Matrix[i][j] = jarak (meter) dari node i ke j.
    Node 0 = depo, node 1..n = stores.
    """
    if not store_coords or len(store_coords) + 1 > OSRM_TABLE_MAX_COORDS:
        return None
    lat_lons = [(depo_lat, depo_lon)] + store_coords
    return fetch_distance_matrix(lat_lons)
