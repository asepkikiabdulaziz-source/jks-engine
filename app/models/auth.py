"""
JKS Backend API - Authentication Models
========================================
Pydantic models for authentication endpoints.

Models:
- LoginRequest: Login form data
- TokenResponse: JWT token response
- UserProfile: User information with permissions
- RegionResponse: Region list for dropdown
- DepoResponse: Depo list for dropdown (filtered by region)
"""

from typing import List, Optional
from pydantic import BaseModel, Field


# ========================================
# REQUEST MODELS
# ========================================

class LoginRequest(BaseModel):
    """
    Simplified login request - only email/login_code and password.
    Email will be looked up from view_auth_session.
    """
    user_input: str = Field(..., min_length=1, description="Email atau Login Code (slot_id)")
    password: str = Field(..., min_length=1, description="Password")
    
    class Config:
        json_schema_extra = {
            "example": {
                "user_input": "spv.bdg.a@company.com",  # atau "SPV-BDG-A"
                "password": "password123"
            }
        }


class ChangePasswordRequest(BaseModel):
    """Request to change password"""
    old_password: str = Field(..., description="Current password")
    new_password: str = Field(..., min_length=6, description="New password (min 6 characters)")


class CreateAdminRequest(BaseModel):
    """Request to create new admin user"""
    nik: str = Field(..., min_length=1, description="NIK employee")
    full_name: str = Field(..., min_length=1, description="Full name")
    email: str = Field(..., description="Email address")
    password: str = Field(..., min_length=6, description="Password (min 6 characters)")
    login_code: str = Field(..., min_length=1, description="Login code (slot_id)")
    region_id: str = Field(default="ALL", description="Region ID (default: ALL for admin)")
    depo_id: Optional[str] = Field(None, description="Depo ID (optional)")
    branch_id: Optional[str] = Field(None, description="Branch ID (optional)")
    
    class Config:
        json_schema_extra = {
            "example": {
                "nik": "ADMIN-001",
                "full_name": "System Administrator",
                "email": "admin@company.com",
                "password": "admin123456",
                "login_code": "ADMIN-SUPER",
                "region_id": "ALL",
                "depo_id": None,
                "branch_id": None
            }
        }


class RegisterExistingEmployeeRequest(BaseModel):
    """Request to register existing employee to auth system"""
    nik: str = Field(..., min_length=1, description="NIK employee yang sudah ada")
    password: str = Field(..., min_length=6, description="Password (min 6 characters)")
    login_code: str = Field(..., min_length=1, description="Login code (slot_id)")
    region_id: str = Field(default="ALL", description="Region ID (default: ALL for admin)")
    depo_id: Optional[str] = Field(None, description="Depo ID (optional)")
    branch_id: Optional[str] = Field(None, description="Branch ID (optional)")
    
    class Config:
        json_schema_extra = {
            "example": {
                "nik": "ADM001",
                "password": "admin123456",
                "login_code": "ROOT-ADMIN",
                "region_id": "ALL",
                "depo_id": None,
                "branch_id": None
            }
        }


class ResetPasswordRequest(BaseModel):
    """Request to reset password for an employee"""
    nik: str = Field(..., min_length=1, description="NIK employee yang akan di-reset password")
    new_password: str = Field(..., min_length=6, description="Password baru (min 6 characters)")
    force_migrate: bool = Field(default=True, description="Force migrate ke Supabase Auth (default: True)")
    
    class Config:
        json_schema_extra = {
            "example": {
                "nik": "EMP001",
                "new_password": "newpassword123",
                "force_migrate": True
            }
        }


class MassMigrationRequest(BaseModel):
    """Request to migrate multiple users to Supabase Auth"""
    nik_list: List[str] = Field(..., description="List NIK yang akan di-migrate")
    default_password: Optional[str] = Field(None, min_length=6, description="Default password untuk semua user (optional, jika tidak ada akan generate random)")
    force_reset: bool = Field(default=False, description="Force reset password meskipun sudah di-migrate")
    dry_run: bool = Field(default=False, description="Dry run mode - hanya cek tanpa migrate")
    
    class Config:
        json_schema_extra = {
            "example": {
                "nik_list": ["EMP001", "EMP002", "EMP003"],
                "default_password": "default123",
                "force_reset": False,
                "dry_run": False
            }
        }


class MigrationStatusResponse(BaseModel):
    """Response for migration status per user"""
    nik: str = Field(..., description="NIK employee")
    email: str = Field(..., description="Email employee")
    full_name: str = Field(..., description="Full name employee")
    status: str = Field(..., description="Status: success, already_migrated, error")
    auth_user_id: Optional[str] = Field(None, description="UUID dari auth.users.id")
    error_message: Optional[str] = Field(None, description="Error message jika gagal")


# ========================================
# RESPONSE MODELS
# ========================================

class UserProfile(BaseModel):
    """
    User profile information returned after successful login
    and available from /api/auth/me endpoint.
    """
    id: str = Field(..., description="User ID (UUID)")
    login_code: str = Field(..., description="User's login code")
    role: str = Field(..., description="User role: ADMIN, MANAGER, SPV")
    role_level: Optional[str] = Field(None, description="Original role_level from database (e.g., ADMIN_HQ)")  # ⭐ ADD THIS
    job_title: Optional[str] = Field(None, description="Job title code from master_slots.job_title (source for scope/switch rules)")
    spv_authority_type: Optional[str] = Field(None, description="SPV authority: DEPO_FULL, TEAM_HIERARCHY, etc.")
    full_name: str = Field(..., description="User's full name")
    depo_id: str = Field(..., description="User's assigned depo ID (can be 'ALL')")
    region: str = Field(..., description="User's region (can be 'ALL')")
    can_switch_region: bool = Field(..., description="Can user switch regions (based on region_id == 'ALL')")
    can_switch_branch: bool = Field(..., description="Can user switch branches (based on hierarkis values)")
    can_switch_depo: bool = Field(..., description="Can user switch depos (based on hierarkis values)")
    can_filter_region: bool = Field(..., description="Can user filter by region (same as can_switch_region)")
    can_filter_branch: bool = Field(..., description="Can user filter by branch (same as can_switch_branch)")
    can_filter_depo: bool = Field(..., description="Can user filter by depo (same as can_switch_depo)")
    permissions: List[str] = Field(..., description="List of user permissions")
    assigned_depo_ids: Optional[List[str]] = Field(None, description="Assigned depo IDs (for SPV/MANAGER)")
    
    class Config:
        json_schema_extra = {
            "example": {
                "id": "123e4567-e89b-12d3-a456-426614174000",
                "login_code": "SPV-BDG-A",
                "role": "SPV",
                "spv_authority_type": "DEPO_FULL",
                "full_name": "Ahmad Supervisor",
                "depo_id": "DEPO-BDG",
                "region": "JAWA BARAT",
                "can_switch_depo": False,
                "permissions": ["view", "edit", "create", "delete", "adjust", "bulk", "submit"]
            }
        }


class TokenResponse(BaseModel):
    """
    JWT token response after successful login.
    Includes the token and user profile.
    """
    access_token: str = Field(..., description="JWT access token")
    token_type: str = Field(default="bearer", description="Token type (always 'bearer')")
    user: UserProfile = Field(..., description="User profile information")
    
    class Config:
        json_schema_extra = {
            "example": {
                "access_token": "<JWT_TOKEN_EXAMPLE>",
                "token_type": "bearer",
                "user": {
                    "id": "123e4567-e89b-12d3-a456-426614174000",
                    "login_code": "SPV-BDG-A",
                    "role": "SPV",
                    "spv_authority_type": "DEPO_FULL",
                    "full_name": "Ahmad Supervisor",
                    "depo_id": "DEPO-BDG",
                    "region": "JAWA BARAT",
                    "can_switch_depo": False,
                    "permissions": ["view", "edit", "create", "delete", "adjust", "bulk", "submit"]
                }
            }
        }


class LogoutResponse(BaseModel):
    """Response for logout endpoint"""
    status: str = Field(default="success", description="Status of logout")
    message: str = Field(..., description="Success message")
    
    class Config:
        json_schema_extra = {
            "example": {
                "status": "success",
                "message": "Logged out successfully. Please clear your local storage."
            }
        }


# ========================================
# DROPDOWN DATA MODELS
# ========================================

class RegionItem(BaseModel):
    """Region item for dropdown"""
    region_name: str = Field(..., description="Region name")
    depo_count: int = Field(..., description="Number of depos in this region")
    
    class Config:
        json_schema_extra = {
            "example": {
                "region_name": "JAWA BARAT",
                "depo_count": 5
            }
        }


class RegionListResponse(BaseModel):
    """List of regions for login page dropdown"""
    status: str = Field(default="success")
    regions: List[RegionItem] = Field(..., description="List of regions")
    
    class Config:
        json_schema_extra = {
            "example": {
                "status": "success",
                "regions": [
                    {"region_name": "JAWA BARAT", "depo_count": 5},
                    {"region_name": "JAWA TIMUR", "depo_count": 8},
                    {"region_name": "JAWA TENGAH", "depo_count": 6}
                ]
            }
        }


class DepoItem(BaseModel):
    """Depo item for dropdown"""
    depo_id: str = Field(..., description="Depo ID")
    depo_name: str = Field(..., description="Depo name")
    region_name: str = Field(..., description="Region name")
    
    class Config:
        json_schema_extra = {
            "example": {
                "depo_id": "DEPO-BDG",
                "depo_name": "Depo Bandung",
                "region_name": "JAWA BARAT"
            }
        }


class DepoListResponse(BaseModel):
    """List of depos for login page dropdown (filtered by region)"""
    status: str = Field(default="success")
    depos: List[DepoItem] = Field(..., description="List of depos")
    
    class Config:
        json_schema_extra = {
            "example": {
                "status": "success",
                "depos": [
                    {
                        "depo_id": "DEPO-BDG",
                        "depo_name": "Depo Bandung",
                        "region_name": "JAWA BARAT"
                    },
                    {
                        "depo_id": "DEPO-CRB",
                        "depo_name": "Depo Cirebon",
                        "region_name": "JAWA BARAT"
                    }
                ]
            }
        }


# ========================================
# ERROR RESPONSE MODELS
# ========================================

class ErrorResponse(BaseModel):
    """Standard error response"""
    status: str = Field(default="error")
    message: str = Field(..., description="Error message")
    detail: Optional[str] = Field(None, description="Detailed error information")
    
    class Config:
        json_schema_extra = {
            "example": {
                "status": "error",
                "message": "Authentication failed",
                "detail": "Invalid login code or password"
            }
        }


class ValidationErrorDetail(BaseModel):
    """Validation error detail"""
    loc: List[str] = Field(..., description="Location of error (field path)")
    msg: str = Field(..., description="Error message")
    type: str = Field(..., description="Error type")


class ValidationErrorResponse(BaseModel):
    """Validation error response (422)"""
    status: str = Field(default="error")
    message: str = Field(default="Validation error")
    errors: List[ValidationErrorDetail] = Field(..., description="List of validation errors")


# ========================================
# SYSTEM STATUS MODELS
# ========================================

class RBACStatus(BaseModel):
    """RBAC system status (for debugging/admin)"""
    rbac_enabled: bool = Field(..., description="Is RBAC enforcement enabled")
    phase: str = Field(..., description="Current deployment phase")
    token_expire_hours: int = Field(..., description="Token expiration time in hours")
    algorithm: str = Field(..., description="JWT algorithm")
    
    class Config:
        json_schema_extra = {
            "example": {
                "rbac_enabled": False,
                "phase": "Phase 1 (Bypass)",
                "token_expire_hours": 8,
                "algorithm": "HS256"
            }
        }


class SystemStatus(BaseModel):
    """System authentication status"""
    status: str = Field(default="operational")
    rbac: RBACStatus = Field(..., description="RBAC configuration")
    endpoints: List[str] = Field(..., description="Available auth endpoints")
    
    class Config:
        json_schema_extra = {
            "example": {
                "status": "operational",
                "rbac": {
                    "rbac_enabled": False,
                    "phase": "Phase 1 (Bypass)",
                    "token_expire_hours": 8,
                    "algorithm": "HS256"
                },
                "endpoints": [
                    "/api/auth/login",
                    "/api/auth/me",
                    "/api/auth/logout",
                    "/api/auth/status"
                ]
            }
        }

