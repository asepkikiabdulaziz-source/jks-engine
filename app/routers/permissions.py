"""
Permission Management Router
Handles all permission management endpoints
"""
from fastapi import APIRouter, HTTPException, Depends, Request, Path
from typing import Optional, List
from pydantic import BaseModel

from app.auth import get_current_user, check_permission
from app.core.config import settings
from app.core.logger import logger
from app.core.supabase_singleton import supabase
from app.core.path_validators import validate_role_code
from app.core.rate_limit import limiter
from app.core.cache import get_cached_reference_data

# Initialize router
router = APIRouter(prefix="/api/permissions", tags=["Permissions"])

# Supabase client (process-wide singleton)


# ========================================
# DATA MODELS
# ========================================

class PermissionResponse(BaseModel):
    code: str
    name: str
    description: Optional[str]
    module: str
    action: str
    is_active: bool

class RolePermissionResponse(BaseModel):
    role_code: str
    permission_code: str
    permission_name: Optional[str]
    is_active: bool

class AssignPermissionRequest(BaseModel):
    role_code: str
    permission_code: str

class CreatePermissionRequest(BaseModel):
    code: str
    name: str
    description: Optional[str] = None
    module: str
    action: str


# ========================================
# PERMISSION ENDPOINTS
# ========================================

@router.get("/list")
@limiter.limit(f"{settings.rate_limit_per_minute}/minute")
def get_all_permissions(
    request: Request,
    module: Optional[str] = None,
    current_user = Depends(get_current_user)
):
    """
    Get all permissions.
    Requires admin.migrate permission (only admin can manage permissions).
    """
    try:
        if not check_permission(current_user, "admin.migrate"):
            raise HTTPException(403, "Permission denied. Required: admin.migrate")
        
        query = supabase.table("ref_permission").select("*").eq("is_active", True)
        
        if module:
            query = query.eq("module", module)
        
        query = query.order("module", desc=False).order("action", desc=False)
        res = query.execute()
        
        return {
            "status": "success",
            "permissions": res.data or []
        }
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to get permissions: {e}", exc_info=True)
        raise HTTPException(500, f"Gagal mengambil permissions: {str(e)}")


@router.get("/by-role/{role_code}")
@limiter.limit(f"{settings.rate_limit_per_minute}/minute")
def get_permissions_by_role(
    request: Request,
    role_code: str = Path(..., description="Role Code"),
    current_user = Depends(get_current_user)
):
    """
    Get all permissions for a specific role.
    Requires admin.migrate permission.
    """
    try:
        if not check_permission(current_user, "admin.migrate"):
            raise HTTPException(403, "Permission denied. Required: admin.migrate")
        
        # Validate role_code
        role_code = validate_role_code(role_code)
        
        # Get role permissions
        rp_res = supabase.table("ref_role_permission").select(
            "permission_code, is_active"
        ).eq("role_code", role_code).eq("is_active", True).execute()
        
        if not rp_res.data:
            return {
                "status": "success",
                "role_code": role_code,
                "permissions": []
            }
        
        permission_codes = [p["permission_code"] for p in rp_res.data]
        
        # Get permission details
        perms_res = supabase.table("ref_permission").select("*").in_(
            "code", permission_codes
        ).eq("is_active", True).execute()
        
        return {
            "status": "success",
            "role_code": role_code,
            "permissions": perms_res.data or []
        }
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to get permissions for role {role_code}: {e}", exc_info=True)
        raise HTTPException(500, f"Gagal mengambil permissions untuk role: {str(e)}")


@router.get("/roles")
@limiter.limit(f"{settings.rate_limit_per_minute}/minute")
def get_all_roles(
    request: Request,
    current_user = Depends(get_current_user)
):
    """
    Get all unique roles from multiple sources:
    1. ref_role_permission (roles yang sudah punya permission mapping)
    2. master_slots.role_level (roles yang sudah digunakan)
    3. ref_job_title.code (all possible job titles/roles)
    
    Requires admin.migrate permission.
    """
    try:
        if not check_permission(current_user, "admin.migrate"):
            raise HTTPException(403, "Permission denied. Required: admin.migrate")
        
        roles_set = set()
        
        # Source 1: Get roles from ref_role_permission (roles yang sudah punya permission)
        try:
            rp_res = supabase.table("ref_role_permission").select("role_code").execute()
            if rp_res.data:
                for r in rp_res.data:
                    if r.get("role_code"):
                        roles_set.add(r["role_code"])
        except Exception as e:
            logger.warning(f"Failed to get roles from ref_role_permission: {e}")
        
        # Source 2: Get roles from master_slots.role_level (roles yang sudah digunakan)
        try:
            slots_res = supabase.table("master_slots").select("role_level").execute()
            if slots_res.data:
                for s in slots_res.data:
                    role_level = s.get("role_level")
                    if role_level:
                        roles_set.add(role_level)
        except Exception as e:
            logger.warning(f"Failed to get roles from master_slots: {e}")
        
        # ✅ OPTIMIZED: Source 3: Get roles from ref_job_title dengan cache
        try:
            job_title_data = get_cached_reference_data(
                table_name="ref_job_title",
                select_fields="code",
                filter_active=False  # Get all, not just active
            )
            for jt in job_title_data:
                code = jt.get("code")
                if code:
                    roles_set.add(code)
        except Exception as e:
            logger.warning(f"Failed to get roles from ref_job_title: {e}")
        
        # Convert to sorted list
        unique_roles = sorted(list(roles_set))
        
        return {
            "status": "success",
            "roles": unique_roles,
            "source": "Combined from ref_role_permission, master_slots, and ref_job_title"
        }
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to get roles: {e}", exc_info=True)
        raise HTTPException(500, f"Gagal mengambil roles: {str(e)}")


@router.post("/assign")
@limiter.limit(f"{settings.rate_limit_per_minute}/minute")
def assign_permission_to_role(
    request: Request,
    data: AssignPermissionRequest,
    current_user = Depends(get_current_user)
):
    """
    Assign a permission to a role.
    Requires admin.migrate permission.
    """
    try:
        if not check_permission(current_user, "admin.migrate"):
            raise HTTPException(403, "Permission denied. Required: admin.migrate")
        
        # Check if permission exists
        perm_res = supabase.table("ref_permission").select("code").eq(
            "code", data.permission_code
        ).eq("is_active", True).limit(1).execute()
        
        if not perm_res.data:
            raise HTTPException(404, f"Permission '{data.permission_code}' tidak ditemukan")
        
        # Check if already assigned
        existing_res = supabase.table("ref_role_permission").select("id").eq(
            "role_code", data.role_code
        ).eq("permission_code", data.permission_code).limit(1).execute()
        
        if existing_res.data:
            # Update to active if exists but inactive
            update_res = supabase.table("ref_role_permission").update({
                "is_active": True
            }).eq("role_code", data.role_code).eq(
                "permission_code", data.permission_code
            ).execute()
            
            return {
                "status": "success",
                "message": f"Permission '{data.permission_code}' sudah di-assign ke role '{data.role_code}' (diaktifkan kembali)"
            }
        
        # Insert new assignment
        insert_res = supabase.table("ref_role_permission").insert({
            "role_code": data.role_code,
            "permission_code": data.permission_code,
            "is_active": True
        }).execute()
        
        return {
            "status": "success",
            "message": f"Permission '{data.permission_code}' berhasil di-assign ke role '{data.role_code}'"
        }
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to assign permission: {e}", exc_info=True)
        raise HTTPException(500, f"Gagal assign permission: {str(e)}")


@router.delete("/unassign")
@limiter.limit(f"{settings.rate_limit_per_minute}/minute")
def unassign_permission_from_role(
    request: Request,
    role_code: str,
    permission_code: str,
    current_user = Depends(get_current_user)
):
    """
    Unassign a permission from a role (soft delete - set is_active = false).
    Requires admin.migrate permission.
    """
    try:
        if not check_permission(current_user, "admin.migrate"):
            raise HTTPException(403, "Permission denied. Required: admin.migrate")
        
        # Soft delete (set is_active = false)
        update_res = supabase.table("ref_role_permission").update({
            "is_active": False
        }).eq("role_code", role_code).eq("permission_code", permission_code).execute()
        
        if not update_res.data:
            raise HTTPException(404, f"Assignment tidak ditemukan")
        
        return {
            "status": "success",
            "message": f"Permission '{permission_code}' berhasil di-unassign dari role '{role_code}'"
        }
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to unassign permission: {e}", exc_info=True)
        raise HTTPException(500, f"Gagal unassign permission: {str(e)}")


@router.post("/create")
@limiter.limit(f"{settings.rate_limit_per_minute}/minute")
def create_permission(
    request: Request,
    data: CreatePermissionRequest,
    current_user = Depends(get_current_user)
):
    """
    Create a new permission.
    Requires admin.migrate permission.
    """
    try:
        if not check_permission(current_user, "admin.migrate"):
            raise HTTPException(403, "Permission denied. Required: admin.migrate")
        
        # Check if permission already exists
        existing_res = supabase.table("ref_permission").select("code").eq(
            "code", data.code
        ).limit(1).execute()
        
        if existing_res.data:
            raise HTTPException(400, f"Permission dengan code '{data.code}' sudah ada")
        
        # Insert new permission
        insert_res = supabase.table("ref_permission").insert({
            "code": data.code,
            "name": data.name,
            "description": data.description,
            "module": data.module,
            "action": data.action,
            "is_active": True
        }).execute()
        
        return {
            "status": "success",
            "message": f"Permission '{data.code}' berhasil dibuat",
            "permission": insert_res.data[0] if insert_res.data else None
        }
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to create permission: {e}", exc_info=True)
        raise HTTPException(500, f"Gagal membuat permission: {str(e)}")


@router.get("/matrix")
@limiter.limit(f"{settings.rate_limit_per_minute}/minute")
def get_permission_matrix(
    request: Request,
    current_user = Depends(get_current_user)
):
    """
    Get permission matrix (all roles with their permissions).
    Requires admin.migrate permission.
    """
    try:
        if not check_permission(current_user, "admin.migrate"):
            raise HTTPException(403, "Permission denied. Required: admin.migrate")
        
        # Get all roles
        roles_res = supabase.table("ref_role_permission").select(
            "role_code"
        ).execute()
        
        unique_roles = list(set([r["role_code"] for r in roles_res.data]))
        unique_roles.sort()
        
        # Get all permissions
        perms_res = supabase.table("ref_permission").select("*").eq(
            "is_active", True
        ).order("module").order("action").execute()
        
        # Build matrix
        matrix = []
        for role_code in unique_roles:
            # Get permissions for this role
            rp_res = supabase.table("ref_role_permission").select(
                "permission_code"
            ).eq("role_code", role_code).eq("is_active", True).execute()
            
            role_permissions = [p["permission_code"] for p in rp_res.data]
            
            # Check if has wildcard
            has_wildcard = "*" in role_permissions
            
            matrix.append({
                "role_code": role_code,
                "permissions": role_permissions,
                "has_wildcard": has_wildcard,
                "permission_count": len(role_permissions)
            })
        
        return {
            "status": "success",
            "roles": unique_roles,
            "permissions": perms_res.data or [],
            "matrix": matrix
        }
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to get permission matrix: {e}", exc_info=True)
        raise HTTPException(500, f"Gagal mengambil permission matrix: {str(e)}")


