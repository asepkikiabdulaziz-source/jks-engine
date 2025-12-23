"""
Data Router
Handles all master data endpoints (depots, stores, metadata, uploads)
"""
from fastapi import APIRouter, HTTPException, Depends, Request, UploadFile, File, Query
from typing import Optional, Dict, List, Any
import pandas as pd
import io
import threading
from datetime import datetime, timedelta

from app.auth import get_current_user, check_permission
from app.core.config import settings
from app.core.logger import logger
from app.core.supabase_singleton import supabase
from app.core.rate_limit import limiter

# Initialize router
router = APIRouter(prefix="/api", tags=["Data Management"])

# Supabase client (process-wide singleton)

# ========================================
# STAGING STORAGE (In-Memory)
# ========================================
# Thread-safe staging storage untuk upload preview
_staging_storage: Dict[str, Dict[str, Any]] = {}
_staging_lock = threading.Lock()
STAGING_TTL_HOURS = 2  # Staging data expired setelah 2 jam


# ========================================
# DEPOT ENDPOINTS
# ========================================

@router.get("/depots")
@limiter.limit(f"{settings.rate_limit_per_minute}/minute")
def get_depots(request: Request, current_user = Depends(get_current_user)):
    """
    Get list of depots with region information.
    Returns depots with region_id, region_name, branch_id, and coordinates.
    
    OPTIMIZED: Uses Supabase foreign key joins in single query instead of manual Python-side joining.
    """
    if not check_permission(current_user, "data.view"):
        raise HTTPException(403, "Permission denied. Required: data.view")
    try:
        # Single optimized query using Supabase foreign key select syntax
        # Fetches depos -> branches -> regions in ONE database call
        depos_res = supabase.table("master_depos").select(
            "depo_id, depo_name, branch_id, lat, lon, master_branches(branch_id, region_id, master_regions(region_id, region_name))"
        ).eq("is_active", True).execute()
        
        if not depos_res.data:
            logger.warning("No depos found in master_depos table")
            return []
        
        # Transform response to match original output format
        # Since foreign keys are nested, we flatten them for frontend compatibility
        depos = []
        for depo in depos_res.data:
            branch_id = depo.get('branch_id')
            
            # Skip depo jika tidak ada branch_id
            if not branch_id:
                logger.warning(f"Depo {depo.get('depo_id')} tidak memiliki branch_id, skipping...")
                continue
            
            # Extract nested branch and region data from foreign key join
            branch_data = depo.get('master_branches')
            if not branch_data:
                logger.warning(f"Depo {depo.get('depo_id')} tidak memiliki branch data, skipping...")
                continue
            
            # Handle case where branch_data might be a list (Supabase FK behavior)
            if isinstance(branch_data, list):
                branch_data = branch_data[0] if branch_data else None
            
            if not branch_data:
                logger.warning(f"Depo {depo.get('depo_id')} memiliki empty branch data, skipping...")
                continue
            
            region_id = branch_data.get('region_id')
            region_data = branch_data.get('master_regions')
            
            # Handle case where region_data might be a list
            if isinstance(region_data, list):
                region_data = region_data[0] if region_data else None
            
            region_name = region_data.get('region_name') if region_data else None
            
            if not region_name and region_id:
                logger.warning(f"Depo {depo.get('depo_id')} memiliki region_id {region_id} yang tidak ditemukan di master_regions, skipping...")
                continue
            
            depos.append({
                "depo_id": depo.get('depo_id'),
                "depo_name": depo.get('depo_name'),
                "region_id": region_id,
                "region_name": region_name,
                "branch_id": branch_id,
                "lat": depo.get('lat'),
                "lon": depo.get('lon')
            })
        
        # Sort by region_name then depo_name
        return sorted(depos, key=lambda x: (
            x.get('region_name') if x.get('region_name') else "",
            x.get('depo_name') if x.get('depo_name') else ""
        ))
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"get_depots failed: {str(e)}", exc_info=True)
        # Let global exception handler format the response consistently
        raise HTTPException(status_code=500, detail="Failed to retrieve depot data")


@router.get("/stores")
@limiter.limit(f"{settings.rate_limit_per_minute}/minute")
def get_stores(request: Request, depo_id: Optional[str] = None, limit: int = 20, offset: int = 0, current_user = Depends(get_current_user)):
    """
    Get list of stores/customers with pagination.
    If depo_id is provided, filters stores by that depo.
    Returns stores with id, name, depo, city, kecamatan, and address.
    Supports limit (default 20) and offset for pagination.
    """
    if not check_permission(current_user, "data.view"):
        raise HTTPException(403, "Permission denied. Required: data.view")
    
    try:
        # Validate pagination params
        # Keep limit reasonable for pagination (max 100)
        limit = max(1, min(limit, 100))  # Between 1 and 100
        offset = max(0, offset)
        # PERFORMANCE NOTE:
        # Avoid COUNT(*) for large tables. Instead fetch (limit + 1) to determine has_more.
        fetch_limit: int = min(limit + 1, 101)  # keep within a safe upper bound
        
        # Build query for paginated data
        query = supabase.table("master_stores").select(
            "customer_code, customer_name, kota, kecamatan, kelurahan, div_sls, longitude, latitude"
        )
        
        # Filter by depo_id if provided
        if depo_id:
            query = query.eq("depo_id", depo_id)
        
        # Apply pagination and ordering
        # NOTE: ordering by customer_name can be slow without a supporting index.
        # Use customer_code (typically indexed/unique) to keep query fast and stable.
        stores_res = query.order("customer_code").range(offset, offset + fetch_limit - 1).execute()
        
        if not stores_res.data:
            logger.info(f"No stores found{' for depo ' + depo_id if depo_id else ''} (offset={offset}, limit={limit})")
            return {
                "status": "success", 
                "stores": [],
                "pagination": {
                    "limit": limit,
                    "offset": offset,
                    "page": (offset // limit) + 1 if limit > 0 else 1,
                    "has_more": False
                }
            }
        
        # Format response
        raw_rows = stores_res.data or []
        has_more: bool = len(raw_rows) > limit
        page_rows = raw_rows[:limit]
        
        stores = []
        for store in page_rows:
            stores.append({
                "customer_code": store.get('customer_code'),
                "store_name": store.get('customer_name'),
                "city": store.get('kota'),
                "kecamatan": store.get('kecamatan'),
                "kelurahan": store.get('kelurahan'),
                "div_sls": store.get('div_sls'),
                "longitude": store.get('longitude'),
                "latitude": store.get('latitude')
            })
        
        return {
            "status": "success",
            "stores": stores,
            "pagination": {
                "limit": limit,
                "offset": offset,
                "page": (offset // limit) + 1 if limit > 0 else 1,
                "has_more": has_more
            }
        }
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"get_stores failed: {str(e)}", exc_info=True)
        raise HTTPException(
            status_code=500,
            detail="Failed to retrieve depot data. Please check database connection."
        )


@router.get("/stores/summary")
@limiter.limit(f"{settings.rate_limit_per_minute}/minute")
def get_stores_summary(request: Request, depo_id: Optional[str] = None, current_user = Depends(get_current_user)):
    """
    Get aggregated summary of stores using database function.
    Lebih efisien karena aggregation dilakukan di database, tidak perlu fetch semua rows.
    Returns:
    - Total stores, cities, kecamatan, kelurahan counts
    - Breakdown by div_sls
    - Aggregation by city/kecamatan with kelurahan count and div_sls distribution
    """
    if not check_permission(current_user, "data.view"):
        raise HTTPException(403, "Permission denied. Required: data.view")
    
    try:
        # Call database function untuk mendapatkan summary (lebih efisien, tidak terbatas 1000 rows)
        logger.info(f"Calling get_stores_summary function for depo_id={depo_id}")
        result = supabase.rpc('get_stores_summary', {
            'p_depo_id': depo_id
        }).execute()
        
        if not result.data or len(result.data) == 0:
            logger.warning("get_stores_summary returned no data")
            return {
                "status": "success",
                "summary": {
                    "total_stores": 0,
                    "total_cities": 0,
                    "total_kecamatan": 0,
                    "total_kelurahan": 0,
                    "div_sls_breakdown": {},
                    "location_breakdown": []
                }
            }
        
        summary_row = result.data[0]
        
        # Parse JSONB fields
        div_sls_breakdown = summary_row.get('div_sls_breakdown') or {}
        location_breakdown_raw = summary_row.get('location_breakdown') or []
        
        # Convert location_breakdown from JSONB to list of dicts
        location_breakdown = []
        if isinstance(location_breakdown_raw, list):
            for loc in location_breakdown_raw:
                if isinstance(loc, dict):
                    location_breakdown.append({
                        'city': loc.get('city', '-'),
                        'kecamatan': loc.get('kecamatan', '-'),
                        'kelurahan_count': loc.get('kelurahan_count', 0),
                        'div_sls_counts': loc.get('div_sls_counts', {}),
                        'total': loc.get('total', 0)
                    })
        
        return {
            "status": "success",
            "summary": {
                "total_stores": summary_row.get('total_stores', 0),
                "total_cities": summary_row.get('total_cities', 0),
                "total_kecamatan": summary_row.get('total_kecamatan', 0),
                "total_kelurahan": summary_row.get('total_kelurahan', 0),
                "div_sls_breakdown": div_sls_breakdown,
                "location_breakdown": location_breakdown
            }
        }
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"get_stores_summary failed: {str(e)}", exc_info=True)
        raise HTTPException(
            status_code=500,
            detail="Failed to retrieve store summary. Database query error."
        )


@router.get("/divisions/summary")
@limiter.limit(f"{settings.rate_limit_per_minute}/minute")
def get_divisions_summary(request: Request, depo_id: Optional[str] = None, plan_id: Optional[str] = None, current_user = Depends(get_current_user)):
    """
    Aggregated per-division summary for the top-of-page dashboard.
    
    If plan_id is provided, calculates summary from view_plan_details (stores in the plan).
    Otherwise, calculates from master_stores (all stores in depo).

    Returns array of objects:
    - division: div_sls name
    - stores_count: number of stores in this division (filtered by depo/plan when provided)
    - cities_count: distinct cities count where this division has stores
    - kecamatan_count: distinct city+kecamatan combos count for this division
    - kelurahan_count: distinct city+kecamatan+kelurahan combos count for this division
    - sales_count: number of active assigned salesmen for this division (filtered by depo when provided)
    """
    if not check_permission(current_user, "data.view"):
        raise HTTPException(403, "Permission denied. Required: data.view")

    try:
        # --- STORES AGGREGATION ---
        # If plan_id is provided, query from view_plan_details (plan-specific data)
        # Otherwise, query from master_stores (all stores in depo)
        all_stores_data: List[Dict[str, Any]] = []
        
        if plan_id:
            # Query from view_plan_details (plan-specific stores)
            # Use cursor-based pagination for reliability
            page_size = 1000
            last_customer_code = None
            
            while True:
                # Create new query object in each iteration
                query = supabase.table("view_plan_details").select(
                    "customer_code, kecamatan, kelurahan, div_sls"
                ).eq("plan_id", plan_id).order("customer_code")
                
                # Use cursor-based pagination
                if last_customer_code:
                    query = query.gt("customer_code", last_customer_code)
                
                res = query.limit(page_size).execute()
                
                if not res.data or len(res.data) == 0:
                    break
                
                all_stores_data.extend(res.data)
                
                if len(res.data) < page_size:
                    break
                
                last_customer_code = res.data[-1].get("customer_code")
                
                if len(all_stores_data) > 100000:  # Safety limit
                    logger.warning(f"Pagination safety limit reached at {len(all_stores_data)} records for plan {plan_id}")
                    break
            
            # Get unique stores (by customer_code) to avoid counting duplicates from multiple days
            unique_stores = {}
            for row in all_stores_data:
                customer_code = row.get("customer_code")
                if customer_code and customer_code not in unique_stores:
                    unique_stores[customer_code] = row
            
            # Get kota from master_stores for unique customer_codes
            if unique_stores:
                customer_codes = list(unique_stores.keys())
                # Fetch kota in batches (Supabase has limit on IN clause)
                kota_map = {}
                batch_size = 500
                for i in range(0, len(customer_codes), batch_size):
                    batch = customer_codes[i:i + batch_size]
                    try:
                        ms_query = supabase.table("master_stores").select("customer_code, kota").in_("customer_code", batch)
                        ms_res = ms_query.execute()
                        if ms_res.data:
                            for ms_row in ms_res.data:
                                kota_map[ms_row.get("customer_code")] = ms_row.get("kota")
                    except Exception as e:
                        logger.warning(f"Failed to fetch kota for customer_codes batch: {e}")
                
                # Merge kota into unique_stores
                for customer_code, store_data in unique_stores.items():
                    store_data["kota"] = kota_map.get(customer_code)
            
            all_stores_data = list(unique_stores.values())
        else:
            # Query from master_stores (all stores in depo)
            # Fetch all records using pagination (Supabase default limit is 1000)
            # IMPORTANT: Create new query object in each iteration to avoid state reuse issues
            page_size = 1000
            start = 0
            
            while True:
                # Create new query object in each iteration
                stores_query = supabase.table("master_stores").select("kota, kecamatan, kelurahan, div_sls")
                if depo_id:
                    stores_query = stores_query.eq("depo_id", depo_id)
                
                stores_res = stores_query.range(start, start + page_size - 1).execute()
                if not stores_res.data or len(stores_res.data) == 0:
                    break
                all_stores_data.extend(stores_res.data)
                if len(stores_res.data) < page_size:
                    break
                start += page_size

        div_stats = {}
        if all_stores_data:
            for row in all_stores_data:
                div = (row.get("div_sls") or "-").strip()
                # For view_plan_details, kota might not be available, use kecamatan as fallback
                city = row.get("kota") or row.get("kecamatan") or "-"
                kec = row.get("kecamatan") or "-"
                kel = row.get("kelurahan") or "-"

                if div not in div_stats:
                    div_stats[div] = {
                        "stores_count": 0,
                        "cities_set": set(),
                        "kecamatan_set": set(),
                        "kelurahan_set": set(),
                        "sales_count": 0,  # filled later
                    }

                ds = div_stats[div]
                ds["stores_count"] += 1
                ds["cities_set"].add(city)
                ds["kecamatan_set"].add(f"{city}|{kec}")
                ds["kelurahan_set"].add(f"{city}|{kec}|{kel}")

        # --- SALESMEN COUNT (ACTIVE ASSIGNMENTS) ---
        # Fetch all slots using pagination (Supabase default limit is 1000)
        # IMPORTANT: Create new query object in each iteration to avoid state reuse issues
        all_slots_data: List[Dict[str, Any]] = []
        page_size = 1000
        start = 0
        
        while True:
            # Create new query object in each iteration
            slots_query = supabase.table("master_slots").select(
                "slot_id, div_sls, depo_id"
            ).eq("job_title", "SALESMAN").eq("is_active", True)
            if depo_id:
                slots_query = slots_query.eq("depo_id", depo_id)
            
            slots_res = slots_query.range(start, start + page_size - 1).execute()
            if not slots_res.data or len(slots_res.data) == 0:
                break
            all_slots_data.extend(slots_res.data)
            if len(slots_res.data) < page_size:
                break
            start += page_size
        
        # Create slots_res object with all_slots_data
        class SlotsResult:
            def __init__(self, data):
                self.data = data
        slots_res = SlotsResult(all_slots_data)

        slot_ids = [s.get("slot_id") for s in (slots_res.data or []) if s.get("slot_id")]
        slot_to_div = {s["slot_id"]: (s.get("div_sls") or "-").strip() for s in (slots_res.data or []) if s.get("slot_id")}

        assignment_map = {}
        if slot_ids:
            try:
                # Fetch all assignments using pagination (Supabase default limit is 1000)
                all_assign_data: List[Dict[str, Any]] = []
                start = 0
                
                while True:
                    # Create new query object in each iteration
                    assign_query = supabase.table("master_assignment").select("slot_id, nik").eq("is_active", True).in_("slot_id", slot_ids)
                    
                    assign_res = assign_query.range(start, start + page_size - 1).execute()
                    if not assign_res.data or len(assign_res.data) == 0:
                        break
                    all_assign_data.extend(assign_res.data)
                    if len(assign_res.data) < page_size:
                        break
                    start += page_size
                
                # Create assign_res object with all_assign_data
                class AssignResult:
                    def __init__(self, data):
                        self.data = data
                assign_res = AssignResult(all_assign_data)
                for a in (assign_res.data or []):
                    sid = a.get("slot_id")
                    nik = a.get("nik")
                    if not sid or not nik:
                        continue
                    assignment_map[sid] = nik
            except Exception:
                assignment_map = {}

        # Count unique NIK per division
        div_nik_sets = {}
        for sid, nik in assignment_map.items():
            div = slot_to_div.get(sid, "-")
            if div not in div_nik_sets:
                div_nik_sets[div] = set()
            div_nik_sets[div].add(nik)

        # Merge sales counts into div_stats
        for div, nik_set in div_nik_sets.items():
            if div not in div_stats:
                div_stats[div] = {
                    "stores_count": 0,
                    "cities_set": set(),
                    "kecamatan_set": set(),
                    "kelurahan_set": set(),
                    "sales_count": 0,
                }
            div_stats[div]["sales_count"] = len(nik_set)

        # Format response
        divisions = []
        for div, ds in div_stats.items():
            divisions.append({
                "division": div,
                "sales_count": ds["sales_count"],
                "stores_count": ds["stores_count"],
                "cities_count": len(ds["cities_set"]),
                "kecamatan_count": len(ds["kecamatan_set"]),
                "kelurahan_count": len(ds["kelurahan_set"]),
            })

        # Sort divisions by name for stable display
        divisions.sort(key=lambda x: x["division"])

        return {
            "status": "success",
            "divisions": divisions,
            "meta": {
                "depo_id": depo_id,
                "plan_id": plan_id
            }
        }
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"get_divisions_summary failed: {str(e)}", exc_info=True)
        raise HTTPException(status_code=500, detail="Failed to retrieve divisions summary")


# ========================================
# METADATA ENDPOINTS
# ========================================

@router.get("/get-metadata")
def get_metadata(depo_id: Optional[str] = None, current_user = Depends(get_current_user)):
    """
    Get metadata for the application.
    Returns depots, roles, and store count.
    If depo_id is provided, returns roles and store count for that depo.
    """
    try:
        # Check permission
        if not check_permission(current_user, "data.view"):
            logger.warning(f"Permission denied for user {current_user.login_code}: data.view required")
            raise HTTPException(403, "Permission denied. Required: data.view")
        
        logger.info(f"Getting metadata for user {current_user.login_code}, depo_id={depo_id}")
        
        # Get depos with region_id
        # master_depos tidak punya region_id langsung, harus via branch_id -> master_branches.region_id
        try:
            # Step 1: Get all depos with branch_id
            d_res = supabase.table("master_depos").select("depo_id, depo_name, branch_id, lat, lon").execute()
            logger.debug(f"Fetched {len(d_res.data) if d_res.data else 0} depos from database")
        except Exception as e:
            logger.error(f"Failed to fetch depos: {str(e)}", exc_info=True)
            raise HTTPException(
                status_code=500,
                detail="Failed to load depot list. Database connection error."
            )
        
        if not d_res.data:
            logger.warning("No depos found in master_depos table")
            return {
                "status": "success",
                "depots": [],
                "roles": [],
                "store_count": 0,
                "message": "Tidak ada data depo di database"
            }
        
        # Step 2: Get all branches with region_id
        branch_ids = [d.get('branch_id') for d in d_res.data if d.get('branch_id')]
        branch_to_region = {}
        if branch_ids:
            try:
                branches_res = supabase.table("master_branches").select("branch_id, region_id").in_("branch_id", branch_ids).execute()
                branch_to_region = {b.get('branch_id'): b.get('region_id') for b in (branches_res.data or []) if b.get('branch_id') and b.get('region_id')}
                logger.debug(f"Fetched {len(branch_to_region)} branch-to-region mappings")
            except Exception as e:
                logger.error(f"Failed to fetch branches: {str(e)}", exc_info=True)
                raise HTTPException(
                    status_code=500,
                    detail="Failed to load branch data. Database connection error."
                )
        
        # Get all regions to map region_id to region_name
        try:
            regions_res = supabase.table("master_regions").select("region_id, region_name").execute()
            logger.debug(f"Fetched {len(regions_res.data) if regions_res.data else 0} regions from database")
        except Exception as e:
            logger.error(f"Failed to fetch regions: {str(e)}", exc_info=True)
            raise HTTPException(
                status_code=500,
                detail="Failed to load region data. Database connection error."
            )
        
        if not regions_res.data:
            logger.warning("No regions found in master_regions table")
            return {
                "status": "success",
                "depots": [],
                "roles": [],
                "store_count": 0,
                "message": "Tidak ada data region di database"
            }
        
        # Create region_id to region_name mapping
        region_map = {r.get('region_id'): r.get('region_name') for r in regions_res.data if r.get('region_id') and r.get('region_name')}
        
        # Combine depos with region_name (skip invalid ones with warning)
        depots = []
        invalid_depos = []
        for depo in d_res.data:
            branch_id = depo.get('branch_id')
            region_id = branch_to_region.get(branch_id) if branch_id else None
            region_name = region_map.get(region_id) if region_id else None
            
            if not region_name:
                invalid_depos.append({
                    "depo_id": depo.get('depo_id'),
                    "depo_name": depo.get('depo_name'),
                    "branch_id": branch_id,
                    "region_id": region_id
                })
                logger.warning(f"Depo {depo.get('depo_id')} memiliki branch_id {branch_id} yang tidak memiliki region_id valid, skipping...")
                continue  # Skip invalid depo instead of raising error
            
            depots.append({
                "depo_id": depo.get('depo_id'),
                "depo_name": depo.get('depo_name'),
                "region_id": region_id,
                "region_name": region_name,
                "lat": depo.get('lat'),
                "lon": depo.get('lon')
            })
        
        # Sort by region_name then depo_name (zero hardcode - semua dari database)
        depots = sorted(depots, key=lambda x: (
            x.get('region_name') if x.get('region_name') else "",
            x.get('depo_name') if x.get('depo_name') else ""
        ))
        
        roles = []
        store_count = 0
        
        if depo_id:
            # Validasi ID Depo
            if not any(d['depo_id'] == depo_id for d in depots):
                logger.warning(f"Depo ID {depo_id} not found in valid depos list")
                raise HTTPException(404, f"Depo ID {depo_id} tidak ditemukan di master depo!")

            try:
                c_res = supabase.table("master_stores").select("id", count="exact").eq("depo_id", depo_id).execute()
                store_count = c_res.count if c_res.count else 0
                logger.debug(f"Store count for depo {depo_id}: {store_count}")
            except Exception as e:
                logger.error(f"Failed to fetch store count for depo {depo_id}: {str(e)}", exc_info=True)
                store_count = 0
            
            try:
                # Fetch all records using pagination (Supabase default limit is 1000)
                all_roles_data: List[Dict[str, Any]] = []
                page_size = 1000
                start = 0
                
                while True:
                    r_res = supabase.table("master_stores").select("div_sls").eq("depo_id", depo_id).range(start, start + page_size - 1).execute()
                    if not r_res.data or len(r_res.data) == 0:
                        break
                    all_roles_data.extend(r_res.data)
                    if len(r_res.data) < page_size:
                        break
                    start += page_size
                
                if all_roles_data:
                    role_types = [r['div_sls'].strip().upper() for r in all_roles_data if r.get('div_sls')]
                    roles = sorted(list(set(role_types)))
                    logger.debug(f"Roles for depo {depo_id}: {roles}")
            except Exception as e:
                logger.error(f"Failed to fetch roles for depo {depo_id}: {str(e)}", exc_info=True)
                roles = []
                
        response = {
            "status": "success",
            "depots": depots,
            "roles": roles,
            "store_count": store_count
        }
        
        # Add warning if there are invalid depos
        if invalid_depos:
            response["warnings"] = {
                "invalid_depos": invalid_depos,
                "message": f"{len(invalid_depos)} depo memiliki region_id yang tidak valid dan di-skip"
            }
            logger.warning(f"Skipped {len(invalid_depos)} invalid depos: {[d['depo_id'] for d in invalid_depos]}")
        
        return response
    except HTTPException:
        raise
    except Exception as e: 
        logger.error(f"get_metadata failed: {str(e)}", exc_info=True)
        raise HTTPException(
            status_code=500,
            detail="Failed to load metadata. Please check database configuration."
        )


# ========================================
# STORE UPLOAD ENDPOINTS
# ========================================

@router.post("/upload-stores")
@limiter.limit(f"{settings.rate_limit_per_minute}/minute")
async def upload_stores(
    request: Request,
    depo_id: str,
    file: UploadFile = File(...),
    current_user = Depends(get_current_user)
):
    """
    Upload stores from Excel file (LEGACY endpoint - use /upload-preview + /commit-staging instead).
    Required columns: customer_code, customer_name, latitude, longitude, div_sls, type, kecamatan, kelurahan, kota
    Note: Endpoint baru (/upload-preview) tidak require kecamatan, kelurahan, kota karena akan di-generate dari lon/lat via GADM.
    """
    if not check_permission(current_user, "data.upload"):
        raise HTTPException(403, "Permission denied. Required: data.upload")
    try:
        contents = await file.read()
        df = pd.read_excel(io.BytesIO(contents))
        df.columns = [str(c).strip().lower() for c in df.columns]
        
        required_cols = ['customer_code', 'customer_name', 'latitude', 'longitude', 'div_sls', 'type', 'kecamatan', 'kelurahan', 'kota']
        missing = [c for c in required_cols if c not in df.columns]
        if missing: 
            raise HTTPException(400, f"Format Excel Salah! Kolom hilang: {missing}")
        
        records = []
        df['latitude'] = pd.to_numeric(df['latitude'], errors='coerce')
        df['longitude'] = pd.to_numeric(df['longitude'], errors='coerce')

        for _, row in df.iterrows():
            lat, lon = row['latitude'], row['longitude']
            if pd.isna(lat) or pd.isna(lon): 
                continue
            
            kel = str(row['kelurahan']).strip().upper()
            kec = str(row['kecamatan']).strip().upper()
            kot = str(row['kota']).strip().upper()

            if not kel or not kec or not kot:
                # Skip atau raise error, tergantung kebijakan. Di sini kita skip biar data bersih.
                continue 
            
            # Validate div_sls - wajib tidak boleh kosong
            div_sls = str(row['div_sls']).strip().upper()
            if not div_sls or div_sls == '' or div_sls == 'NAN':
                logger.warning(f"Skipping row with empty div_sls: customer_code={row.get('customer_code', 'N/A')}")
                continue

            records.append({
                "depo_id": depo_id, 
                "customer_code": str(row['customer_code']).strip(), 
                "customer_name": str(row['customer_name']).strip(),
                "latitude": float(lat), 
                "longitude": float(lon), 
                "div_sls": div_sls,
                "type": str(row['type']).strip().upper(), 
                "kelurahan": kel, 
                "kecamatan": kec, 
                "kota": kot
            })
            
        # Batch insert agar Supabase tidak timeout
        for i in range(0, len(records), 1000):
            supabase.table("master_stores").upsert(records[i:i+1000], on_conflict="depo_id, customer_code").execute()
            
        return {"status": "success", "count": len(records), "message": "Upload sukses!"}
    except HTTPException:
        raise
    except Exception as e: 
        logger.error(f"upload_stores failed: {str(e)}", exc_info=True)
        raise HTTPException(
            status_code=500,
            detail="Failed to upload stores. Please check Excel format and database connection."
        )


@router.post("/upload-preview")
@limiter.limit(f"{settings.rate_limit_per_minute}/minute")
async def upload_preview(
    request: Request,
    depo_id: str = Query(..., description="Depo ID"),
    file: UploadFile = File(...),
    current_user = Depends(get_current_user)
):
    """
    Upload Excel file untuk preview dan validasi (staging).
    Tidak langsung save ke database, hanya validasi dan return preview.
    Requires data.upload permission.
    """
    if not check_permission(current_user, "data.upload"):
        raise HTTPException(403, "Permission denied. Required: data.upload")
    
    try:
        logger.info(f"upload_preview called for depo_id={depo_id} by user={current_user.login_code}")
        
        # Validate file is provided
        if not file or not file.filename:
            raise HTTPException(400, "File tidak ditemukan. Pastikan file Excel dipilih.")
        
        # Read Excel file
        contents = await file.read()
        if not contents or len(contents) == 0:
            raise HTTPException(400, "File kosong atau tidak dapat dibaca.")
        
        try:
            df = pd.read_excel(io.BytesIO(contents))
        except Exception as e:
            logger.error(f"Error reading Excel file: {str(e)}", exc_info=True)
            raise HTTPException(400, f"File Excel tidak valid atau rusak: {str(e)}")
        df.columns = [str(c).strip().lower() for c in df.columns]
        
        # Validate required columns (kecamatan, kelurahan, kota akan di-generate dari lon/lat via GADM)
        required_cols = ['customer_code', 'customer_name', 'latitude', 'longitude', 'div_sls', 'type']
        missing = [c for c in required_cols if c not in df.columns]
        if missing:
            raise HTTPException(400, f"Format Excel Salah! Kolom hilang: {missing}")
        
        # Convert numeric columns
        df['latitude'] = pd.to_numeric(df['latitude'], errors='coerce')
        df['longitude'] = pd.to_numeric(df['longitude'], errors='coerce')
        
        # Process rows and validate
        preview_records: List[Dict[str, Any]] = []
        total_count = 0
        valid_count = 0
        error_count = 0
        
        for idx, row in df.iterrows():
            total_count += 1
            row_num = idx + 2  # Excel row number (1-based, +1 for header)
            
            # Initialize record
            # Note: kecamatan, kelurahan, kota akan di-generate dari lon/lat via GADM di commit-staging
            record: Dict[str, Any] = {
                "row_number": row_num,
                "customer_code": str(row.get('customer_code', '')).strip(),
                "customer_name": str(row.get('customer_name', '')).strip(),
                "latitude": row.get('latitude'),
                "longitude": row.get('longitude'),
                "div_sls": str(row.get('div_sls', '')).strip().upper(),
                "type": str(row.get('type', '')).strip().upper(),
                "kelurahan": str(row.get('kelurahan', '')).strip().upper() if 'kelurahan' in df.columns else '',
                "kecamatan": str(row.get('kecamatan', '')).strip().upper() if 'kecamatan' in df.columns else '',
                "kota": str(row.get('kota', '')).strip().upper() if 'kota' in df.columns else '',
                "staging_status": "VALID",
                "error_message": None
            }
            
            # Validation checks
            errors: List[str] = []
            
            # Check required fields
            # Note: kecamatan, kelurahan, kota tidak divalidasi karena akan di-generate dari lon/lat via GADM
            if not record["customer_code"]:
                errors.append("customer_code kosong")
            if not record["customer_name"]:
                errors.append("customer_name kosong")
            if pd.isna(record["latitude"]) or pd.isna(record["longitude"]):
                errors.append("latitude/longitude kosong atau invalid")
            if not record["div_sls"] or record["div_sls"] == 'NAN':
                errors.append("div_sls kosong")
            
            # Set status
            if errors:
                record["staging_status"] = "ERROR"
                record["error_message"] = "; ".join(errors)
                error_count += 1
            else:
                valid_count += 1
            
            preview_records.append(record)
        
        # Store staging data in database table staging_stores (not in-memory)
        # This is required for validate_and_geocode_staging function to work
        logger.info(f"Inserting {len(preview_records)} records to staging_stores table")
        
        # Clean up old staging data for this depo_id
        supabase.table("staging_stores").delete().eq("depo_id", depo_id).execute()
        
        # Prepare records for staging_stores (without kecamatan/kelurahan/kota - will be populated by reverse geocoding)
        # IMPORTANT: staging_stores uses div_sls (NOT role_type)
        # Database functions (validate_and_geocode_staging, commit_staging_to_master) may need to be updated to use div_sls
        staging_records: List[Dict[str, Any]] = []
        for record in preview_records:
            staging_record: Dict[str, Any] = {
                "depo_id": depo_id,
                "customer_code": record["customer_code"],
                "customer_name": record["customer_name"],
                "latitude": float(record["latitude"]) if record["latitude"] is not None else None,
                "longitude": float(record["longitude"]) if record["longitude"] is not None else None,
                "type": record["type"],
                "staging_status": record["staging_status"]
                # Note: error_message column does not exist in staging_stores - removed
            }
            # Add div_sls only (staging_stores uses div_sls, NOT role_type)
            if "div_sls" in record and record["div_sls"]:
                staging_record["div_sls"] = record["div_sls"]
            
            staging_records.append(staging_record)
        
        # Batch insert to staging_stores
        for i in range(0, len(staging_records), 1000):
            batch = staging_records[i:i+1000]
            supabase.table("staging_stores").insert(batch).execute()
        
        logger.info(f"Inserted {len(staging_records)} records to staging_stores")
        
        # Run Reverse Geocoding & Validation via RPC (this will populate kecamatan/kelurahan/kota)
        logger.info(f"Running reverse geocoding via validate_and_geocode_staging")
        validation_summary: Dict[str, Any] = {}  # Initialize to avoid UnboundLocalError
        try:
            validation_result = supabase.rpc('validate_and_geocode_staging', {
                'p_depo_id': depo_id
            }).execute()
            
            validation_summary = validation_result.data[0] if validation_result.data and len(validation_result.data) > 0 else {}
            logger.info(f"Reverse geocoding completed. Validation result: {validation_summary}")
        except Exception as geocode_error:
            logger.warning(f"Reverse geocoding failed: {str(geocode_error)}")
            # Continue anyway - preview will show data without geocoding
            validation_summary = {"total": total_count, "valid": valid_count, "error": error_count, "geocoded": 0, "success": False}
        
        # Get preview data from staging_stores (now with kecamatan/kelurahan/kota populated)
        # Use direct query instead of get_staging_preview function (which uses role_type - doesn't exist in staging_stores)
        # Fetch all records using pagination (Supabase default limit is 1000)
        # IMPORTANT: Create new query object in each iteration to avoid state reuse issues
        try:
            all_preview_data: List[Dict[str, Any]] = []
            page_size = 1000
            start = 0
            
            while True:
                # Create new query object in each iteration
                query = supabase.table("staging_stores").select(
                    "customer_code, customer_name, latitude, longitude, div_sls, type, "
                    "kecamatan, kelurahan, kota, staging_status"
                ).eq("depo_id", depo_id).order("customer_code")
                
                preview_res = query.range(start, start + page_size - 1).execute()
                if not preview_res.data or len(preview_res.data) == 0:
                    break
                all_preview_data.extend(preview_res.data)
                if len(preview_res.data) < page_size:
                    break
                start += page_size
            
            preview_data = all_preview_data
            logger.info(f"Retrieved {len(preview_data)} preview records from staging_stores")
            
            # Transform to match expected format (add row_number, error_message)
            formatted_preview: List[Dict[str, Any]] = []
            for idx, row in enumerate(preview_data):
                formatted_row: Dict[str, Any] = {
                    "row_number": idx + 1,
                    "customer_code": row.get("customer_code", ""),
                    "customer_name": row.get("customer_name", ""),
                    "latitude": row.get("latitude"),
                    "longitude": row.get("longitude"),
                    "div_sls": row.get("div_sls", ""),
                    "type": row.get("type", ""),
                    "kelurahan": row.get("kelurahan", "") or "-",
                    "kecamatan": row.get("kecamatan", "") or "-",
                    "kota": row.get("kota", "") or "-",
                    "staging_status": row.get("staging_status", "PENDING"),
                    "error_message": None  # Error message not stored in staging_stores
                }
                formatted_preview.append(formatted_row)
            
            # Update summary from validation result if available
            if validation_summary:
                total_count = validation_summary.get('total', total_count)
                valid_count = validation_summary.get('valid', valid_count)
                error_count = validation_summary.get('error', error_count)
            
            return {
                "status": "success",
                "summary": {
                    "total": total_count,
                    "valid": valid_count,
                    "error": error_count
                },
                "preview": formatted_preview[:100]  # Limit preview to 100 rows for UI
            }
        except Exception as preview_error:
            logger.warning(f"Failed to get preview from staging_stores: {str(preview_error)}")
            # Fallback to in-memory preview_records
            return {
                "status": "success",
                "summary": {
                    "total": total_count,
                    "valid": valid_count,
                    "error": error_count
                },
                "preview": preview_records[:100]
            }
    
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"upload_preview failed: {str(e)}", exc_info=True)
        raise HTTPException(
            status_code=500,
            detail=f"Failed to process upload preview: {str(e)}"
        )


@router.post("/commit-staging")
@limiter.limit(f"{settings.rate_limit_per_minute}/minute")
def commit_staging(
    request: Request,
    depo_id: str = Query(..., description="Depo ID"),
    current_user = Depends(get_current_user)
):
    """
    Commit staging data (hanya yang VALID) ke master_stores.
    Requires data.upload permission.
    """
    if not check_permission(current_user, "data.upload"):
        raise HTTPException(403, "Permission denied. Required: data.upload")
    
    try:
        logger.info(f"commit_staging called for depo_id={depo_id} by user={current_user.login_code}")
        
        # Check if staging data exists in staging_stores table
        staging_check = supabase.table("staging_stores").select("customer_code", count="exact").eq("depo_id", depo_id).execute()
        
        if not staging_check.count or staging_check.count == 0:
            raise HTTPException(404, "Staging data tidak ditemukan. Silakan upload ulang.")
        
        # Check if there are ERROR records
        error_check = supabase.table("staging_stores").select("customer_code", count="exact").eq("depo_id", depo_id).eq("staging_status", "ERROR").execute()
        
        if error_check.count and error_check.count > 0:
            raise HTTPException(400, f"Terdapat {error_check.count} record dengan status ERROR. Perbaiki data ERROR terlebih dahulu sebelum commit.")
        
        # Commit staging_stores to master_stores via database function
        logger.info(f"Committing {staging_check.count} records from staging_stores to master_stores")
        try:
            result = supabase.rpc('commit_staging_to_master', {
                'p_depo_id': depo_id
            }).execute()
            
            # RPC function returns TABLE (array of 1 row with summary)
            if not result.data or len(result.data) == 0:
                raise HTTPException(500, "No response from database function commit_staging_to_master")
            
            commit_result = result.data[0]
            inserted_count = commit_result.get('inserted_count', 0)
            
            logger.info(f"commit_staging completed: {inserted_count} records committed to master_stores")
            
            # Clean up staging_stores after successful commit
            supabase.table("staging_stores").delete().eq("depo_id", depo_id).execute()
            logger.info(f"Cleaned up staging_stores for depo_id={depo_id}")
            
        except Exception as commit_error:
            error_msg = str(commit_error)
            logger.error(f"commit_staging_to_master failed: {error_msg}")
            raise HTTPException(500, f"Failed to commit staging data: {error_msg}")
        
        logger.info(f"commit_staging completed: {inserted_count} records inserted/updated")
        
        return {
            "status": "success",
            "message": f"Berhasil menyimpan {inserted_count} toko ke database",
            "inserted": inserted_count
        }
    
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"commit_staging failed: {str(e)}", exc_info=True)
        raise HTTPException(
            status_code=500,
            detail=f"Failed to commit staging data: {str(e)}"
        )


