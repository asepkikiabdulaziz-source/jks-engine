"""
Feature Flags Module
Manages feature flags from database with fallback to environment variables
"""
from supabase import create_client, Client
from app.core.config import settings
from app.core.logger import logger
import time

# Supabase client - initialized lazily
_supabase_client: Client = None

# Cache untuk feature flags (refresh setiap 5 menit)
_feature_flags_cache = {}
_cache_timestamp = None
CACHE_TTL = 300  # 5 menit


def _get_supabase_client() -> Client:
    """Get Supabase client, initialize if needed"""
    global _supabase_client
    if _supabase_client is None:
        try:
            from app.core.database import get_supabase_client
            _supabase_client = get_supabase_client()
        except Exception as e:
            logger.warning(f"Failed to initialize Supabase client for feature flags: {e}. Feature flags will fallback to environment variables.")
            _supabase_client = None  # Mark as failed, don't retry
    return _supabase_client


def get_feature_flag(flag_name: str, default: bool = False) -> bool:
    """
    Get feature flag from database, fallback to env var, then default.
    
    Args:
        flag_name: Name of the feature flag (e.g., 'multi_app_portal_enabled')
        default: Default value if flag not found
        
    Returns:
        Boolean value of the feature flag
    """
    global _feature_flags_cache, _cache_timestamp
    
    # Check cache first
    current_time = time.time()
    if _cache_timestamp and (current_time - _cache_timestamp) < CACHE_TTL:
        if flag_name in _feature_flags_cache:
            return _feature_flags_cache[flag_name]
    
    try:
        # Try to get from database
        supabase = _get_supabase_client()
        if supabase is None:
            raise Exception("Supabase client not available")
            
        res = supabase.table("sys_feature_flags").select("flag_value").eq("flag_name", flag_name).execute()
        
        if res.data and len(res.data) > 0:
            value = res.data[0].get("flag_value", default)
            _feature_flags_cache[flag_name] = value
            _cache_timestamp = current_time
            return value
    except Exception as e:
        logger.warning(f"Failed to get feature flag {flag_name} from database: {e}")
    
    # Fallback to environment variable
    env_var_name = flag_name.upper()
    env_value = getattr(settings, env_var_name, None)
    if env_value is not None:
        return bool(env_value)
    
    # Final fallback to default
    return default


def clear_feature_flags_cache():
    """Clear feature flags cache (useful for testing)"""
    global _feature_flags_cache, _cache_timestamp
    _feature_flags_cache = {}
    _cache_timestamp = None

