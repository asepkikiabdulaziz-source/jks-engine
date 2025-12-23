"""
Reference Data Cache Module
Provides TTL-based caching for frequently accessed reference data
"""
from datetime import datetime, timedelta
from typing import Optional, Dict, Any, List
from threading import Lock
from app.core.logger import logger
from app.core.supabase_singleton import supabase

# Cache storage dengan thread-safe lock
_cache: Dict[str, tuple[datetime, Any]] = {}
_cache_lock = Lock()

# Default TTL (Time To Live) dalam menit
DEFAULT_TTL_MINUTES = 10

# TTL per table type
TTL_CONFIG = {
    "ref_job_title": 15,  # Job titles jarang berubah
    "ref_div_sls": 15,    # Divisions jarang berubah
    "master_regions": 20,  # Regions sangat jarang berubah
    "master_branches": 15, # Branches jarang berubah
    "master_depos": 10,    # Depos bisa berubah lebih sering
    "master_employee": 5,  # Employee data bisa berubah lebih sering
    "ref_role_permission": 10,  # Permissions bisa berubah
    "ref_permission": 10,  # Permission definitions
}


def get_cached_reference_data(
    table_name: str,
    ttl_minutes: Optional[int] = None,
    filter_active: bool = True,
    order_by: Optional[str] = None,
    select_fields: Optional[str] = None
) -> List[Dict[str, Any]]:
    """
    Get reference data dengan TTL cache.
    
    Args:
        table_name: Nama table (e.g., "ref_job_title", "ref_div_sls")
        ttl_minutes: TTL dalam menit (default dari TTL_CONFIG)
        filter_active: Filter is_active = True (default: True)
        order_by: Field untuk sorting (optional)
        select_fields: Fields yang di-select (default: "*")
        
    Returns:
        List of dictionaries dari table
    """
    # Get TTL dari config atau default
    ttl = ttl_minutes or TTL_CONFIG.get(table_name, DEFAULT_TTL_MINUTES)
    
    # Build cache key
    cache_key = f"{table_name}:active={filter_active}"
    if order_by:
        cache_key += f":order={order_by}"
    if select_fields and select_fields != "*":
        cache_key += f":select={select_fields}"
    
    now = datetime.now()
    
    # Check cache dengan thread-safe lock
    with _cache_lock:
        if cache_key in _cache:
            cached_time, cached_data = _cache[cache_key]
            
            # Check if cache masih valid
            if now - cached_time < timedelta(minutes=ttl):
                logger.debug(f"[CACHE] Hit: {cache_key} (age: {(now - cached_time).total_seconds():.1f}s)")
                return cached_data
            else:
                # Cache expired, remove it
                logger.debug(f"[CACHE] Expired: {cache_key} (age: {(now - cached_time).total_seconds():.1f}s)")
                del _cache[cache_key]
    
    # Cache miss - fetch from database
    logger.debug(f"[CACHE] Miss: {cache_key}, fetching from database...")
    
    try:
        query = supabase.table(table_name)
        
        # Build select query
        if select_fields:
            query = query.select(select_fields)
        else:
            query = query.select("*")
        
        # Filter is_active jika diperlukan
        if filter_active:
            query = query.eq("is_active", True)
        
        # Order by jika diperlukan
        if order_by:
            query = query.order(order_by)
        
        # Execute query
        res = query.execute()
        data = res.data or []
        
        # Store in cache dengan thread-safe lock
        with _cache_lock:
            _cache[cache_key] = (now, data)
        
        logger.debug(f"[CACHE] Stored: {cache_key} ({len(data)} records)")
        return data
        
    except Exception as e:
        logger.error(f"[CACHE] Failed to fetch {table_name}: {e}", exc_info=True)
        # Return empty list on error (graceful degradation)
        return []


def get_cached_single_record(
    table_name: str,
    field: str,
    value: Any,
    ttl_minutes: Optional[int] = None,
    select_fields: Optional[str] = None
) -> Optional[Dict[str, Any]]:
    """
    Get single record dari reference table dengan cache.
    Cache berdasarkan field lookup (e.g., get region_name by region_id).
    
    Args:
        table_name: Nama table
        field: Field untuk filter (e.g., "region_id", "code")
        value: Value untuk filter
        ttl_minutes: TTL dalam menit
        select_fields: Fields yang di-select
        
    Returns:
        Dictionary record atau None jika tidak ditemukan
    """
    ttl = ttl_minutes or TTL_CONFIG.get(table_name, DEFAULT_TTL_MINUTES)
    cache_key = f"{table_name}:{field}={value}"
    if select_fields and select_fields != "*":
        cache_key += f":select={select_fields}"
    
    now = datetime.now()
    
    # Check cache
    with _cache_lock:
        if cache_key in _cache:
            cached_time, cached_data = _cache[cache_key]
            if now - cached_time < timedelta(minutes=ttl):
                logger.debug(f"[CACHE] Hit: {cache_key}")
                return cached_data
            else:
                del _cache[cache_key]
    
    # Cache miss - fetch from database
    logger.debug(f"[CACHE] Miss: {cache_key}")
    
    try:
        query = supabase.table(table_name)
        
        if select_fields:
            query = query.select(select_fields)
        else:
            query = query.select("*")
        
        query = query.eq(field, value).limit(1)
        res = query.execute()
        
        data = res.data[0] if res.data else None
        
        # Store in cache
        with _cache_lock:
            if data:
                _cache[cache_key] = (now, data)
        
        return data
        
    except Exception as e:
        logger.error(f"[CACHE] Failed to fetch {table_name}.{field}={value}: {e}", exc_info=True)
        return None


def invalidate_cache(table_name: Optional[str] = None):
    """
    Invalidate cache untuk table tertentu atau semua cache.
    
    Args:
        table_name: Nama table untuk invalidate (None = invalidate all)
    """
    with _cache_lock:
        if table_name:
            # Invalidate semua cache keys untuk table ini
            keys_to_remove = [key for key in _cache.keys() if key.startswith(f"{table_name}:")]
            for key in keys_to_remove:
                del _cache[key]
            logger.info(f"[CACHE] Invalidated cache for {table_name} ({len(keys_to_remove)} keys)")
        else:
            # Invalidate all
            count = len(_cache)
            _cache.clear()
            logger.info(f"[CACHE] Invalidated all cache ({count} keys)")


def get_cached_batch_lookup(
    table_name: str,
    field: str,
    values: List[Any],
    ttl_minutes: Optional[int] = None,
    select_fields: Optional[str] = None,
    return_dict: bool = True,
    key_field: Optional[str] = None
) -> Dict[str, Any] | List[Dict[str, Any]]:
    """
    Get multiple records dari reference table dengan cache.
    Optimized untuk batch lookups (e.g., get multiple job titles by codes).
    
    Args:
        table_name: Nama table
        field: Field untuk filter (e.g., "code", "region_id")
        values: List of values untuk filter
        ttl_minutes: TTL dalam menit
        select_fields: Fields yang di-select
        return_dict: Jika True, return dict dengan key_field sebagai key (default: True)
        key_field: Field yang digunakan sebagai key di dict (default: sama dengan field)
        
    Returns:
        Dict dengan key_field sebagai key, atau List jika return_dict=False
    """
    if not values:
        return {} if return_dict else []
    
    ttl = ttl_minutes or TTL_CONFIG.get(table_name, DEFAULT_TTL_MINUTES)
    key_field = key_field or field
    
    # Check cache untuk setiap value
    now = datetime.now()
    cached_results = {}
    uncached_values = []
    
    with _cache_lock:
        for value in values:
            cache_key = f"{table_name}:{field}={value}"
            if select_fields and select_fields != "*":
                cache_key += f":select={select_fields}"
            
            if cache_key in _cache:
                cached_time, cached_data = _cache[cache_key]
                if now - cached_time < timedelta(minutes=ttl):
                    if cached_data:
                        cached_results[value] = cached_data
                        continue
            
            uncached_values.append(value)
    
    # Fetch uncached values dari database
    if uncached_values:
        try:
            query = supabase.table(table_name)
            
            if select_fields:
                query = query.select(select_fields)
            else:
                query = query.select("*")
            
            query = query.in_(field, uncached_values)
            res = query.execute()
            
            # Store in cache dan add to results
            with _cache_lock:
                for record in (res.data or []):
                    value = record.get(field)
                    if value:
                        cache_key = f"{table_name}:{field}={value}"
                        if select_fields and select_fields != "*":
                            cache_key += f":select={select_fields}"
                        _cache[cache_key] = (now, record)
                        cached_results[value] = record
            
            logger.debug(f"[CACHE] Batch fetched {len(uncached_values)} records for {table_name}.{field}")
        except Exception as e:
            logger.error(f"[CACHE] Failed to batch fetch {table_name}.{field}: {e}", exc_info=True)
    
    # Return dalam format yang diminta
    if return_dict:
        # Return dict dengan key_field sebagai key
        result_dict = {}
        for value, record in cached_results.items():
            key = record.get(key_field) if key_field != field else value
            if key:
                result_dict[key] = record
        return result_dict
    else:
        # Return list
        return list(cached_results.values())


def get_cache_stats() -> Dict[str, Any]:
    """
    Get cache statistics untuk monitoring.
    
    Returns:
        Dictionary dengan cache stats
    """
    with _cache_lock:
        now = datetime.now()
        total_keys = len(_cache)
        expired_keys = 0
        valid_keys = 0
        
        for key, (cached_time, _) in _cache.items():
            table_name = key.split(":")[0]
            ttl = TTL_CONFIG.get(table_name, DEFAULT_TTL_MINUTES)
            if now - cached_time >= timedelta(minutes=ttl):
                expired_keys += 1
            else:
                valid_keys += 1
        
        return {
            "total_keys": total_keys,
            "valid_keys": valid_keys,
            "expired_keys": expired_keys,
            "tables_cached": list(set([key.split(":")[0] for key in _cache.keys()]))
        }

