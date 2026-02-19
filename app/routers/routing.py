"""
Routing Router - Road geometry proxy untuk OSRM.
Menghindari CORS dan memungkinkan konfigurasi OSRM URL via env.
"""

from fastapi import APIRouter, Depends, Query
from app.auth import get_current_user
from app.core.config import settings
from app.core.logger import logger
import httpx

router = APIRouter(prefix="/api", tags=["Routing"])

OSRM_PUBLIC = "https://router.project-osrm.org"


def get_osrm_base() -> str:
    return getattr(settings, "osrm_routing_url", None) or OSRM_PUBLIC


@router.get("/routing/road-route")
async def get_road_route(
    coords: str = Query(..., description="Koordinat lon,lat;lon,lat;... (min 2 waypoint)"),
    current_user=Depends(get_current_user),
):
    """
    Proxy ke OSRM Route API. Mengembalikan geometry jalan raya dalam format [lat,lon][].
    """
    parts = [p.strip() for p in coords.split(";") if p.strip()]
    if len(parts) < 2:
        return {"coordinates": None, "error": "Minimal 2 waypoint"}
    base = get_osrm_base()
    url = f"{base}/route/v1/driving/{coords}?overview=full&geometries=geojson&steps=false"
    try:
        async with httpx.AsyncClient(timeout=15.0) as client:
            resp = await client.get(url)
            if resp.status_code != 200:
                logger.warning(f"[ROUTING] OSRM returned {resp.status_code}")
                return {"coordinates": None, "error": f"OSRM returned {resp.status_code}"}
            data = resp.json()
            if data.get("code") != "Ok" or not data.get("routes"):
                return {"coordinates": None, "error": data.get("message", "No route")}
            coords_geojson = data["routes"][0]["geometry"]["coordinates"]
            coordinates = [[lat, lon] for lon, lat in coords_geojson]
            return {"coordinates": coordinates}
    except Exception as e:
        logger.warning(f"[ROUTING] OSRM fetch failed: {e}")
        return {"coordinates": None, "error": str(e)}
