"""
JKS Backend API - Authentication Module
========================================
Handles JWT token generation, password verification, and role-based access control.

Features:
- JWT token generation and validation
- Password hashing with bcrypt
- 4-tier permission system (ADMIN, MANAGER, SPV_DEPO_FULL, SPV_REGULAR)
- Feature flag for Phase 1/Phase 2 deployment (RBAC_ENABLED)
- FastAPI dependency for protected routes
"""

from datetime import datetime, timedelta
from typing import Optional, List
import os
import traceback

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from jose import JWTError, jwt
from passlib.context import CryptContext
from pydantic import BaseModel

# Config + logging
from app.core.config import settings
from app.core.logger import logger

# ========================================
# CONFIGURATION
# ========================================

# JWT Configuration
SECRET_KEY: str = settings.secret_key
ALGORITHM: str = settings.algorithm
ACCESS_TOKEN_EXPIRE_HOURS = 8

# Feature Flag for RBAC (Role-Based Access Control)
# Phase 1: RBAC_ENABLED = False (everyone has full access after login)
# Phase 2: RBAC_ENABLED = True (enforce permissions based on role)
RBAC_ENABLED = os.getenv("RBAC_ENABLED", "false").lower() == "true"

# Password Hashing
# Configure CryptContext dengan opsi untuk menghindari bug detection issue
# Note: Warning tentang bcrypt version adalah known issue dan tidak mempengaruhi fungsionalitas
# Suppress passlib's internal bcrypt version detection warning
import warnings
# Suppress warnings related to bcrypt version detection (known issue with passlib + bcrypt 4.x)
warnings.filterwarnings("ignore", message=".*bcrypt.*__about__.*")
warnings.filterwarnings("ignore", message=".*trapped.*error reading bcrypt version.*")
warnings.filterwarnings("ignore", category=UserWarning, module="passlib")

try:
    # Primary initialization with standard configuration
    pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")
except Exception as e:
    # Real fallback: Try with minimal configuration if standard config fails
    # This handles edge cases where deprecated="auto" might cause issues
    logger.warning(f"Error initializing CryptContext with standard config: {e}, trying minimal config")
    try:
        # Fallback: Use minimal configuration without deprecated schemes
        pwd_context = CryptContext(schemes=["bcrypt"], deprecated=[])
    except Exception as fallback_error:
        # If fallback also fails, this is a critical error - raise it
        logger.error(f"CRITICAL: Failed to initialize CryptContext even with fallback config: {fallback_error}", exc_info=True)
        raise RuntimeError(
            f"Failed to initialize password hashing context. "
            f"This is a critical error. Please check bcrypt installation and compatibility. "
            f"Original error: {e}, Fallback error: {fallback_error}"
        ) from fallback_error

# Security for Bearer Token
security = HTTPBearer()

# ========================================
# PERMISSION DEFINITIONS
# ========================================
# NOTE: Semua permission sekarang diambil dari database (ref_role_permission)
# Tidak ada hardcode permission di sini - semua dari ref_role_permission dan ref_permission

# ========================================
# DATA MODELS
# ========================================

class TokenData(BaseModel):
    """JWT token payload data"""
    user_id: str
    login_code: str
    role: str
    job_title: Optional[str] = None
    spv_authority_type: Optional[str] = None
    full_name: str
    depo_id: str
    region: str
    can_switch_region: bool
    can_switch_branch: bool
    can_switch_depo: bool
    can_filter_region: bool
    can_filter_branch: bool
    can_filter_depo: bool
    permissions: List[str]


class UserInDB(BaseModel):
    """User data from database"""
    id: str
    login_code: str
    role: str
    spv_authority_type: Optional[str] = None
    full_name: str
    home_base_depo: str
    assigned_depo_id: Optional[str] = None
    email: Optional[str] = None
    hashed_password: Optional[str] = None
    auth_password: Optional[str] = None  # From Supabase auth.users


# ========================================
# PASSWORD FUNCTIONS
# ========================================

def verify_password(plain_password: str, hashed_password: str) -> bool:
    """
    Verify a plain text password against a hashed password.
    Uses bcrypt for secure password comparison.
    
    Args:
        plain_password: Plain text password from user input
        hashed_password: Bcrypt hashed password from database
        
    Returns:
        True if password matches, False otherwise
    """
    try:
        # Bcrypt has 72 byte limit, truncate if necessary (safety check)
        password_bytes = plain_password.encode('utf-8')
        if len(password_bytes) > 72:
            # Truncate to 72 bytes (not characters, but bytes)
            truncated_bytes = password_bytes[:72]
            plain_password = truncated_bytes.decode('utf-8', errors='ignore')
        
        return pwd_context.verify(plain_password, hashed_password)
    except ValueError as e:
        error_msg = str(e)
        # Handle bcrypt-specific errors
        if "password cannot be longer than 72 bytes" in error_msg:
            # This should not happen after truncation, but handle it anyway
            logger.warning(f"[AUTH] Password too long, attempting truncation: {len(plain_password)} chars")
            try:
                # Truncate to 70 characters as safety margin
                truncated = plain_password[:70]
                return pwd_context.verify(truncated, hashed_password)
            except Exception as trunc_err:
                logger.error(f"[AUTH] Password verification failed even after truncation: {trunc_err}")
                return False
        logger.error(f"[AUTH] Password verification ValueError: {e}", exc_info=True)
        return False
    except Exception as e:
        # Ignore errors from passlib bug detection (these are not critical)
        error_msg = str(e)
        
        # Check if this is passlib's internal bug detection
        # Passlib's bug detection uses a long password (>72 bytes) which triggers this error
        # We can detect this by checking the stack trace for passlib's internal methods
        is_passlib_bug_detection = False
        if "password cannot be longer than 72 bytes" in error_msg:
            try:
                # Get the actual traceback content
                tb_lines = traceback.format_exception(type(e), e, e.__traceback__)
                tb_str = "".join(tb_lines)
                
                # Check if error originates from passlib's internal bug detection
                # Passlib's bug detection typically involves methods like 'detect_wrap_bug'
                # or occurs during CryptContext initialization/verification
                if "detect_wrap_bug" in tb_str or "passlib" in tb_str.lower():
                    is_passlib_bug_detection = True
            except Exception:
                # If we can't parse traceback, assume it's not passlib bug detection
                pass
        
        if is_passlib_bug_detection:
            # This is from passlib's internal bug detection, not from user password
            # Try verification again (it should work for actual user passwords)
            try:
                return pwd_context.verify(plain_password, hashed_password)
            except Exception:
                logger.error(f"[AUTH] Password verification error (retry failed): {e}", exc_info=True)
                return False
        
        logger.error(f"[AUTH] Password verification error: {e}", exc_info=True)
        return False


def get_password_hash(password: str) -> str:
    """
    Hash a plain text password using bcrypt.
    
    Args:
        password: Plain text password
        
    Returns:
        Bcrypt hashed password string
    """
    return pwd_context.hash(password)


# ========================================
# JWT TOKEN FUNCTIONS
# ========================================

def create_access_token(data: dict, expires_delta: Optional[timedelta] = None) -> str:
    """
    Create a JWT access token with user data.
    
    Args:
        data: Dictionary of user data to encode in token
        expires_delta: Optional custom expiration time
        
    Returns:
        JWT token string
    """
    to_encode = data.copy()
    
    if expires_delta:
        expire = datetime.utcnow() + expires_delta
    else:
        expire = datetime.utcnow() + timedelta(hours=ACCESS_TOKEN_EXPIRE_HOURS)
    
    to_encode.update({"exp": expire})
    encoded_jwt = jwt.encode(to_encode, SECRET_KEY, algorithm=ALGORITHM)
    
    return encoded_jwt


def decode_access_token(token: str) -> TokenData:
    """
    Decode and validate a JWT token.
    
    Args:
        token: JWT token string
        
    Returns:
        TokenData object with user information
        
    Raises:
        HTTPException: If token is invalid or expired
    """
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        
        # Extract required fields
        user_id: str = payload.get("user_id")
        if user_id is None:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid token: missing user_id",
                headers={"WWW-Authenticate": "Bearer"},
            )
        
        # Extract permissions from payload
        token_permissions = payload.get("permissions", [])
        
        # CRITICAL: Log permissions untuk debugging
        login_code = payload.get("login_code", "unknown")
        logger.info(f"[AUTH] decode_access_token: Decoding token for user {login_code}")
        logger.info(f"[AUTH] decode_access_token: Permissions in payload: {token_permissions}")
        logger.info(f"[AUTH] decode_access_token: Permissions type: {type(token_permissions)}")
        logger.info(f"[AUTH] decode_access_token: Has '*' in permissions: {'*' in token_permissions if isinstance(token_permissions, list) else False}")
        
        # Build TokenData from payload with default values for backward compatibility
        token_data = TokenData(
            user_id=user_id,
            login_code=payload.get("login_code", ""),
            role=payload.get("role", ""),
            spv_authority_type=payload.get("spv_authority_type"),
            full_name=payload.get("full_name", ""),
            depo_id=payload.get("depo_id", ""),
            region=payload.get("region", ""),
            can_switch_region=payload.get("can_switch_region", False),  # ⭐ ADDED
            can_switch_branch=payload.get("can_switch_branch", False),  # ⭐ ADDED
            can_switch_depo=payload.get("can_switch_depo", False),
            can_filter_region=payload.get("can_filter_region", False),  # ⭐ ADDED
            can_filter_branch=payload.get("can_filter_branch", False),  # ⭐ ADDED
            can_filter_depo=payload.get("can_filter_depo", False),  # ⭐ ADDED
            permissions=token_permissions
        )
        
        # Verify permissions are in TokenData
        logger.info(f"[AUTH] decode_access_token: TokenData created - permissions: {token_data.permissions}")
        logger.info(f"[AUTH] decode_access_token: TokenData has '*' in permissions: {'*' in token_data.permissions if isinstance(token_data.permissions, list) else False}")
        if "*" in token_data.permissions:
            logger.info(f"[AUTH] ⭐ Token decoded with WILDCARD permission '*' for user {token_data.login_code}")
        else:
            logger.debug(f"[AUTH] Token decoded with permissions: {token_data.permissions} for user {token_data.login_code}")
        
        return token_data
        
    except JWTError as e:
        logger.warning(f"[AUTH] JWT decode error: {e}")
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired token",
            headers={"WWW-Authenticate": "Bearer"},
        )


# ========================================
# HIERARCHICAL VALIDATION HELPERS
# ========================================

# Constants for hierarchical values
ALL_REGION_ID = "ALL"
ALL_DEPO_ID = "ALL"
ALL_BRANCH_ID = "ALL"

def get_region_name(region_id: str) -> str:
    """
    Get region_name from region_id dengan cache.
    Raises HTTPException if not found.
    
    Args:
        region_id: Region ID to lookup
        
    Returns:
        region_name from master_regions table
        
    Raises:
        HTTPException: If region not found or missing region_name
    """
    if region_id == ALL_REGION_ID:
        return ALL_REGION_ID
    
    # ✅ OPTIMIZED: Use cache untuk region lookup (TTL: 20 menit)
    from app.core.cache import get_cached_single_record
    
    region_data = get_cached_single_record(
        table_name="master_regions",
        field="region_id",
        value=region_id,
        select_fields="region_name"
    )
    
    if not region_data:
        raise HTTPException(404, f"Region dengan ID {region_id} tidak ditemukan di database")
    
    region_name = region_data.get('region_name')
    if not region_name:
        raise HTTPException(400, f"Region ID {region_id} tidak memiliki region_name")
    
    return region_name

def can_access_all_regions(role_level: str) -> bool:
    """
    Check if a role_level can access all regions/depos.
    Database-driven: Check dari ref_role_permission dengan permission "admin.access_all"
    
    Args:
        role_level: User's role_level from master_slots
        
    Returns:
        True if role can access all regions, False otherwise
    """
    try:
        from app.core.database import get_supabase_client
        
        supabase = get_supabase_client()
        if not supabase:
            logger.error("Database Connection Failed in can_access_all_regions: get_supabase_client() returned None")
            raise HTTPException(status_code=500, detail="Database Connection Failed")
        
        # Check if role has "admin.access_all" permission
        perm_res = supabase.table("ref_role_permission").select("permission_code").eq("role_code", role_level).eq("permission_code", "admin.access_all").limit(1).execute()
        
        return len(perm_res.data) > 0 if perm_res.data else False
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Database Connection Failed in can_access_all_regions for {role_level}: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail="Database Connection Failed")


def validate_and_resolve_hierarchical_data(
    job_title: str,
    region_id: Optional[str],
    depo_id: Optional[str],
    branch_id: Optional[str]
) -> tuple[str, Optional[str]]:
    """
    Validate and resolve hierarchical data berdasarkan ref_job_title.
    Returns: (region_name, final_depo_id)
    
    Rules (berdasarkan ref_job_title):
    - Jika semua req_* = False (req_region, req_branch, req_depo): scope = "ALL", return (ALL_REGION_ID, ALL_DEPO_ID)
    - Jika req_depo = True: depo_id wajib ada
    - Jika req_branch = True: branch_id wajib ada
    - Jika req_region = True: region_id wajib ada
    
    Args:
        job_title: Job title code (WAJIB, tidak boleh NULL)
        region_id: Region ID (can be None)
        depo_id: Depo ID (can be None)
        branch_id: Branch ID (can be None)
        
    Returns:
        Tuple of (region_name, final_depo_id)
    
    Raises:
        HTTPException: If job_title tidak ditemukan atau validation fails
    """
    # ✅ VALIDASI: job_title wajib ada
    if not job_title:
        raise HTTPException(400, "job_title tidak boleh NULL. User harus punya assignment aktif dengan job_title yang valid.")
    
    # ✅ Query ref_job_title untuk mendapatkan requirements
    try:
        from app.core.cache import get_cached_single_record
        from app.core.database import get_supabase_client
        
        jt_info = get_cached_single_record(
            table_name="ref_job_title",
            field="code",
            value=job_title,
            select_fields="code, req_region, req_branch, req_depo"
        )
        
        if not jt_info or not jt_info.get('code'):
            raise HTTPException(400, f"Job title '{job_title}' tidak ditemukan di ref_job_title atau tidak aktif")
        
        req_region = jt_info.get('req_region', False)
        req_branch = jt_info.get('req_branch', False)
        req_depo = jt_info.get('req_depo', False)
        
        # ✅ Jika semua req_* = False, scope = "ALL", tidak perlu location fields
        if not req_region and not req_branch and not req_depo:
            return (ALL_REGION_ID, ALL_DEPO_ID)
        
        # ✅ Validasi berdasarkan requirements
        if req_depo:
            if not depo_id:
                raise HTTPException(400, f"Data user tidak lengkap: job_title '{job_title}' memerlukan depo_id")
            # Depo scope: dapatkan region_name dari region_id (jika ada) atau query dari master_depos/master_branches
            if region_id:
                region_name = get_region_name(region_id)
                return (region_name, depo_id)
            elif branch_id:
                # Query region_id dari master_branches via branch_id
                try:
                    supabase = get_supabase_client()
                    if supabase:
                        branch_res = supabase.table("master_branches").select("region_id").eq("branch_id", branch_id).limit(1).execute()
                        if branch_res.data and branch_res.data[0].get('region_id'):
                            region_id_from_branch = branch_res.data[0].get('region_id')
                            region_name = get_region_name(region_id_from_branch)
                            return (region_name, depo_id)
                except Exception as e:
                    logger.warning(f"Failed to resolve region_id from branch_id: {e}")
            # Fallback: return dengan region_name = ALL (untuk depo scope jika region_id tidak bisa di-resolve)
            return (ALL_REGION_ID, depo_id)
        
        elif req_branch:
            if not branch_id:
                raise HTTPException(400, f"Data user tidak lengkap: job_title '{job_title}' memerlukan branch_id")
            # Branch scope: dapatkan region_name dari region_id (jika ada) atau query dari master_branches
            if region_id:
                region_name = get_region_name(region_id)
                return (region_name, None)
            else:
                # Query region_id dari master_branches
                try:
                    supabase = get_supabase_client()
                    if supabase:
                        branch_res = supabase.table("master_branches").select("region_id").eq("branch_id", branch_id).limit(1).execute()
                        if branch_res.data and branch_res.data[0].get('region_id'):
                            region_id_from_branch = branch_res.data[0].get('region_id')
                            region_name = get_region_name(region_id_from_branch)
                            return (region_name, None)
                except Exception as e:
                    logger.warning(f"Failed to resolve region_id from branch_id: {e}")
                # Fallback: return dengan region_name = ALL (untuk branch scope jika region_id tidak bisa di-resolve)
                return (ALL_REGION_ID, None)
        
        elif req_region:
            if not region_id:
                raise HTTPException(400, f"Data user tidak lengkap: job_title '{job_title}' memerlukan region_id")
            region_name = get_region_name(region_id)
            return (region_name, None)
    
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to validate hierarchical data for job_title '{job_title}': {e}", exc_info=True)
        raise HTTPException(500, f"Gagal validasi hierarchical data: {str(e)}")



def calculate_switch_permissions_from_job_title(
    job_title: Optional[str],
    region_id: Optional[str],
    branch_id: Optional[str],
    depo_id: Optional[str]
) -> dict[str, bool]:
    """
    Calculate switch and filter permissions dari ref_job_title (req_* fields).
    Database-driven, tidak ada hardcode. TIDAK ADA FALLBACK - akan raise error jika diluar rule.
    
    Rules (berdasarkan req_* fields di ref_job_title):
    - can_switch_region: req_region = False (jika req_region = True, tidak bisa switch)
    - can_switch_branch: req_branch = False (jika req_branch = True, tidak bisa switch)
    - can_switch_depo: req_depo = False (jika req_depo = True, tidak bisa switch)
    - Filter permissions are same as switch permissions
    
    Catatan:
    - Untuk ADMIN_HQ yang perlu bisa switch region/depo, pastikan di ref_job_title:
      req_region = False, req_branch = False, req_depo = False
    - Semua logika berdasarkan ref_job_title saja, tidak ada hardcode atau check permission terpisah
    
    Args:
        job_title: Job title code dari view_auth_session (harus ada, tidak boleh NULL)
        region_id: Region ID (tidak digunakan, hanya untuk dokumentasi)
        branch_id: Branch ID (tidak digunakan, hanya untuk dokumentasi)
        depo_id: Depo ID (tidak digunakan, hanya untuk dokumentasi)
        
    Returns:
        Dict with can_switch_region, can_switch_branch, can_switch_depo,
        can_filter_region, can_filter_branch, can_filter_depo
        
    Raises:
        ValueError: Jika job_title NULL atau tidak ditemukan di ref_job_title
        Exception: Jika query database error
    """
    if not job_title:
        raise ValueError("job_title tidak boleh NULL. User harus punya assignment aktif dengan role_level yang valid.")
    
    from app.core.config import settings
    from app.core.database import get_supabase_client
    from app.core.logger import logger
    
    supabase = get_supabase_client()
    if not supabase:
        raise ValueError("Database connection failed")
    
    # Query ref_job_title untuk get req_* fields
    jt_res = supabase.table("ref_job_title").select(
        "code, req_region, req_branch, req_depo"
    ).eq("code", job_title).eq("is_active", True).limit(1).execute()
    
    if not jt_res.data:
        error_msg = f"Job title '{job_title}' tidak ditemukan di ref_job_title atau tidak aktif. Pastikan ref_job_title sudah di-populate dengan code yang sesuai."
        logger.error(error_msg)
        raise ValueError(error_msg)
    
    req = jt_res.data[0]
    req_region = req.get('req_region', False)
    req_branch = req.get('req_branch', False)
    req_depo = req.get('req_depo', False)
    
    # Calculate switch permissions dari req_* fields (database-driven)
    # Jika req_* = True, berarti harus punya value spesifik, tidak bisa switch
    # Jika req_* = False, berarti tidak wajib punya value, bisa switch
    can_switch_region = not req_region
    can_switch_branch = not req_branch
    can_switch_depo = not req_depo
    
    return {
        "can_switch_region": can_switch_region,
        "can_switch_branch": can_switch_branch,
        "can_switch_depo": can_switch_depo,
        "can_filter_region": can_switch_region,  # Same as switch
        "can_filter_branch": can_switch_branch,  # Same as switch
        "can_filter_depo": can_switch_depo  # Same as switch
    }

# ========================================
# PERMISSION FUNCTIONS
# ========================================

def get_user_permissions(role_level: str, spv_authority_type: Optional[str] = None) -> List[str]:
    """
    Get permission list from ref_role_permission table based on role_level.
    Zero hardcode, zero fallback - semua dari database.
    
    Args:
        role_level: role_level dari master_slots (harus bisa di-mapping ke ref_job_title.code)
        spv_authority_type: Optional authority type untuk SPV (untuk future use)
        
    Returns:
        List of permission codes dari ref_permission
        
    Raises:
        ValueError: Jika role_level tidak ditemukan atau tidak ada permission
    """
    try:
        from app.core.config import settings
        from app.core.database import get_supabase_client
        from app.core.logger import logger
        
        supabase = get_supabase_client()
        if not supabase:
            raise ValueError("Database connection failed")
        
        # Step 1: Langsung query permissions dari ref_role_permission
        # role_level dari master_slots langsung digunakan sebagai role_code
        # Foreign key constraint di database akan handle validasi
        role_code = role_level
        
        # Query permissions langsung dari ref_role_permission
        perms_res = supabase.table("ref_role_permission").select("permission_code").eq("role_code", role_code).execute()
        
        if not perms_res.data:
            raise ValueError(
                f"role_code '{role_code}' (dari role_level '{role_level}') tidak memiliki permission di ref_role_permission. "
                f"Harap tambahkan data di ref_role_permission terlebih dahulu."
            )
        
        permissions = [p.get('permission_code') for p in perms_res.data if p.get('permission_code')]
        
        if not permissions:
            raise ValueError(f"role_code '{role_code}' tidak memiliki permission yang valid")
        
        # Special case: jika ada "*" berarti semua permission
        # CRITICAL: Jangan expand "*" menjadi semua permissions, biarkan "*" tetap ada
        # check_permission() sudah handle "*" sebagai wildcard yang grant semua permissions
        # Jika di-expand, token akan terlalu besar dan tidak efisien
        # Jadi kita return ["*"] saja, dan check_permission akan handle wildcard check
        if "*" in permissions:
            # Return ["*"] saja - check_permission() akan handle wildcard
            return ["*"]
        
        return permissions
        
    except ValueError:
        raise  # Re-raise ValueError as-is
    except Exception as e:
        logger.error(f"get_user_permissions failed for role_level {role_level}: {e}", exc_info=True)
        raise ValueError(f"Gagal mengambil permissions untuk role_level '{role_level}': {str(e)}")


def check_permission(user: TokenData, required_permission: str) -> bool:
    """
    Check if a user has a specific permission.
    SELALU cek dari database (user.permissions), tidak peduli RBAC_ENABLED.
    
    Args:
        user: TokenData object with user information
        required_permission: Permission string to check (e.g., "create", "delete")
        
    Returns:
        True if user has permission, False otherwise
        
    Note:
        - SELALU cek dari user.permissions (yang sudah di-load dari database saat login)
        - Wildcard "*" grants all permissions
        - RBAC_ENABLED hanya untuk logging/monitoring, tidak mempengaruhi permission check
    """
    if not user:
        logger.warning(f"[PERMISSION] check_permission: user is None")
        return False
    
    user_permissions = getattr(user, "permissions", None)
    if not user_permissions:
        logger.warning(f"[PERMISSION] check_permission: user.permissions is empty for user {getattr(user, 'login_code', 'unknown')}")
        return False
    
    # CRITICAL: Log untuk debugging
    login_code = getattr(user, 'login_code', 'unknown')
    logger.info(f"[PERMISSION] Checking permission '{required_permission}' for user {login_code}")
    logger.info(f"[PERMISSION] User permissions: {user_permissions} (type: {type(user_permissions)})")
    
    # Check for wildcard (admin has "*")
    # CRITICAL: "*" grants ALL permissions - this should always pass
    if "*" in user_permissions:
        logger.info(f"[PERMISSION] ✅ User {login_code} has wildcard '*', granting permission '{required_permission}'")
        return True
    
    # Check for specific permission
    has_permission = required_permission in user_permissions
    if has_permission:
        logger.info(f"[PERMISSION] ✅ User {login_code} has permission '{required_permission}'")
    else:
        logger.warning(f"[PERMISSION] ❌ User {login_code} does NOT have permission '{required_permission}'. Available: {user_permissions}")
    return has_permission


def require_permission(required_permission: str):
    """
    Decorator/dependency to require a specific permission for an endpoint.
    
    Usage:
        @app.post("/api/create-plan")
        async def create_plan(
            user: TokenData = Depends(get_current_user),
            _: bool = Depends(require_permission("create"))
        ):
            # Your code here
    
    Args:
        required_permission: Permission string required
        
    Returns:
        Dependency function
        
    Raises:
        HTTPException 403: If user doesn't have permission
    """
    async def permission_checker(user: TokenData = Depends(lambda: get_current_user)):
        if not check_permission(user, required_permission):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Permission denied. Required: {required_permission}"
            )
        return True
    
    return permission_checker


# ========================================
# AUTHENTICATION DEPENDENCY
# ========================================

async def get_current_user(
    credentials: HTTPAuthorizationCredentials = Depends(security)
) -> TokenData:
    """
    FastAPI dependency to get the current authenticated user from JWT token.
    
    This function:
    1. Extracts the Bearer token from Authorization header
    2. Decodes and validates the JWT token
    3. Returns the user data from token
    
    Usage:
        @app.get("/api/protected-route")
        async def protected_route(current_user: TokenData = Depends(get_current_user)):
            return {"user": current_user.full_name}
    
    Args:
        credentials: HTTP Bearer credentials (auto-extracted by FastAPI)
        
    Returns:
        TokenData object with current user information
        
    Raises:
        HTTPException 401: If token is missing, invalid, or expired
    """
    try:
        token = credentials.credentials
        logger.info(f"[AUTH] get_current_user: Extracting token (length: {len(token) if token else 0})")
        user = decode_access_token(token)
        logger.info(f"[AUTH] get_current_user: Token decoded successfully for user {user.login_code}")
        return user
    except HTTPException as e:
        logger.error(f"[AUTH] get_current_user: HTTPException - {e.status_code}: {e.detail}")
        raise
    except Exception as e:
        logger.error(f"[AUTH] get_current_user: Unexpected error - {type(e).__name__}: {str(e)}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid token",
            headers={"WWW-Authenticate": "Bearer"},
        )


async def get_current_user_optional(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(HTTPBearer(auto_error=False))
) -> Optional[TokenData]:
    """
    Optional authentication dependency.
    Returns None if no token is provided, otherwise validates and returns user.
    
    Useful for endpoints that can work with or without authentication.
    
    Args:
        credentials: Optional HTTP Bearer credentials
        
    Returns:
        TokenData if authenticated, None otherwise
    """
    if credentials is None:
        return None
    
    try:
        token = credentials.credentials
        user = decode_access_token(token)
        return user
    except HTTPException:
        return None


# ========================================
# ROLE VALIDATION
# ========================================

def validate_role_for_dashboard(role: str) -> bool:
    """
    Check if a role is allowed to access the web dashboard.
    
    SALESMAN users should use the mobile app, not the web dashboard.
    
    Args:
        role: User role string
        
    Returns:
        True if allowed, False if blocked
    """
    allowed_roles = ["ADMIN", "MANAGER", "SPV"]
    return role in allowed_roles


def validate_depo_access(
    user_depo: str, 
    user_role: str, 
    requested_depo: str
) -> bool:
    """
    Validate if a user can access a specific depo.
    
    Rules:
    - ADMIN with depo='ALL': Can access any depo
    - Others: Must match their assigned depo
    
    Args:
        user_depo: User's home_base_depo or assigned_depo_id
        user_role: User's role
        requested_depo: Depo being requested
        
    Returns:
        True if access allowed, False otherwise
    """
    # Roles with "admin.access_all" permission and depo='ALL' can access any depo
    # Database-driven: Check permission instead of hardcode role
    if can_access_all_regions(user_role) and user_depo == "ALL":
        return True
    
    # Others must match exactly
    return user_depo == requested_depo


# ========================================
# UTILITY FUNCTIONS
# ========================================

def log_login_attempt(
    login_code: str,
    success: bool,
    ip_address: Optional[str] = None,
    failure_reason: Optional[str] = None
):
    """
    Log login attempt (for audit trail).
    
    In production, this should write to auth_login_history table.
    For now, logs to application logger (file + console).
    
    Args:
        login_code: User's login code
        success: Whether login was successful
        ip_address: Optional IP address
        failure_reason: Optional reason for failure
    """
    status_str = "SUCCESS" if success else "FAILED"
    reason_str = f" - {failure_reason}" if failure_reason else ""
    
    logger.info(f"[AUTH] Login {status_str}: {login_code} from {ip_address or 'unknown'}{reason_str}")


def get_rbac_status() -> dict:
    """
    Get current RBAC configuration status.
    Useful for debugging and admin dashboard.
    
    Returns:
        Dictionary with RBAC configuration
    """
    return {
        "rbac_enabled": RBAC_ENABLED,
        "phase": "Phase 2 (Enforced)" if RBAC_ENABLED else "Phase 1 (Bypass)",
        "token_expire_hours": ACCESS_TOKEN_EXPIRE_HOURS,
        "algorithm": ALGORITHM
    }

