"""
Authentication Router
Handles all authentication-related endpoints
"""
from fastapi import APIRouter, HTTPException, Depends, Request
from starlette.requests import Request
from typing import Optional, Tuple, List, Dict, Any
import os
import re
import secrets
import string
from collections import Counter
from jose import jwt as jose_jwt

from app.auth import (
    create_access_token, 
    verify_password, 
    get_user_permissions, 
    get_current_user,
    check_permission,
    get_password_hash,
    validate_and_resolve_hierarchical_data,
    SECRET_KEY,
    ALGORITHM
)
from app.models.auth import (
    LoginRequest, 
    TokenResponse, 
    UserProfile,
    CreateAdminRequest,
    RegisterExistingEmployeeRequest,
    ResetPasswordRequest,
    MassMigrationRequest,
    MigrationStatusResponse
)
from app.core.config import settings
from app.core.logger import logger
from app.core.feature_flags import get_feature_flag
from app.core.supabase_singleton import supabase
from app.core.http_errors import safe_error_response
from app.core.rate_limit import limiter

# Initialize router
router = APIRouter(prefix="/api/auth", tags=["Authentication"])

# Initialize rate limiter
# Supabase client (process-wide singleton)

# Helper functions
def is_email_format(text: str) -> bool:
    """Check if input is email format"""
    pattern = r'^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$'
    return bool(re.match(pattern, text))

# REMOVED: map_role_level() function
# Sekarang langsung pakai role_level dari database, tidak perlu mapping
# Semua check menggunakan role_level langsung dari view_auth_session

# ========================================
# LOGIN HELPER FUNCTIONS (Refactored for Modularity)
# ========================================

def _authenticate_user(user_input: str, password: str) -> Dict[str, Any]:
    """
    Step 1-4: Authenticate user by validating input and verifying password.
    
    Args:
        user_input: Email or login_code from user
        password: Plain text password from user
        
    Returns:
        Dictionary containing user_data from view_auth_session
        
    Raises:
        HTTPException(401): If user not found or password incorrect
    """
    # Step 1: Deteksi apakah input adalah email
    is_email = is_email_format(user_input)
    
    # Step 2: Query dari view_auth_session
    if is_email:
        user_res = supabase.table("view_auth_session").select("*").eq("email", user_input).execute()
    else:
        user_res = supabase.table("view_auth_session").select("*").eq("login_code", user_input).execute()
    
    if not user_res.data:
        raise HTTPException(401, "Email/Login code atau password salah")
    
    user_data = user_res.data[0]
    
    # Log user data untuk debugging (tanpa password)
    # NOTE: role_level dari database mungkin None, jadi kita log keduanya
    # role_level yang sebenarnya akan di-set dari job_title di _extract_and_validate_user_data
    db_role_level = user_data.get('role_level')
    job_title = user_data.get('job_title')
    effective_role_level = job_title if job_title else db_role_level
    logger.info(f"[LOGIN] User data from view_auth_session: email={user_data.get('email')}, login_code={user_data.get('login_code')}, db_role_level={db_role_level}, job_title={job_title}, effective_role_level={effective_role_level}")
    
    # Step 3: Ambil email dari hasil lookup
    email_from_db = user_data.get('email')
    login_code_from_db = user_data.get('login_code')
    
    # Step 4: Verifikasi password
    password_text = user_data.get('password_text')
    if not password_text:
        raise HTTPException(401, "Email/Login code atau password salah")
    
    # Check if password is hashed (bcrypt format)
    is_hashed = password_text.startswith('$2b$') or password_text.startswith('$2a$') or password_text.startswith('$2y$')
    
    if is_hashed:
        if not verify_password(password, password_text):
            raise HTTPException(401, "Email/Login code atau password salah")
    else:
        # Plain text (backward compatibility)
        if password_text != password:
            raise HTTPException(401, "Email/Login code atau password salah")
    
    return user_data


def _extract_job_title(user_data: Dict[str, Any], login_code: str) -> str:
    """
    Extract job_title dari user_data. WAJIB ada, tidak ada fallback.
    
    Args:
        user_data: User data from view_auth_session
        login_code: User's login_code (untuk error message)
        
    Returns:
        job_title string
        
    Raises:
        HTTPException(400): Jika job_title tidak ditemukan
    """
    job_title = user_data.get('job_title')
    
    if not job_title:
        raise HTTPException(400, f"Data user tidak lengkap: job_title tidak ditemukan untuk login_code '{login_code}'. Pastikan user memiliki assignment aktif dengan job_title yang valid.")
    
    return job_title


def _extract_and_validate_user_data(user_data: Dict[str, Any]) -> Dict[str, Any]:
    """
    Step 5: Extract and validate user data from view_auth_session.
    
    Args:
        user_data: User data from view_auth_session
        
    Returns:
        Dictionary containing all extracted user data
        
    Raises:
        HTTPException(400): If required fields are missing
    """
    full_name = user_data.get('full_name')
    if not full_name:
        raise HTTPException(400, "Data user tidak lengkap: full_name tidak ditemukan")
    
    email_from_db = user_data.get('email')
    login_code_from_db = user_data.get('login_code')
    region_id = user_data.get('region_id')
    depo_id = user_data.get('depo_id')
    branch_id = user_data.get('branch_id')
    nik = user_data.get('nik')
    
    # Extract job_title (WAJIB, tidak ada fallback) - ini adalah source of truth
    job_title = _extract_job_title(user_data, login_code_from_db)
    
    # role_level = job_title (tidak ada fallback, langsung tetapkan)
    # CRITICAL: role_level dari database mungkin None, jadi kita selalu gunakan job_title
    role_level = job_title
    
    # Log untuk debugging
    if user_data.get('role_level') is None:
        logger.warning(f"[AUTH] role_level from database is None for user {login_code_from_db}, using job_title '{job_title}' as role_level")
    
    return {
        'email': email_from_db,
        'login_code': login_code_from_db,
        'full_name': full_name,
        'role_level': role_level,
        'region_id': region_id,
        'depo_id': depo_id,
        'branch_id': branch_id,
        'nik': nik,
        'job_title': job_title
    }


def _calculate_user_permissions(role_level: str, job_title: str) -> Tuple[List[str], Optional[str]]:
    """
    Step 6-7: Calculate user permissions and derive SPV authority type.
    
    Args:
        role_level: User's role_level from database (should be set from job_title in _extract_and_validate_user_data)
        job_title: User's job_title (resolved)
        
    Returns:
        Tuple of (permissions list, spv_authority_type)
        
    Raises:
        HTTPException(400): If role_level is None or empty
    """
    # CRITICAL: role_level should never be None at this point
    # It should have been set to job_title in _extract_and_validate_user_data
    if not role_level or role_level is None:
        logger.error(f"[AUTH] CRITICAL: role_level is None or empty! job_title={job_title}")
        # Fallback: use job_title as role_level (should have been done in _extract_and_validate_user_data)
        if job_title:
            logger.warning(f"[AUTH] Using job_title as role_level fallback: {job_title}")
            role_level = job_title
        else:
            raise HTTPException(400, "role_level tidak valid. Pastikan user memiliki job_title yang valid.")
    
    # Step 6: Langsung pakai role_level (tidak perlu mapping)
    role = role_level
    
    # Step 7: Determine permissions dari database
    # Derive SPV authority type from job_title if possible (best-effort)
    spv_authority_type = None
    try:
        jt_upper = str(job_title or "").upper()
        if "SPV" in jt_upper and "DEPO_FULL" in jt_upper:
            spv_authority_type = "DEPO_FULL"
        elif "SPV" in jt_upper and "TEAM_HIERARCHY" in jt_upper:
            spv_authority_type = "TEAM_HIERARCHY"
    except Exception:
        spv_authority_type = None
    
    try:
        logger.info(f"[AUTH] Getting permissions for role_level='{role_level}', job_title='{job_title}', spv_authority_type={spv_authority_type}")
        permissions = get_user_permissions(role_level, spv_authority_type)
        logger.info(f"[AUTH] Permissions loaded: {permissions}")
        
        # CRITICAL: Log jika permission "*" ditemukan
        if "*" in permissions:
            logger.info(f"[AUTH] ⭐ WILDCARD PERMISSION '*' DETECTED for role_level '{role_level}' - user will have ALL permissions")
        
    except ValueError as e:
        # If permissions not found, log error and raise HTTPException
        logger.error(f"[AUTH] Failed to get permissions for role_level '{role_level}': {e}")
        raise HTTPException(
            400, 
            f"Gagal mengambil permissions untuk role '{role_level}'. "
            f"Pastikan role '{role_level}' ada di ref_role_permission. "
            f"Error: {str(e)}"
        )
    
    return permissions, spv_authority_type


def _resolve_hierarchical_data_for_login(job_title: str, region_id: Optional[str], depo_id: Optional[str], branch_id: Optional[str]) -> Tuple[Optional[str], Optional[str]]:
    """
    Step 8: Validate and resolve hierarchical data (region_name, final_depo_id).
    
    Args:
        job_title: User's job_title (WAJIB, untuk validasi berdasarkan ref_job_title)
        region_id: User's region_id
        depo_id: User's depo_id
        branch_id: User's branch_id
        
    Returns:
        Tuple of (region_name, final_depo_id)
    """
    region_name, final_depo_id = validate_and_resolve_hierarchical_data(
        job_title, region_id, depo_id, branch_id
    )
    return region_name, final_depo_id


def _calculate_switch_permissions(job_title: str, region_id: Optional[str], branch_id: Optional[str], depo_id: Optional[str]) -> Dict[str, bool]:
    """
    Step 9: Calculate switch permissions from ref_job_title (database-driven).
    
    Args:
        job_title: User's job_title
        region_id: User's region_id
        branch_id: User's branch_id
        depo_id: User's depo_id
        
    Returns:
        Dictionary containing all switch permissions
        
    Raises:
        HTTPException(400): If job_title not found in ref_job_title
        HTTPException(500): If unexpected error occurs
    """
    from app.auth import calculate_switch_permissions_from_job_title
    
    try:
        switch_perms = calculate_switch_permissions_from_job_title(
            job_title, region_id, branch_id, depo_id
        )
        return {
            "can_switch_region": switch_perms["can_switch_region"],
            "can_switch_branch": switch_perms["can_switch_branch"],
            "can_switch_depo": switch_perms["can_switch_depo"],
            "can_filter_region": switch_perms["can_filter_region"],
            "can_filter_branch": switch_perms["can_filter_branch"],
            "can_filter_depo": switch_perms["can_filter_depo"]
        }
    except ValueError as e:
        # Error karena job_title NULL atau tidak ditemukan di ref_job_title
        logger.error(f"Failed to calculate switch permissions: {e}")
        raise HTTPException(400, f"Gagal menghitung switch permissions: {str(e)}")
    except Exception as e:
        # Error karena query database atau lainnya
        logger.error(f"Unexpected error calculating switch permissions: {e}", exc_info=True)
        raise HTTPException(500, f"Terjadi kesalahan sistem saat menghitung switch permissions: {str(e)}")


def _build_token_data(user_info: Dict[str, Any], permissions: List[str], spv_authority_type: Optional[str], 
                     region_name: Optional[str], final_depo_id: Optional[str], switch_perms: Dict[str, bool]) -> Dict[str, Any]:
    """
    Step 10-11: Build token data dictionary for JWT token creation.
    
    Args:
        user_info: Extracted user information
        permissions: User permissions list
        spv_authority_type: SPV authority type (if any)
        region_name: Resolved region name
        final_depo_id: Resolved final depo_id
        switch_perms: Switch permissions dictionary
        
    Returns:
        Dictionary containing all token data
        
    Raises:
        HTTPException(400): If user_id cannot be determined
    """
    # Step 10: Validasi user_id
    user_id = user_info.get('nik') if user_info.get('nik') else user_info.get('login_code')
    if not user_id:
        raise HTTPException(400, "Data user tidak lengkap: nik dan login_code tidak ditemukan")
    
    # Step 11: Build token data
    token_data = {
        "user_id": user_id,
        "login_code": user_info.get('login_code'),
        "email": user_info.get('email'),
        "role": user_info.get('role_level'),  # role = role_level
        "job_title": user_info.get('job_title'),
        "spv_authority_type": spv_authority_type,
        "full_name": user_info.get('full_name'),
        "depo_id": final_depo_id if final_depo_id else "ALL",
        "region": region_name,
        "region_id": user_info.get('region_id') if user_info.get('region_id') != "ALL" else None,
        "can_switch_region": switch_perms["can_switch_region"],
        "can_switch_branch": switch_perms["can_switch_branch"],
        "can_switch_depo": switch_perms["can_switch_depo"],
        "can_filter_region": switch_perms["can_filter_region"],
        "can_filter_branch": switch_perms["can_filter_branch"],
        "can_filter_depo": switch_perms["can_filter_depo"],
        "permissions": permissions
    }
    
    return token_data


def _build_user_profile(user_info: Dict[str, Any], permissions: List[str], spv_authority_type: Optional[str],
                        region_name: Optional[str], final_depo_id: Optional[str], switch_perms: Dict[str, bool]) -> UserProfile:
    """
    Step 12: Build UserProfile object.
    
    Args:
        user_info: Extracted user information
        permissions: User permissions list
        spv_authority_type: SPV authority type (if any)
        region_name: Resolved region name
        final_depo_id: Resolved final depo_id
        switch_perms: Switch permissions dictionary
        
    Returns:
        UserProfile object
    """
    user_id = user_info.get('nik') if user_info.get('nik') else user_info.get('login_code')
    
    user_profile = UserProfile(
        id=user_id,
        login_code=user_info.get('login_code'),
        full_name=user_info.get('full_name'),
        role=user_info.get('role_level'),  # role = role_level
        role_level=user_info.get('role_level'),
        job_title=user_info.get('job_title'),
        spv_authority_type=spv_authority_type,
        region=region_name,
        depo_id=final_depo_id if final_depo_id else "ALL",
        can_switch_region=switch_perms["can_switch_region"],
        can_switch_branch=switch_perms["can_switch_branch"],
        can_switch_depo=switch_perms["can_switch_depo"],
        can_filter_region=switch_perms["can_filter_region"],
        can_filter_branch=switch_perms["can_filter_branch"],
        can_filter_depo=switch_perms["can_filter_depo"],
        assigned_depo_ids=[final_depo_id] if final_depo_id and final_depo_id != "ALL" else [],
        permissions=permissions
    )
    
    return user_profile


def _build_login_response(access_token: str, user_profile: UserProfile) -> TokenResponse:
    """
    Step 12: Build base login response (TokenResponse).
    
    Args:
        access_token: JWT access token
        user_profile: UserProfile object
        
    Returns:
        TokenResponse object
    """
    return TokenResponse(
        access_token=access_token,
        token_type="bearer",
        user=user_profile
    )


def _filter_portal_apps(role_level: str, job_title: str) -> List[Dict[str, Any]]:
    """
    Filter portal apps based on user role and permissions.
    
    Args:
        role_level: User's role_level
        job_title: User's job_title
        
    Returns:
        List of filtered apps (empty if feature flag disabled or error)
    """
    portal_enabled = get_feature_flag("multi_app_portal_enabled", False)
    if not portal_enabled:
        return []
    
    try:
        # Get available apps for this user
        apps_res = supabase.table("sys_applications").select("*").eq("is_active", True).order("sort_order").execute()
        
        filtered_apps = []
        from app.auth import can_access_all_regions
        
        for app in (apps_res.data or []):
            allowed_roles = app.get("allowed_roles", [])
            
            # Database-driven: Check permission instead of hardcode role
            # Roles with "admin.access_all" can access all apps
            if can_access_all_regions(role_level):
                filtered_apps.append({
                    "id": str(app.get("id", "")),
                    "name": app.get("name", ""),
                    "url": app.get("url", ""),
                    "icon": app.get("icon", ""),
                    "description": app.get("description", "")
                })
            # Check if user role_level OR job_title is in allowed_roles
            elif role_level in allowed_roles or (job_title and job_title in allowed_roles):
                filtered_apps.append({
                    "id": str(app.get("id", "")),
                    "name": app.get("name", ""),
                    "url": app.get("url", ""),
                    "icon": app.get("icon", ""),
                    "description": app.get("description", "")
                })
        
        return filtered_apps
        
    except Exception as e:
        logger.warning(f"Failed to load apps for portal: {e}")
        return []  # Return empty list on error (backward compatible)


# ========================================
# ADMIN USER CREATION HELPER FUNCTIONS (Refactored for Single Responsibility)
# ========================================

def _validate_admin_user_input(nik: str, email: str, login_code: str) -> None:
    """
    Validate admin user input: check if employee, email, and login_code already exist.
    
    Args:
        nik: Employee NIK
        email: Employee email
        login_code: Login code (slot_id)
        
    Raises:
        HTTPException(400): If employee, email, or login_code already exists
    """
    # Check if employee already exists
    emp_check = supabase.table("master_employee").select("nik").eq("nik", nik).execute()
    if emp_check.data:
        raise HTTPException(400, f"Employee dengan NIK {nik} sudah ada")
    
    # Check if email already exists
    email_check = supabase.table("master_employee").select("email").eq("email", email).execute()
    if email_check.data:
        raise HTTPException(400, f"Email {email} sudah terdaftar")
    
    # Check if login_code already exists in master_slots
    try:
        slot_check = supabase.table("view_auth_session").select("login_code").eq("login_code", login_code).execute()
        if slot_check.data:
            raise HTTPException(400, f"Login code {login_code} sudah terdaftar")
    except Exception as check_err:
        # Jika view_auth_session tidak bisa diakses, coba query master_slots langsung
        try:
            slot_check = supabase.table("master_slots").select("slot_id").eq("slot_id", login_code).execute()
            if slot_check.data:
                raise HTTPException(400, f"Login code {login_code} sudah terdaftar")
        except HTTPException:
            raise
        except Exception:
            logger.warning(f"Could not check login_code uniqueness: {check_err}")


def _create_admin_employee(nik: str, full_name: str, email: str, hashed_password: str) -> None:
    """
    Create admin employee in master_employee table.
    
    Args:
        nik: Employee NIK
        full_name: Employee full name
        email: Employee email
        hashed_password: Hashed password
        
    Raises:
        HTTPException(400): If NIK or email already exists
        HTTPException(500): If employee creation fails
    """
    # Check if NIK already exists
    existing = supabase.table("master_employee").select("nik").eq("nik", nik).execute()
    if existing.data:
        raise HTTPException(400, f"Employee dengan NIK {nik} sudah ada")
    
    # ✅ Check if email already exists (UNIQUE constraint)
    if email:
        existing_email = supabase.table("master_employee").select("nik").eq("email", email).execute()
        if existing_email.data:
            raise HTTPException(400, f"Email {email} sudah digunakan oleh employee lain")
    
    emp_data = {
        "nik": nik,
        "full_name": full_name,
        "email": email,
        "password_text": hashed_password
    }
    
    try:
        emp_res = supabase.table("master_employee").insert(emp_data).execute()
        if not emp_res.data:
            raise HTTPException(500, "Gagal membuat employee")
    except Exception as db_error:
        error_msg = str(db_error).lower()
        # Handle database constraint violations
        if "unique" in error_msg and "email" in error_msg:
            raise HTTPException(400, f"Email {email} sudah digunakan oleh employee lain")
        elif "unique" in error_msg and "nik" in error_msg:
            raise HTTPException(400, f"NIK {nik} sudah ada")
        else:
            logger.error(f"Database error creating admin employee: {db_error}", exc_info=True)
            raise HTTPException(500, f"Gagal membuat employee: {str(db_error)}")


def _create_admin_slot(login_code: str, region_id: Optional[str], depo_id: Optional[str], branch_id: Optional[str], nik: str) -> None:
    """
    Create admin slot in master_slots table with rollback on failure.
    
    Args:
        login_code: Login code (slot_id)
        region_id: Optional region ID
        depo_id: Optional depo ID
        branch_id: Optional branch ID
        nik: Employee NIK (for rollback)
        
    Raises:
        HTTPException(500): If slot creation fails (employee will be rolled back)
    """
    slot_data = {
        "slot_id": login_code,
        "role_level": "ADMIN",
        "region_id": region_id,
        "depo_id": depo_id,
        "branch_id": branch_id,
        "div_sls": "ADMIN",
        "is_active": True
    }
    try:
        slot_res = supabase.table("master_slots").insert(slot_data).execute()
        if not slot_res.data:
            # Rollback: delete employee
            _rollback_admin_creation(nik, login_code, rollback_slot=False)
            raise HTTPException(500, "Gagal membuat slot: tidak ada data yang dikembalikan")
    except HTTPException:
        raise
    except Exception as slot_err:
        error_msg = str(slot_err)
        # Rollback: delete employee
        _rollback_admin_creation(nik, login_code, rollback_slot=False)
        raise HTTPException(500, f"Gagal membuat slot: {error_msg}")


def _create_admin_assignment(nik: str, login_code: str) -> None:
    """
    Create admin assignment in master_assignment table with rollback on failure.
    
    Args:
        nik: Employee NIK
        login_code: Login code (slot_id)
        
    Raises:
        HTTPException(500): If assignment creation fails (employee and slot will be rolled back)
    """
    assign_data = {
        "nik": nik,
        "slot_id": login_code,
        "is_active": True
    }
    try:
        assign_res = supabase.table("master_assignment").insert(assign_data).execute()
        if not assign_res.data:
            # Rollback: delete employee dan slot
            _rollback_admin_creation(nik, login_code, rollback_slot=True)
            raise HTTPException(500, "Gagal membuat assignment")
    except HTTPException:
        raise
    except Exception as assign_err:
        # Rollback: delete employee dan slot
        _rollback_admin_creation(nik, login_code, rollback_slot=True)
        logger.error(f"Failed to create assignment for NIK {nik}, slot {login_code}: {assign_err}", exc_info=True)
        raise HTTPException(500, f"Gagal membuat assignment: {str(assign_err)}")


def _rollback_admin_creation(nik: str, login_code: str, rollback_slot: bool = True) -> None:
    """
    Rollback admin user creation by deleting employee and optionally slot.
    
    Args:
        nik: Employee NIK to delete
        login_code: Login code (slot_id) to delete
        rollback_slot: Whether to also delete the slot (default: True)
    """
    try:
        supabase.table("master_employee").delete().eq("nik", nik).execute()
        if rollback_slot:
            try:
                supabase.table("master_slots").delete().eq("slot_id", login_code).execute()
            except Exception as rollback_err:
                logger.warning(f"Rollback failed: Could not delete slot {login_code}: {rollback_err}")
    except Exception as rollback_err:
        logger.warning(f"Rollback failed: Could not delete employee {nik} and slot {login_code}: {rollback_err}")


def _add_portal_apps_to_response(response_data: TokenResponse, filtered_apps: List[Dict[str, Any]]) -> Dict[str, Any]:
    """
    Add portal apps information to login response.
    
    Args:
        response_data: Base TokenResponse object
        filtered_apps: List of filtered apps
        
    Returns:
        Dictionary with portal apps added (or original response if no apps)
    """
    if not filtered_apps:
        return response_data
    
    portal_redirect = get_feature_flag("portal_redirect_enabled", False)
    
    # Convert TokenResponse to dict and add app info
    response_dict = response_data.model_dump()
    response_dict["available_apps"] = filtered_apps
    response_dict["should_redirect_to_portal"] = (
        portal_redirect and 
        len(filtered_apps) > 1
    )
    
    # If only 1 app, suggest direct redirect
    if len(filtered_apps) == 1:
        response_dict["default_app_url"] = filtered_apps[0]["url"]
    
    return response_dict

# ========================================
# AUTH ENDPOINTS
# ========================================

@router.get("/regions")
@limiter.limit(f"{settings.rate_limit_per_minute}/minute")
def get_regions(request: Request, current_user = Depends(get_current_user)):
    """
    Get list of regions with depo count.
    Requires data.view permission.
    """
    if not check_permission(current_user, "data.view"):
        raise HTTPException(403, "Permission denied. Required: data.view")
    
    try:
        # Use supabase singleton
        # Get all regions from master_regions
        regions_res = supabase.table("master_regions").select("region_id, region_name").execute()
        if not regions_res.data:
            logger.warning("No regions found in master_regions table")
            return {"status": "success", "regions": []}
        
        # Get depo count per region from master_depos
        # master_depos tidak punya region_id langsung, harus via branch_id -> master_branches.region_id
        depo_counts = {}
        try:
            # Step 1: Get all depos with branch_id
            depos_res = supabase.table("master_depos").select("depo_id, branch_id").execute()
            
            if depos_res.data and len(depos_res.data) > 0:
                # Step 2: Get all branches with region_id
                branch_ids = [d.get('branch_id') for d in depos_res.data if d.get('branch_id')]
                if branch_ids:
                    branches_res = supabase.table("master_branches").select("branch_id, region_id").in_("branch_id", branch_ids).execute()
                    
                    # Step 3: Create branch_id -> region_id mapping
                    branch_to_region = {b.get('branch_id'): b.get('region_id') for b in (branches_res.data or []) if b.get('branch_id') and b.get('region_id')}
                    
                    # Step 4: Count depos per region
                    region_ids = [branch_to_region.get(d.get('branch_id')) for d in depos_res.data if d.get('branch_id') and branch_to_region.get(d.get('branch_id'))]
                    depo_counts = Counter(region_ids)
        except Exception as depo_err:
            logger.warning(f"Could not fetch depo counts: {depo_err}")
            depo_counts = {}
        
        # Combine region data with depo count
        regions = []
        for region in regions_res.data:
            region_id = region.get('region_id')
            region_name = region.get('region_name')
            if not region_id or not region_name:
                continue  # Skip invalid data
            
            # Handle Counter object (has .get() method) or dict
            if isinstance(depo_counts, Counter):
                depo_count = depo_counts.get(region_id, 0)
            elif isinstance(depo_counts, dict):
                depo_count = depo_counts.get(region_id, 0)
            else:
                depo_count = 0
                
            regions.append({
                "region_id": region_id,
                "region_name": region_name,
                "depo_count": depo_count
            })
        
        # Sort by region_name
        regions.sort(key=lambda x: x.get('region_name', ''))
        
        return {"status": "success", "regions": regions}
    
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"get_regions failed: {e}", exc_info=True)
        raise HTTPException(500, f"Failed to load regions: {str(e)}")


@router.get("/branches")
@limiter.limit(f"{settings.rate_limit_per_minute}/minute")
def get_branches(
    request: Request,
    region_id: Optional[str] = None,
    depo_id: Optional[str] = None,
    current_user = Depends(get_current_user)
):
    """
    Get list of branches from master_branches, optionally filtered by region_id or depo_id.
    Requires data.view permission.
    """
    if not check_permission(current_user, "data.view"):
        raise HTTPException(403, "Permission denied. Required: data.view")
    
    try:
        query = supabase.table("master_branches").select("branch_id, branch_name, region_id")
        
        # Filter by region_id if provided
        if region_id:
            query = query.eq("region_id", region_id)
        
        branches_res = query.execute()
        
        if not branches_res.data:
            logger.warning("No branches found in master_branches table")
            return {"status": "success", "branches": []}
        
        # Jika filter by depo_id, perlu filter melalui master_depos
        branch_ids_to_include = None
        if depo_id:
            try:
                depos_res = supabase.table("master_depos").select("branch_id").eq("depo_id", depo_id).execute()
                if depos_res.data:
                    branch_ids_to_include = set(d.get('branch_id') for d in depos_res.data if d.get('branch_id'))
            except Exception as filter_err:
                logger.warning(f"Could not filter branches by depo_id: {filter_err}")
        
        branches = []
        for branch in branches_res.data:
            branch_id = branch.get('branch_id')
            branch_name = branch.get('branch_name')
            if not branch_id:
                continue
            
            # Apply depo_id filter jika ada
            if branch_ids_to_include is not None and branch_id not in branch_ids_to_include:
                continue
            
            branches.append({
                "branch_id": branch_id,
                "branch_name": branch_name or branch_id,
                "region_id": branch.get('region_id')
            })
        
        # Sort by branch_id
        branches.sort(key=lambda x: x.get('branch_id', ''))
        
        return {"status": "success", "branches": branches}
    
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"get_branches failed: {e}", exc_info=True)
        raise HTTPException(500, f"Failed to load branches: {str(e)}")


@router.get("/depos")
@limiter.limit(f"{settings.rate_limit_per_minute}/minute")
def get_depos_by_region(
    request: Request,
    region: Optional[str] = None,
    branch_id: Optional[str] = None,
    current_user = Depends(get_current_user)
):
    """
    Get list of depos.
    Can filter by region (region_name) or branch_id.
    If both provided, branch_id takes precedence.
    Requires data.view permission.
    """
    if not check_permission(current_user, "data.view"):
        raise HTTPException(403, "Permission denied. Required: data.view")
    
    try:
        depos_res = None
        
        if branch_id:
            # Filter by branch_id directly, only active depos
            depos_res = supabase.table("master_depos").select("depo_id, depo_name, branch_id").eq("branch_id", branch_id).eq("is_active", True).execute()
        elif region:
            # Filter by region (region_name)
            # First, get region_id from master_regions by region_name
            region_res = supabase.table("master_regions").select("region_id").eq("region_name", region).limit(1).execute()
            if not region_res.data:
                raise HTTPException(404, f"Region '{region}' tidak ditemukan di database")
            
            region_id = region_res.data[0].get('region_id')
            if not region_id:
                raise HTTPException(400, f"Region '{region}' tidak memiliki region_id")
            
            # Get branch_ids from master_branches that belong to this region
            branches_res = supabase.table("master_branches").select("branch_id").eq("region_id", region_id).execute()
            if not branches_res.data:
                return {"status": "success", "depos": []}
            
            branch_ids = [b.get('branch_id') for b in branches_res.data if b.get('branch_id')]
            if not branch_ids:
                return {"status": "success", "depos": []}
            
            # Get depos by branch_id (master_depos has branch_id, not region_id), only active depos
            depos_res = supabase.table("master_depos").select("depo_id, depo_name, branch_id").in_("branch_id", branch_ids).eq("is_active", True).execute()
        else:
            # No filter - return all active depos (not recommended for large datasets)
            depos_res = supabase.table("master_depos").select("depo_id, depo_name, branch_id").eq("is_active", True).limit(1000).execute()
        
        if not depos_res or not depos_res.data:
            return {"status": "success", "depos": []}
        
        # Format response
        depos = []
        for depo in depos_res.data:
            depos.append({
                "depo_id": depo.get('depo_id'),
                "depo_name": depo.get('depo_name'),
                "branch_id": depo.get('branch_id')
            })
        
        depos = sorted(depos, key=lambda x: (x.get('depo_name', ''), x.get('depo_id', '')))
        
        return {"status": "success", "depos": depos}
    
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"get_depos_by_region failed: {e}", exc_info=True)
        raise HTTPException(500, f"Failed to load depos: {str(e)}")


@router.post("/login")
@limiter.limit(f"{settings.rate_limit_login_per_minute}/minute")
def login(request: Request, payload: LoginRequest):
    """Authenticate user using email or login_code from view_auth_session. REFACTORED: Now uses modular helper functions."""
    try:
        user_data = _authenticate_user(payload.user_input.strip(), payload.password)
        user_info = _extract_and_validate_user_data(user_data)
        permissions, spv_authority_type = _calculate_user_permissions(user_info['role_level'], user_info['job_title'])
        region_name, final_depo_id = _resolve_hierarchical_data_for_login(
            user_info['job_title'], user_info.get('region_id'), user_info.get('depo_id'), user_info.get('branch_id')
        )
        switch_perms = _calculate_switch_permissions(
            user_info['job_title'], user_info.get('region_id'), user_info.get('branch_id'), user_info.get('depo_id')
        )
        token_data = _build_token_data(user_info, permissions, spv_authority_type, region_name, final_depo_id, switch_perms)
        logger.info(f"[LOGIN] Token data built with permissions: {token_data.get('permissions', [])}")
        access_token = create_access_token(token_data)
        logger.info(f"[LOGIN] Access token created successfully for user {user_info.get('login_code')}")
        user_profile = _build_user_profile(user_info, permissions, spv_authority_type, region_name, final_depo_id, switch_perms)
        response_data = _build_login_response(access_token, user_profile)
        filtered_apps = _filter_portal_apps(user_info['role_level'], user_info['job_title'])
        if filtered_apps:
            response_data = _add_portal_apps_to_response(response_data, filtered_apps)
        return response_data
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Login failed for user: {payload.user_input}", exc_info=True)
        raise safe_error_response("Login failed", 500, str(e))


@router.get("/me")
@limiter.limit(f"{settings.rate_limit_per_minute}/minute")
def get_current_user_info(
    request: Request,
    current_user = Depends(get_current_user)
):
    """Get current user information from view_auth_session - Zero fallback, zero hardcode"""
    login_code = current_user.login_code
    if not login_code:
        raise HTTPException(400, "Login code tidak ditemukan di token")
    
    # Get email from token payload
    email = None
    try:
        auth_header = request.headers.get("Authorization", "")
        if auth_header.startswith("Bearer "):
            token = auth_header.split(" ")[1]
            payload = jose_jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
            email = payload.get("email")
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to extract email from token: {e}", exc_info=True)
        raise HTTPException(500, f"Gagal memproses token: {str(e)}")
    
    # Query from view_auth_session
    user_res = None
    if email:
        try:
            user_res = supabase.table("view_auth_session").select("*").eq("email", email).execute()
        except Exception as e:
            logger.error(f"Query by email failed: {e}", exc_info=True)
            raise HTTPException(500, f"Gagal query database: {str(e)}")
    
    if not user_res or not user_res.data:
        try:
            user_res = supabase.table("view_auth_session").select("*").eq("login_code", login_code).execute()
        except Exception as e:
            logger.error(f"Query by login_code failed: {e}", exc_info=True)
            raise HTTPException(500, f"Gagal query database: {str(e)}")
    
    if not user_res.data:
        raise HTTPException(404, f"User dengan login_code '{login_code}' tidak ditemukan di view_auth_session")
    
    user_data = user_res.data[0]
    
    # Validasi data wajib
    full_name = user_data.get('full_name')
    if not full_name:
        raise HTTPException(400, "Data user tidak lengkap: full_name tidak ditemukan")
    
    region_id = user_data.get('region_id')
    depo_id = user_data.get('depo_id')
    branch_id = user_data.get('branch_id')
    nik = user_data.get('nik')
    email_from_db = user_data.get('email')
    login_code_from_db = user_data.get('login_code')
    job_title = user_data.get('job_title')  # ✅ Ambil langsung dari field job_title (WAJIB, tidak boleh NULL)
    
    # Validasi: job_title wajib ada (WAJIB, tidak ada fallback)
    if not job_title:
        raise HTTPException(400, "Data user tidak lengkap: job_title tidak ditemukan. User harus punya assignment aktif dengan job_title yang valid.")
    
    # CRITICAL: role_level SELALU di-set dari job_title, bukan dari database field role_level
    # Ini adalah source of truth - job_title menentukan role_level
    role_level = job_title
    
    # Log user data untuk debugging (setelah role_level di-set dari job_title)
    db_role_level = user_data.get('role_level')  # Hanya untuk logging, tidak digunakan
    logger.info(f"[AUTH/ME] User data from view_auth_session: email={email_from_db}, login_code={login_code_from_db}, db_role_level={db_role_level}, job_title={job_title}, effective_role_level={role_level}")
    
    # Langsung pakai role_level (yang sudah di-set dari job_title)
    role = role_level
    region_name, final_depo_id = validate_and_resolve_hierarchical_data(
        job_title, region_id, depo_id, branch_id
    )
    
    # Determine permissions
    spv_authority_type = None
    permissions = get_user_permissions(role_level, spv_authority_type)
    
    # Determine switch permissions dari ref_job_title (database-driven)
    # TIDAK ADA FALLBACK - akan raise error jika diluar rule
    from app.auth import calculate_switch_permissions_from_job_title
    try:
        switch_perms = calculate_switch_permissions_from_job_title(
            job_title, region_id, branch_id, depo_id
        )
        can_switch_region = switch_perms["can_switch_region"]
        can_switch_branch = switch_perms["can_switch_branch"]
        can_switch_depo = switch_perms["can_switch_depo"]
        can_filter_region = switch_perms["can_filter_region"]
        can_filter_branch = switch_perms["can_filter_branch"]
        can_filter_depo = switch_perms["can_filter_depo"]
    except ValueError as e:
        # Error karena job_title NULL atau tidak ditemukan di ref_job_title
        logger.error(f"Failed to calculate switch permissions: {e}")
        raise HTTPException(400, f"Gagal menghitung switch permissions: {str(e)}")
    except Exception as e:
        # Error karena query database atau lainnya
        logger.error(f"Unexpected error calculating switch permissions: {e}", exc_info=True)
        raise HTTPException(500, f"Terjadi kesalahan sistem saat menghitung switch permissions: {str(e)}")
    
    # User ID
    user_id = nik if nik else login_code_from_db
    if not user_id:
        raise HTTPException(400, "Data user tidak lengkap: nik dan login_code tidak ditemukan")
    
    # Return data
    return {
        "status": "success",
        "user": {
            "id": user_id,
            "login_code": login_code_from_db,
            "full_name": full_name,
            "role": role,
            "role_level": role_level,
            "depo_id": final_depo_id if final_depo_id else "ALL",
            "region": region_name,
            "region_id": region_id,
            "email": email_from_db if email_from_db else "",
            "nik": nik,
            "can_switch_region": can_switch_region,
            "can_switch_branch": can_switch_branch,
            "can_switch_depo": can_switch_depo,
            "can_filter_region": can_filter_region,
            "can_filter_branch": can_filter_branch,
            "can_filter_depo": can_filter_depo,
            "permissions": permissions
        }
    }


@router.post("/create-admin")
@limiter.limit(f"{settings.rate_limit_per_minute}/minute")
def create_admin_user(
    request: Request,
    payload: CreateAdminRequest,
    current_user = Depends(get_current_user)
):
    """
    Create new admin user dengan password hashing.
    Endpoint ini untuk setup awal admin user.
    Requires admin.migrate permission.
    REFACTORED: Now uses modular helper functions for better maintainability.
    """
    if not check_permission(current_user, "admin.migrate"):
        raise HTTPException(403, "Permission denied. Required: admin.migrate")
    
    try:
        # Hash password
        hashed_password = get_password_hash(payload.password)
        
        # Validate input
        _validate_admin_user_input(payload.nik, payload.email, payload.login_code)
        
        # Create employee
        _create_admin_employee(payload.nik, payload.full_name, payload.email, hashed_password)
        
        # Create slot (with rollback on failure)
        _create_admin_slot(payload.login_code, payload.region_id, payload.depo_id, payload.branch_id, payload.nik)
        
        # Create assignment (with rollback on failure)
        _create_admin_assignment(payload.nik, payload.login_code)
        
        return {
            "status": "success",
            "message": f"Admin user {payload.full_name} berhasil dibuat",
            "user": {
                "nik": payload.nik,
                "email": payload.email,
                "login_code": payload.login_code,
                "full_name": payload.full_name
            }
        }
    
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"create_admin_user failed: {e}", exc_info=True)
        raise safe_error_response("Gagal membuat admin user", 500, str(e))


@router.post("/register-existing")
@limiter.limit(f"{settings.rate_limit_per_minute}/minute")
def register_existing_employee(
    request: Request,
    payload: RegisterExistingEmployeeRequest,
    current_user = Depends(get_current_user)
):
    """
    Register existing employee (NIK sudah ada) ke Supabase Auth (auth.users).
    TIDAK mengubah master_slots, hanya mendaftarkan ke auth.users dan app_users.
    Requires admin.migrate permission.
    """
    if not check_permission(current_user, "admin.migrate"):
        raise HTTPException(403, "Permission denied. Required: admin.migrate")
    
    try:
        # Step 1: Check if employee exists
        emp_res = supabase.table("master_employee").select("nik, full_name, email").eq("nik", payload.nik).execute()
        if not emp_res.data:
            raise HTTPException(404, f"Employee dengan NIK {payload.nik} tidak ditemukan")
        
        emp_data = emp_res.data[0]
        emp_full_name = emp_data.get('full_name')
        emp_email = emp_data.get('email')
        
        if not emp_email:
            raise HTTPException(400, f"Employee dengan NIK {payload.nik} tidak memiliki email. Email diperlukan untuk Supabase Auth.")
        
        # Step 2: Check if user already exists in auth.users
        service_role_key = settings.supabase_service_key or settings.supabase_key
        from supabase import create_client as create_supabase_client
        admin_supabase = create_supabase_client(settings.supabase_url, service_role_key)
        
        auth_user_id = None
        try:
            users_list = admin_supabase.auth.admin.list_users()
            for user in users_list.users:
                if user.email == emp_email:
                    auth_user_id = user.id
                    logger.info(f"User sudah ada di auth.users dengan ID: {auth_user_id}")
                    break
        except Exception as list_err:
            logger.warning(f"Could not list users: {list_err}")
        
        # Step 3: Create user di Supabase Auth (auth.users) jika belum ada
        if not auth_user_id:
            try:
                auth_response = admin_supabase.auth.admin.create_user({
                    "email": emp_email,
                    "password": payload.password,
                    "email_confirm": True,
                    "user_metadata": {
                        "full_name": emp_full_name,
                        "nik": payload.nik
                    }
                })
                
                if not auth_response.user:
                    raise HTTPException(500, "Gagal membuat user di Supabase Auth")
                
                auth_user_id = auth_response.user.id
                logger.info(f"User berhasil dibuat di auth.users dengan ID: {auth_user_id}")
                
            except Exception as create_auth_err:
                error_msg = str(create_auth_err)
                if "already registered" in error_msg.lower() or "already exists" in error_msg.lower() or "duplicate" in error_msg.lower():
                    try:
                        users_list = admin_supabase.auth.admin.list_users()
                        for user in users_list.users:
                            if user.email == emp_email:
                                auth_user_id = user.id
                                break
                    except Exception as list_err:
                        logger.warning(f"Failed to list users for rollback check: {list_err}")
                
                if not auth_user_id:
                    raise HTTPException(500, f"Gagal membuat user di Supabase Auth: {error_msg}")
        
        # Step 4: Hash password untuk master_employee
        hashed_password = get_password_hash(payload.password)
        
        # Step 5: Update password di master_employee
        try:
            supabase.table("master_employee").update({
                "password_text": hashed_password
            }).eq("nik", payload.nik).execute()
        except Exception as update_err:
            logger.warning(f"Could not update password di master_employee: {update_err}")
        
        # Step 6: Create atau update entry di app_users
        try:
            app_user_check = supabase.table("app_users").select("id").eq("id", auth_user_id).execute()
            
            if app_user_check.data:
                try:
                    supabase.table("app_users").update({
                        "system_email": emp_email,
                        "username_login": payload.login_code,
                        "role": "ADMIN",
                        "status": "ACTIVE"
                    }).eq("id", auth_user_id).execute()
                    logger.info(f"Updated existing app_users entry untuk {auth_user_id}")
                except Exception as update_app_err:
                    logger.warning(f"Could not update app_users: {update_app_err}")
            else:
                app_user_data = {
                    "id": auth_user_id,
                    "system_email": emp_email,
                    "username_login": payload.login_code,
                    "role": "ADMIN",
                    "status": "ACTIVE"
                }
                try:
                    app_user_res = supabase.table("app_users").insert(app_user_data).execute()
                    if not app_user_res.data:
                        logger.warning(f"Could not create app_users entry, but auth user created")
                except Exception as app_user_err:
                    logger.warning(f"Could not create app_users entry: {app_user_err}")
        except Exception as app_user_check_err:
            logger.warning(f"Could not check app_users: {app_user_check_err}")
        
        return {
            "status": "success",
            "message": f"Employee {emp_full_name} (NIK: {payload.nik}) berhasil didaftarkan ke Supabase Auth",
            "user": {
                "nik": payload.nik,
                "full_name": emp_full_name,
                "email": emp_email,
                "auth_user_id": auth_user_id,
                "login_code": payload.login_code
            }
        }
    
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"register_existing_employee failed: {e}", exc_info=True)
        raise safe_error_response("Gagal mendaftarkan employee ke Supabase Auth", 500, str(e))


@router.post("/reset-password")
@limiter.limit(f"{settings.rate_limit_per_minute}/minute")
def reset_password(
    request: Request,
    payload: ResetPasswordRequest,
    current_user = Depends(get_current_user)
):
    """
    Reset password untuk employee dan migrate ke Supabase Auth.
    Hanya ADMIN_HQ yang bisa akses (permission: employee.reset_password).
    """
    try:
        # Check permission
        if not check_permission(current_user, "employee.reset_password"):
            raise HTTPException(403, "Permission denied. Required: employee.reset_password")
        
        # Get employee data
        emp_res = supabase.table("master_employee").select("nik, full_name, email, auth_migrated, auth_user_id").eq("nik", payload.nik).execute()
        if not emp_res.data:
            raise HTTPException(404, f"Employee dengan NIK {payload.nik} tidak ditemukan")
        
        emp_data = emp_res.data[0]
        emp_email = emp_data.get('email')
        emp_full_name = emp_data.get('full_name', 'Unknown')
        
        if not emp_email:
            raise HTTPException(400, f"Employee dengan NIK {payload.nik} tidak memiliki email. Email diperlukan untuk Supabase Auth.")
        
        # Hash password
        hashed_password = get_password_hash(payload.new_password)
        
        # Update password di master_employee
        supabase.table("master_employee").update({
            "password_text": hashed_password
        }).eq("nik", payload.nik).execute()
        
        # Migrate ke Supabase Auth jika diperlukan
        auth_user_id = emp_data.get('auth_user_id')
        if payload.force_migrate or not auth_user_id:
            service_role_key = settings.supabase_service_key or settings.supabase_key
            from supabase import create_client as create_supabase_client
            admin_supabase = create_supabase_client(settings.supabase_url, service_role_key)
            
            if auth_user_id:
                try:
                    admin_supabase.auth.admin.update_user_by_id(
                        auth_user_id,
                        {"password": payload.new_password}
                    )
                    logger.info(f"Updated password untuk user {auth_user_id}")
                except Exception as update_err:
                    logger.warning(f"Could not update password di Supabase Auth: {update_err}")
            else:
                try:
                    auth_response = admin_supabase.auth.admin.create_user({
                        "email": emp_email,
                        "password": payload.new_password,
                        "email_confirm": True,
                        "user_metadata": {
                            "full_name": emp_full_name,
                            "nik": payload.nik
                        }
                    })
                    
                    if auth_response.user:
                        auth_user_id = auth_response.user.id
                        supabase.table("master_employee").update({
                            "auth_user_id": auth_user_id,
                            "auth_migrated": True
                        }).eq("nik", payload.nik).execute()
                        logger.info(f"User berhasil dibuat di Supabase Auth dengan ID: {auth_user_id}")
                except Exception as create_err:
                    error_msg = str(create_err)
                    logger.error(f"Gagal membuat user di Supabase Auth: {error_msg}")
        
        return {
            "status": "success",
            "message": f"Password untuk {emp_full_name} (NIK: {payload.nik}) berhasil di-reset",
            "nik": payload.nik,
            "email": emp_email,
            "auth_user_id": auth_user_id
        }
    
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"reset_password failed: {e}", exc_info=True)
        raise HTTPException(500, f"Failed to reset password: {str(e)}")


@router.post("/mass-migrate")
@limiter.limit(f"{settings.rate_limit_per_minute}/minute")
def mass_migrate(
    request: Request,
    payload: MassMigrationRequest,
    current_user = Depends(get_current_user)
):
    """
    Migrate multiple users ke Supabase Auth dalam batch.
    Hanya ADMIN_HQ yang bisa akses (permission: employee.reset_password).
    
    Optimized untuk handle 2000+ users dengan batch processing.
    """
    try:
        # Check permission
        if not check_permission(current_user, "employee.reset_password"):
            raise HTTPException(403, "Permission denied. Required: employee.reset_password")
        
        total_niks = len(payload.nik_list)
        logger.info(f"[MASS-MIGRATE] Starting migration for {total_niks} employees")
        logger.info(f"[MASS-MIGRATE] Force reset: {payload.force_reset}, Dry run: {payload.dry_run}")
        
        # Batch processing: Query employees in chunks (Supabase has limit on IN clause)
        BATCH_SIZE = 500  # Process 500 NIKs at a time
        all_employees = []
        
        for i in range(0, total_niks, BATCH_SIZE):
            batch_niks = payload.nik_list[i:i + BATCH_SIZE]
            logger.info(f"[MASS-MIGRATE] Fetching employees batch {i//BATCH_SIZE + 1}/{(total_niks + BATCH_SIZE - 1)//BATCH_SIZE} ({len(batch_niks)} NIKs)")
            
            try:
                employees_res = supabase.table("master_employee").select("nik, full_name, email, auth_migrated, auth_user_id").in_("nik", batch_niks).execute()
                if employees_res.data:
                    all_employees.extend(employees_res.data)
                    logger.info(f"[MASS-MIGRATE] Fetched {len(employees_res.data)} employees from batch")
            except Exception as batch_err:
                logger.error(f"[MASS-MIGRATE] Error fetching batch {i//BATCH_SIZE + 1}: {batch_err}", exc_info=True)
                # Continue with next batch instead of failing completely
        
        employees_res = type('obj', (object,), {'data': all_employees})()
        
        if not employees_res.data:
            logger.warning(f"[MASS-MIGRATE] No employees found for NIKs: {payload.nik_list}")
            raise HTTPException(404, f"Tidak ada employee yang ditemukan untuk NIK: {', '.join(payload.nik_list)}")
        
        logger.info(f"[MASS-MIGRATE] Found {len(employees_res.data)} employees in database")
        
        # Check if all requested NIKs were found
        found_niks = {emp.get('nik') for emp in employees_res.data}
        missing_niks = set(payload.nik_list) - found_niks
        if missing_niks:
            logger.warning(f"[MASS-MIGRATE] Some NIKs not found: {missing_niks}")
        
        # Generate default password jika tidak ada
        if not payload.default_password:
            alphabet = string.ascii_letters + string.digits
            payload.default_password = ''.join(secrets.choice(alphabet) for i in range(12))
            logger.info(f"[MASS-MIGRATE] Generated random password (length: {len(payload.default_password)})")
        else:
            logger.info(f"[MASS-MIGRATE] Using provided password (length: {len(payload.default_password)})")
        
        hashed_password = get_password_hash(payload.default_password)
        
        # Setup Supabase Admin client
        service_role_key = settings.supabase_service_key or settings.supabase_key
        if not service_role_key:
            logger.error("[MASS-MIGRATE] Service role key not found in settings")
            raise HTTPException(500, "Service role key tidak ditemukan. Pastikan SUPABASE_SERVICE_ROLE_KEY sudah di-set di .env")
        
        try:
            from supabase import create_client as create_supabase_client
            admin_supabase = create_supabase_client(settings.supabase_url, service_role_key)
            logger.info("[MASS-MIGRATE] Supabase Admin client initialized successfully")
        except Exception as admin_err:
            logger.error(f"[MASS-MIGRATE] Failed to create Supabase Admin client: {admin_err}", exc_info=True)
            raise HTTPException(500, f"Gagal membuat Supabase Admin client: {str(admin_err)}")
        
        results = []
        total_employees = len(employees_res.data)
        processed_count = 0
        
        logger.info(f"[MASS-MIGRATE] Processing {total_employees} employees...")
        
        for idx, emp in enumerate(employees_res.data, 1):
            processed_count = idx
            nik = emp.get('nik')
            email = emp.get('email')
            full_name = emp.get('full_name', 'Unknown')
            auth_user_id = emp.get('auth_user_id')
            auth_migrated = emp.get('auth_migrated', False)
            
            # Progress logging setiap 50 user atau setiap 10% progress
            if processed_count % 50 == 0 or processed_count % max(1, total_employees // 10) == 0:
                progress_pct = (processed_count / total_employees * 100) if total_employees > 0 else 0
                logger.info(f"[MASS-MIGRATE] Progress: {processed_count}/{total_employees} ({progress_pct:.1f}%) - Processing NIK={nik}")
            else:
                logger.debug(f"[MASS-MIGRATE] Processing employee {processed_count}/{total_employees}: NIK={nik}, Email={email}, FullName={full_name}, AuthMigrated={auth_migrated}, AuthUserID={auth_user_id}")
            
            if not email:
                logger.warning(f"[MASS-MIGRATE] Employee {nik} ({full_name}) has no email")
                results.append(MigrationStatusResponse(
                    nik=nik,
                    email="",
                    full_name=full_name,
                    status="error",
                    error_message="Email tidak ditemukan"
                ))
                continue
            
            # Skip jika sudah migrated dan tidak force reset
            if auth_migrated and auth_user_id and not payload.force_reset:
                results.append(MigrationStatusResponse(
                    nik=nik,
                    email=email,
                    full_name=full_name,
                    status="already_migrated",
                    auth_user_id=auth_user_id
                ))
                continue
            
            if payload.dry_run:
                results.append(MigrationStatusResponse(
                    nik=nik,
                    email=email,
                    full_name=full_name,
                    status="success",
                    auth_user_id=auth_user_id if auth_user_id else None
                ))
                continue
            
            try:
                # Update password di master_employee
                logger.info(f"[MASS-MIGRATE] Updating password for {nik} in master_employee")
                supabase.table("master_employee").update({
                    "password_text": hashed_password
                }).eq("nik", nik).execute()
                logger.info(f"[MASS-MIGRATE] Password updated successfully for {nik}")
                
                if auth_user_id:
                    logger.info(f"[MASS-MIGRATE] User {nik} already has auth_user_id, updating password in Supabase Auth")
                    try:
                        admin_supabase.auth.admin.update_user_by_id(
                            auth_user_id,
                            {"password": payload.default_password}
                        )
                        logger.info(f"[MASS-MIGRATE] Successfully updated password in Supabase Auth for {nik}")
                        results.append(MigrationStatusResponse(
                            nik=nik,
                            email=email,
                            full_name=full_name,
                            status="success",
                            auth_user_id=auth_user_id
                        ))
                    except Exception as update_err:
                        logger.error(f"[MASS-MIGRATE] Failed to update password in Supabase Auth for {nik}: {update_err}", exc_info=True)
                        results.append(MigrationStatusResponse(
                            nik=nik,
                            email=email,
                            full_name=full_name,
                            status="error",
                            error_message=f"Gagal update password: {str(update_err)}"
                        ))
                else:
                    logger.info(f"[MASS-MIGRATE] Creating new user in Supabase Auth for {nik} ({email})")
                    try:
                        auth_response = admin_supabase.auth.admin.create_user({
                            "email": email,
                            "password": payload.default_password,
                            "email_confirm": True,
                            "user_metadata": {
                                "full_name": full_name,
                                "nik": nik
                            }
                        })
                        logger.info(f"[MASS-MIGRATE] Supabase Auth create_user response received for {nik}")
                        
                        if auth_response.user:
                            new_auth_user_id = auth_response.user.id
                            logger.info(f"[MASS-MIGRATE] User created successfully in Supabase Auth for {nik}, auth_user_id: {new_auth_user_id}")
                            
                            supabase.table("master_employee").update({
                                "auth_user_id": new_auth_user_id,
                                "auth_migrated": True
                            }).eq("nik", nik).execute()
                            logger.info(f"[MASS-MIGRATE] Updated master_employee with auth_user_id for {nik}")
                            
                            results.append(MigrationStatusResponse(
                                nik=nik,
                                email=email,
                                full_name=full_name,
                                status="success",
                                auth_user_id=new_auth_user_id
                            ))
                        else:
                            logger.error(f"[MASS-MIGRATE] Supabase Auth create_user returned no user for {nik}")
                            results.append(MigrationStatusResponse(
                                nik=nik,
                                email=email,
                                full_name=full_name,
                                status="error",
                                error_message="Gagal membuat user di Supabase Auth (response tidak mengandung user)"
                            ))
                    except Exception as create_err:
                        error_msg = str(create_err)
                        logger.error(f"[MASS-MIGRATE] Exception creating user in Supabase Auth for {nik} ({email}): {error_msg}", exc_info=True)
                        if "already registered" in error_msg.lower() or "already exists" in error_msg.lower():
                            try:
                                users_list = admin_supabase.auth.admin.list_users()
                                for user in users_list.users:
                                    if user.email == email:
                                        existing_auth_user_id = user.id
                                        supabase.table("master_employee").update({
                                            "auth_user_id": existing_auth_user_id,
                                            "auth_migrated": True
                                        }).eq("nik", nik).execute()
                                        results.append(MigrationStatusResponse(
                                            nik=nik,
                                            email=email,
                                            full_name=full_name,
                                            status="success",
                                            auth_user_id=existing_auth_user_id
                                        ))
                                        break
                                else:
                                    results.append(MigrationStatusResponse(
                                        nik=nik,
                                        email=email,
                                        full_name=full_name,
                                        status="error",
                                        error_message="User sudah ada tapi tidak bisa diambil ID-nya"
                                    ))
                            except Exception as status_err:
                                logger.warning(f"Failed to append migration status for {nik}: {status_err}")
                                results.append(MigrationStatusResponse(
                                    nik=nik,
                                    email=email,
                                    full_name=full_name,
                                    status="error",
                                    error_message=f"User sudah ada: {error_msg}"
                                ))
                        else:
                            results.append(MigrationStatusResponse(
                                nik=nik,
                                email=email,
                                full_name=full_name,
                                status="error",
                                error_message=f"Gagal membuat user: {error_msg}"
                            ))
            except Exception as e:
                logger.error(f"[MASS-MIGRATE] Unexpected error processing {nik}: {e}", exc_info=True)
                results.append(MigrationStatusResponse(
                    nik=nik,
                    email=email,
                    full_name=full_name,
                    status="error",
                    error_message=str(e)
                ))
        
        success_count = sum(1 for r in results if r.status == "success")
        already_migrated_count = sum(1 for r in results if r.status == "already_migrated")
        error_count = sum(1 for r in results if r.status == "error")
        
        logger.info(f"[MASS-MIGRATE] Migration completed. Summary: Success={success_count}, AlreadyMigrated={already_migrated_count}, Errors={error_count}")
        
        # Log detailed results
        for r in results:
            if r.status == "error":
                logger.warning(f"[MASS-MIGRATE] Failed: {r.nik} ({r.full_name}) - {r.error_message}")
            elif r.status == "success":
                logger.info(f"[MASS-MIGRATE] Success: {r.nik} ({r.full_name}) - auth_user_id: {r.auth_user_id}")
        
        return {
            "status": "success",
            "message": f"Migration complete. Success: {success_count}, Already migrated: {already_migrated_count}, Errors: {error_count}",
            "results": [r.model_dump() for r in results],
            "summary": {
                "total": len(results),
                "success": success_count,
                "already_migrated": already_migrated_count,
                "errors": error_count
            },
            "default_password": payload.default_password if not payload.dry_run else None
        }
    
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"mass_migrate failed: {e}", exc_info=True)
        raise HTTPException(500, f"Failed to migrate users: {str(e)}")


@router.post("/mass-migrate-from-assignment")
@limiter.limit(f"{settings.rate_limit_per_minute}/minute")
def mass_migrate_from_assignment(
    request: Request,
    default_password: Optional[str] = None,
    force_reset: bool = False,
    dry_run: bool = False,
    is_active_only: bool = True,  # Hanya migrate employee dengan assignment aktif
    current_user = Depends(get_current_user)
):
    """
    Migrate semua employee yang ada di master_assignment ke Supabase Auth.
    Langsung query dari database, tidak perlu kirim list NIK.
    
    Hanya ADMIN_HQ yang bisa akses (permission: employee.reset_password).
    Optimized untuk handle 2000+ users dengan batch processing.
    
    Args:
        default_password: Default password untuk semua user (optional, akan generate random jika kosong)
        force_reset: Force reset password meskipun sudah di-migrate
        dry_run: Dry run mode - hanya cek tanpa migrate
        is_active_only: Hanya migrate employee dengan assignment aktif (default: True)
    """
    try:
        # Check permission
        if not check_permission(current_user, "employee.reset_password"):
            raise HTTPException(403, "Permission denied. Required: employee.reset_password")
        
        logger.info(f"[MASS-MIGRATE-ASSIGNMENT] Starting migration from master_assignment")
        logger.info(f"[MASS-MIGRATE-ASSIGNMENT] Force reset: {force_reset}, Dry run: {dry_run}, Active only: {is_active_only}")
        
        # Step 1: Get all unique NIKs from master_assignment
        logger.info("[MASS-MIGRATE-ASSIGNMENT] Fetching NIKs from master_assignment...")
        assignment_query = supabase.table("master_assignment").select("nik")
        
        if is_active_only:
            assignment_query = assignment_query.eq("is_active", True)
        
        assignments_res = assignment_query.execute()
        
        if not assignments_res.data:
            logger.warning("[MASS-MIGRATE-ASSIGNMENT] No assignments found")
            raise HTTPException(404, "Tidak ada assignment yang ditemukan di database")
        
        # Get unique NIKs
        unique_niks = list(set([a.get('nik') for a in assignments_res.data if a.get('nik')]))
        total_niks = len(unique_niks)
        
        logger.info(f"[MASS-MIGRATE-ASSIGNMENT] Found {total_niks} unique employees with assignments")
        
        if total_niks == 0:
            raise HTTPException(404, "Tidak ada employee dengan assignment yang ditemukan")
        
        # Step 2: Get all employees data in batches
        BATCH_SIZE = 500
        all_employees = []
        
        for i in range(0, total_niks, BATCH_SIZE):
            batch_niks = unique_niks[i:i + BATCH_SIZE]
            logger.info(f"[MASS-MIGRATE-ASSIGNMENT] Fetching employees batch {i//BATCH_SIZE + 1}/{(total_niks + BATCH_SIZE - 1)//BATCH_SIZE} ({len(batch_niks)} NIKs)")
            
            try:
                employees_res = supabase.table("master_employee").select("nik, full_name, email, auth_migrated, auth_user_id").in_("nik", batch_niks).execute()
                if employees_res.data:
                    all_employees.extend(employees_res.data)
                    logger.info(f"[MASS-MIGRATE-ASSIGNMENT] Fetched {len(employees_res.data)} employees from batch")
            except Exception as batch_err:
                logger.error(f"[MASS-MIGRATE-ASSIGNMENT] Error fetching batch {i//BATCH_SIZE + 1}: {batch_err}", exc_info=True)
        
        if not all_employees:
            logger.warning("[MASS-MIGRATE-ASSIGNMENT] No employees found in master_employee")
            raise HTTPException(404, "Tidak ada employee yang ditemukan di master_employee")
        
        logger.info(f"[MASS-MIGRATE-ASSIGNMENT] Found {len(all_employees)} employees in database")
        
        # Step 3: Generate default password jika tidak ada
        if not default_password:
            alphabet = string.ascii_letters + string.digits
            default_password = ''.join(secrets.choice(alphabet) for i in range(12))
            logger.info(f"[MASS-MIGRATE-ASSIGNMENT] Generated random password (length: {len(default_password)})")
        else:
            logger.info(f"[MASS-MIGRATE-ASSIGNMENT] Using provided password (length: {len(default_password)})")
        
        hashed_password = get_password_hash(default_password)
        
        # Step 4: Setup Supabase Admin client
        service_role_key = settings.supabase_service_key or settings.supabase_key
        if not service_role_key:
            logger.error("[MASS-MIGRATE-ASSIGNMENT] Service role key not found in settings")
            raise HTTPException(500, "Service role key tidak ditemukan. Pastikan SUPABASE_SERVICE_ROLE_KEY sudah di-set di .env")
        
        try:
            from supabase import create_client as create_supabase_client
            admin_supabase = create_supabase_client(settings.supabase_url, service_role_key)
            logger.info("[MASS-MIGRATE-ASSIGNMENT] Supabase Admin client initialized successfully")
        except Exception as admin_err:
            logger.error(f"[MASS-MIGRATE-ASSIGNMENT] Failed to create Supabase Admin client: {admin_err}", exc_info=True)
            raise HTTPException(500, f"Gagal membuat Supabase Admin client: {str(admin_err)}")
        
        # Step 5: Process migration (reuse logic from mass_migrate)
        results = []
        total_employees = len(all_employees)
        processed_count = 0
        
        logger.info(f"[MASS-MIGRATE-ASSIGNMENT] Processing {total_employees} employees...")
        
        for idx, emp in enumerate(all_employees, 1):
            processed_count = idx
            nik = emp.get('nik')
            email = emp.get('email')
            full_name = emp.get('full_name', 'Unknown')
            auth_user_id = emp.get('auth_user_id')
            auth_migrated = emp.get('auth_migrated', False)
            
            # Progress logging setiap 50 user atau setiap 10% progress
            if processed_count % 50 == 0 or processed_count % max(1, total_employees // 10) == 0:
                progress_pct = (processed_count / total_employees * 100) if total_employees > 0 else 0
                logger.info(f"[MASS-MIGRATE-ASSIGNMENT] Progress: {processed_count}/{total_employees} ({progress_pct:.1f}%) - Processing NIK={nik}")
            else:
                logger.debug(f"[MASS-MIGRATE-ASSIGNMENT] Processing employee {processed_count}/{total_employees}: NIK={nik}, Email={email}, FullName={full_name}, AuthMigrated={auth_migrated}, AuthUserID={auth_user_id}")
            
            if not email:
                logger.warning(f"[MASS-MIGRATE-ASSIGNMENT] Employee {nik} ({full_name}) has no email")
                results.append(MigrationStatusResponse(
                    nik=nik,
                    email="",
                    full_name=full_name,
                    status="error",
                    error_message="Email tidak ditemukan"
                ))
                continue
            
            # Skip jika sudah migrated dan tidak force reset
            if auth_migrated and auth_user_id and not force_reset:
                results.append(MigrationStatusResponse(
                    nik=nik,
                    email=email,
                    full_name=full_name,
                    status="already_migrated",
                    auth_user_id=auth_user_id
                ))
                continue
            
            if dry_run:
                results.append(MigrationStatusResponse(
                    nik=nik,
                    email=email,
                    full_name=full_name,
                    status="success",
                    auth_user_id=auth_user_id if auth_user_id else None
                ))
                continue
            
            try:
                # Update password di master_employee
                logger.debug(f"[MASS-MIGRATE-ASSIGNMENT] Updating password for {nik} in master_employee")
                supabase.table("master_employee").update({
                    "password_text": hashed_password
                }).eq("nik", nik).execute()
                
                if auth_user_id:
                    logger.debug(f"[MASS-MIGRATE-ASSIGNMENT] User {nik} already has auth_user_id, updating password in Supabase Auth")
                    try:
                        admin_supabase.auth.admin.update_user_by_id(
                            auth_user_id,
                            {"password": default_password}
                        )
                        logger.debug(f"[MASS-MIGRATE-ASSIGNMENT] Successfully updated password in Supabase Auth for {nik}")
                        results.append(MigrationStatusResponse(
                            nik=nik,
                            email=email,
                            full_name=full_name,
                            status="success",
                            auth_user_id=auth_user_id
                        ))
                    except Exception as update_err:
                        logger.error(f"[MASS-MIGRATE-ASSIGNMENT] Failed to update password in Supabase Auth for {nik}: {update_err}", exc_info=True)
                        results.append(MigrationStatusResponse(
                            nik=nik,
                            email=email,
                            full_name=full_name,
                            status="error",
                            error_message=f"Gagal update password: {str(update_err)}"
                        ))
                else:
                    logger.debug(f"[MASS-MIGRATE-ASSIGNMENT] Creating new user in Supabase Auth for {nik} ({email})")
                    try:
                        auth_response = admin_supabase.auth.admin.create_user({
                            "email": email,
                            "password": default_password,
                            "email_confirm": True,
                            "user_metadata": {
                                "full_name": full_name,
                                "nik": nik
                            }
                        })
                        
                        if auth_response.user:
                            new_auth_user_id = auth_response.user.id
                            logger.debug(f"[MASS-MIGRATE-ASSIGNMENT] User created successfully in Supabase Auth for {nik}, auth_user_id: {new_auth_user_id}")
                            
                            supabase.table("master_employee").update({
                                "auth_user_id": new_auth_user_id,
                                "auth_migrated": True
                            }).eq("nik", nik).execute()
                            
                            results.append(MigrationStatusResponse(
                                nik=nik,
                                email=email,
                                full_name=full_name,
                                status="success",
                                auth_user_id=new_auth_user_id
                            ))
                        else:
                            logger.error(f"[MASS-MIGRATE-ASSIGNMENT] Supabase Auth create_user returned no user for {nik}")
                            results.append(MigrationStatusResponse(
                                nik=nik,
                                email=email,
                                full_name=full_name,
                                status="error",
                                error_message="Gagal membuat user di Supabase Auth (response tidak mengandung user)"
                            ))
                    except Exception as create_err:
                        error_msg = str(create_err)
                        logger.error(f"[MASS-MIGRATE-ASSIGNMENT] Exception creating user in Supabase Auth for {nik} ({email}): {error_msg}", exc_info=True)
                        if "already registered" in error_msg.lower() or "already exists" in error_msg.lower():
                            try:
                                users_list = admin_supabase.auth.admin.list_users()
                                for user in users_list.users:
                                    if user.email == email:
                                        existing_auth_user_id = user.id
                                        supabase.table("master_employee").update({
                                            "auth_user_id": existing_auth_user_id,
                                            "auth_migrated": True
                                        }).eq("nik", nik).execute()
                                        results.append(MigrationStatusResponse(
                                            nik=nik,
                                            email=email,
                                            full_name=full_name,
                                            status="success",
                                            auth_user_id=existing_auth_user_id
                                        ))
                                        break
                                else:
                                    results.append(MigrationStatusResponse(
                                        nik=nik,
                                        email=email,
                                        full_name=full_name,
                                        status="error",
                                        error_message="User sudah ada tapi tidak bisa diambil ID-nya"
                                    ))
                            except Exception as status_err:
                                logger.warning(f"[MASS-MIGRATE-ASSIGNMENT] Failed to append migration status for {nik}: {status_err}")
                                results.append(MigrationStatusResponse(
                                    nik=nik,
                                    email=email,
                                    full_name=full_name,
                                    status="error",
                                    error_message=f"User sudah ada: {error_msg}"
                                ))
                        else:
                            results.append(MigrationStatusResponse(
                                nik=nik,
                                email=email,
                                full_name=full_name,
                                status="error",
                                error_message=f"Gagal membuat user: {error_msg}"
                            ))
            except Exception as e:
                logger.error(f"[MASS-MIGRATE-ASSIGNMENT] Unexpected error processing {nik}: {e}", exc_info=True)
                results.append(MigrationStatusResponse(
                    nik=nik,
                    email=email,
                    full_name=full_name,
                    status="error",
                    error_message=str(e)
                ))
        
        success_count = sum(1 for r in results if r.status == "success")
        already_migrated_count = sum(1 for r in results if r.status == "already_migrated")
        error_count = sum(1 for r in results if r.status == "error")
        
        logger.info(f"[MASS-MIGRATE-ASSIGNMENT] Migration completed. Summary: Success={success_count}, AlreadyMigrated={already_migrated_count}, Errors={error_count}")
        
        # Log detailed results
        for r in results:
            if r.status == "error":
                logger.warning(f"[MASS-MIGRATE-ASSIGNMENT] Failed: {r.nik} ({r.full_name}) - {r.error_message}")
            elif r.status == "success":
                logger.info(f"[MASS-MIGRATE-ASSIGNMENT] Success: {r.nik} ({r.full_name}) - auth_user_id: {r.auth_user_id}")
        
        return {
            "status": "success",
            "message": f"Migration complete. Success: {success_count}, Already migrated: {already_migrated_count}, Errors: {error_count}",
            "results": [r.model_dump() for r in results],
            "summary": {
                "total": len(results),
                "success": success_count,
                "already_migrated": already_migrated_count,
                "errors": error_count
            },
            "default_password": default_password if not dry_run else None,
            "source": "master_assignment",
            "is_active_only": is_active_only
        }
    
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"mass_migrate_from_assignment failed: {e}", exc_info=True)
        raise HTTPException(500, f"Failed to migrate users from assignment: {str(e)}")

