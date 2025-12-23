"""
Boundary Services Router
Handles boundary and gap map endpoints for map visualization
"""
from fastapi import APIRouter, HTTPException, Depends
from typing import Optional, List, Dict, Any
from app.auth import get_current_user, check_permission
from app.core.config import settings
from app.core.logger import logger
from app.core.supabase_singleton import supabase

# Initialize router
router = APIRouter(prefix="/api", tags=["Boundary Services"])

# Supabase client (process-wide singleton)


@router.get("/get-boundaries")
def get_boundaries(depo_id: str, level: str = "kelurahan", current_user = Depends(get_current_user)):
    """
    Get boundary polygons for visualization on map.
    Returns GeoJSON FeatureCollection of unique boundaries for stores in this depot.
    UPDATED: Uses get_boundaries_precise for PRECISE filtering (kota + kecamatan + kelurahan).

    Args:
        depo_id: Depot ID
        level: 'kelurahan' (NAME_4) or 'kecamatan' (NAME_3)
    """
    if not check_permission(current_user, "map.view"):
        raise HTTPException(403, "Permission denied. Required: map.view")
    try:
        logger.info(f"Getting boundaries for depo_id={depo_id}, level={level}")

        # Step 1: Get kota, kecamatan, AND kelurahan from stores
        # PRECISE: Need all 3 for unique matching
        # Fetch all records using pagination (Supabase default limit is 1000)
        # IMPORTANT: Create new query object in each iteration to avoid state reuse issues
        all_stores_data: List[Dict[str, Any]] = []
        page_size = 1000
        start = 0
        
        while True:
            # Create new query object in each iteration
            stores_res = supabase.table("master_stores").select("kota, kecamatan, kelurahan").eq("depo_id", depo_id).range(start, start + page_size - 1).execute()
            if not stores_res.data or len(stores_res.data) == 0:
                break
            all_stores_data.extend(stores_res.data)
            if len(stores_res.data) < page_size:
                break
            start += page_size
        
        # Create stores_res object with all_stores_data
        class StoresResult:
            def __init__(self, data):
                self.data = data
        stores_res = StoresResult(all_stores_data)

        if not stores_res.data:
            logger.warning(f"No stores found for depo_id={depo_id}")
            return {"type": "FeatureCollection", "features": []}

        # Extract unique combinations (VALID from master_stores)
        if level == "kecamatan":
            # For kecamatan level: extract (kota, kecamatan) pairs
            unique_pairs = set()
            for s in stores_res.data:
                kota = (s.get('kota') or '').strip().upper()
                kec = (s.get('kecamatan') or '').strip().upper()
                if kota and kec:
                    unique_pairs.add(f"{kota}|{kec}")

            combinations = list(unique_pairs)

        else:  # kelurahan level
            # Extract unique (kota, kecamatan, kelurahan) triplets as strings
            unique_triplets = set()
            for s in stores_res.data:
                kota = (s.get('kota') or '').strip().upper()
                kec = (s.get('kecamatan') or '').strip().upper()
                kel = (s.get('kelurahan') or '').strip().upper()
                if kota and kec and kel:
                    unique_triplets.add(f"{kota}|{kec}|{kel}")

            combinations = list(unique_triplets)

        if not combinations:
            logger.warning(f"No valid area combinations found for depo_id={depo_id}")
            return {"type": "FeatureCollection", "features": []}

        logger.info(f"Found {len(combinations)} unique combinations for boundaries")
        logger.debug(f"Sample combination: {combinations[0] if combinations else 'none'}")

        # Step 2: Call function with VALID combinations
        try:
            result = supabase.rpc('get_boundaries_by_combinations', {
                'p_combinations': combinations
            }).execute()

            if result.data and result.data.get('features'):
                feature_count = len(result.data.get('features', []))
                logger.info(f"Boundaries loaded successfully: {feature_count} features")
                return result.data
            else:
                logger.warning("RPC returned empty features for boundaries")
                return {"type": "FeatureCollection", "features": []}

        except Exception as rpc_error:
            logger.error(f"RPC function get_boundaries_by_combinations failed: {rpc_error}", exc_info=True)
            return {"type": "FeatureCollection", "features": []}

    except Exception as e:
        logger.error(f"Failed to get boundaries: {e}", exc_info=True)
        raise HTTPException(500, f"Failed to get boundaries: {str(e)}")


@router.get("/get-gap-map")
def get_gap_map(depo_id: str, current_user = Depends(get_current_user)):
    """
    Get complete kecamatan polygons for gap analysis.
    Returns ALL kelurahan in kecamatan where this depot has stores,
    including kelurahan WITHOUT stores (to show gaps).

    UPDATED: Uses get_gap_map_precise for PRECISE filtering (kota + kecamatan).

    Args:
        depo_id: Depot ID
    """
    if not check_permission(current_user, "map.view"):
        raise HTTPException(403, "Permission denied. Required: map.view")
    try:
        logger.info(f"Getting gap map for depo_id={depo_id}")

        # Step 1: Get unique (kota, kecamatan) pairs from master_stores
        # Fetch all records using pagination (Supabase default limit is 1000)
        # IMPORTANT: Create new query object in each iteration to avoid state reuse issues
        all_stores_data: List[Dict[str, Any]] = []
        page_size = 1000
        start = 0
        
        while True:
            # Create new query object in each iteration
            stores_res = supabase.table("master_stores").select("kota, kecamatan").eq("depo_id", depo_id).range(start, start + page_size - 1).execute()
            if not stores_res.data or len(stores_res.data) == 0:
                break
            all_stores_data.extend(stores_res.data)
            if len(stores_res.data) < page_size:
                break
            start += page_size
        
        # Create stores_res object with all_stores_data
        class StoresResult:
            def __init__(self, data):
                self.data = data
        stores_res = StoresResult(all_stores_data)

        if not stores_res.data:
            logger.warning(f"No stores found for gap map, depo_id={depo_id}")
            return {"type": "FeatureCollection", "features": []}

        # Extract unique (kota, kecamatan) pairs as strings
        kecamatan_combinations = set()
        for s in stores_res.data:
            kota = (s.get('kota') or '').strip().upper()
            kec = (s.get('kecamatan') or '').strip().upper()
            if kota and kec:
                kecamatan_combinations.add(f"{kota}|{kec}")

        if not kecamatan_combinations:
            logger.warning(f"No valid kecamatan combinations found for gap map, depo_id={depo_id}")
            return {"type": "FeatureCollection", "features": []}

        combinations = list(kecamatan_combinations)

        logger.info(f"Found {len(combinations)} unique kecamatan combinations for gap map")
        logger.debug(f"Sample combination: {combinations[0] if combinations else 'none'}")

        # ✅ DISABLED: Gap Map feature disabled untuk future development
        # Fitur ini sering timeout untuk area besar atau banyak toko
        # TODO: Optimize RPC function dan implement batch processing yang lebih robust
        raise HTTPException(
            status_code=503,
            detail="Fitur Gap Map sedang dalam tahap pengembangan. Fitur ini akan tersedia di versi berikutnya setelah optimasi performa."
        )
        
        # Original implementation (commented for future reference):
        # try:
        #     result = supabase.rpc('get_gap_map_by_combinations', {
        #         'p_kecamatan_combinations': combinations
        #     }).execute()
        #
        #     if result.data and result.data.get('features'):
        #         feature_count = len(result.data.get('features', []))
        #         logger.info(f"Gap map loaded successfully: {feature_count} kelurahan")
        #         return result.data
        #     else:
        #         logger.warning("RPC returned empty features for gap map")
        #         return {"type": "FeatureCollection", "features": []}
        #
        # except Exception as rpc_error:
        #     logger.error(f"RPC function get_gap_map_by_combinations failed: {rpc_error}", exc_info=True)
        #     return {"type": "FeatureCollection", "features": []}

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to get gap map: {e}", exc_info=True)
        raise HTTPException(500, f"Failed to get gap map: {str(e)}")
