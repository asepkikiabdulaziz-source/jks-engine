"""
User Management Models
======================
Pydantic models for user management endpoints (slots, employees, assignments).
"""

from typing import List, Optional
from pydantic import BaseModel, Field


# ========================================
# SLOT MODELS
# ========================================

class CreateSlotRequest(BaseModel):
    """Request to create a new slot"""
    sales_code: str = Field(..., min_length=1, description="Sales code (required, slot_id will be generated based on job_title scope: depo_id-sales_code, branch_id-sales_code, or region_id-sales_code)")
    job_title: str = Field(..., description="Job title code from ref_job_title")
    depo_id: Optional[str] = Field(None, description="Depo ID (required if job_title scope is DEPO)")
    region_id: Optional[str] = Field(None, description="Region ID (required if job_title scope is REGION)")
    branch_id: Optional[str] = Field(None, description="Branch ID (required if job_title scope is BRANCH)")
    div_sls: Optional[str] = Field(None, description="Division Sales")
    parent_slot_id: Optional[str] = Field(None, description="Parent slot ID")
    is_active: bool = Field(default=True, description="Is slot active")
    
    class Config:
        json_schema_extra = {
            "example": {
                "sales_code": "250001",
                "job_title": "SALESMAN",
                "depo_id": "1000580",
                "region_id": "R14",
                "branch_id": "R14.01",
                "div_sls": "TX2DA",
                "parent_slot_id": None,
                "is_active": True
            }
        }


class UpdateSlotRequest(BaseModel):
    """Request to update an existing slot"""
    job_title: Optional[str] = Field(None, description="Job title code from ref_job_title")
    region_id: Optional[str] = Field(None, description="Region ID")
    depo_id: Optional[str] = Field(None, description="Depo ID")
    branch_id: Optional[str] = Field(None, description="Branch ID")
    div_sls: Optional[str] = Field(None, description="Division Sales")
    parent_slot_id: Optional[str] = Field(None, description="Parent slot ID")
    is_active: Optional[bool] = Field(None, description="Is slot active")
    effective_date: Optional[str] = Field(None, description="Tanggal efektif (YYYY-MM-DD). NULL = current operations, DATE = future plan. Planner hanya boleh edit dengan effective_date > today.")
    
    class Config:
        json_schema_extra = {
            "example": {
                "job_title": "SPV_DEPO",
                "region_id": "R14",
                "depo_id": "1000580",
                "branch_id": "R14.01",
                "div_sls": "TX2DA",
                "parent_slot_id": None,
                "is_active": True,
                "effective_date": "2025-02-01"
            }
        }


class SlotResponse(BaseModel):
    """Slot information response"""
    slot_id: str
    job_title: Optional[str] = None  # Job title code from ref_job_title
    region_id: Optional[str]
    region_name: Optional[str] = None  # Nama region dari master_regions
    depo_id: Optional[str]
    depo_name: Optional[str] = None  # Nama depo dari master_depos
    branch_id: Optional[str]
    branch_name: Optional[str] = None  # Nama branch (jika ada tabel master_branches, atau sama dengan branch_id)
    div_sls: Optional[str]
    parent_slot_id: Optional[str]
    is_active: bool
    effective_date: Optional[str] = None  # Tanggal efektif (YYYY-MM-DD). NULL = current operations
    assigned_nik: Optional[str] = None  # NIK dari assignment jika ada
    assigned_employee_name: Optional[str] = None  # Nama employee dari assignment jika ada


# ========================================
# EMPLOYEE MODELS
# ========================================

class CreateEmployeeRequest(BaseModel):
    """Request to create a new employee"""
    nik: str = Field(..., min_length=1, description="NIK employee")
    full_name: str = Field(..., min_length=1, description="Full name")
    email: Optional[str] = Field(None, description="Email address")
    password: Optional[str] = Field(None, min_length=6, description="Password (optional, will be hashed)")
    phone: Optional[str] = Field(None, description="Phone number")
    
    class Config:
        json_schema_extra = {
            "example": {
                "nik": "EMP001",
                "full_name": "John Doe",
                "email": "john.doe@company.com",
                "password": "password123",
                "phone": "+628123456789"
            }
        }


class UpdateEmployeeRequest(BaseModel):
    """Request to update an existing employee"""
    full_name: Optional[str] = Field(None, min_length=1, description="Full name")
    email: Optional[str] = Field(None, description="Email address")
    password: Optional[str] = Field(None, min_length=6, description="Password (optional, will be hashed)")
    phone: Optional[str] = Field(None, description="Phone number")
    
    class Config:
        json_schema_extra = {
            "example": {
                "full_name": "John Doe Updated",
                "email": "john.doe.updated@company.com",
                "password": "newpassword123",
                "phone": "+628123456789"
            }
        }


class EmployeeResponse(BaseModel):
    """Employee information response"""
    nik: str
    full_name: str
    email: Optional[str]
    phone: Optional[str]
    join_date: Optional[str] = None  # Date when employee joined
    assigned_slot_id: Optional[str] = None  # Slot ID dari assignment jika ada
    auth_migrated: Optional[bool] = False  # Flag apakah sudah di-migrate ke Supabase Auth
    auth_user_id: Optional[str] = None  # UUID dari auth.users.id jika sudah di-migrate


# ========================================
# ASSIGNMENT MODELS
# ========================================

class CreateAssignmentRequest(BaseModel):
    """Request to create an assignment (link employee to slot)"""
    nik: str = Field(..., min_length=1, description="NIK employee")
    slot_id: str = Field(..., min_length=1, description="Slot ID")
    is_active: bool = Field(default=True, description="Is assignment active")
    effective_date: Optional[str] = Field(None, description="Tanggal efektif (YYYY-MM-DD). NULL = current operations, DATE = future plan. Planner hanya boleh create dengan effective_date > today.")
    
    class Config:
        json_schema_extra = {
            "example": {
                "nik": "EMP001",
                "slot_id": "SPV-BDG-A",
                "is_active": True,
                "effective_date": "2025-02-01"
            }
        }


class UpdateAssignmentRequest(BaseModel):
    """Request to update an existing assignment"""
    slot_id: Optional[str] = Field(None, min_length=1, description="Slot ID")
    is_active: Optional[bool] = Field(None, description="Is assignment active")
    effective_date: Optional[str] = Field(None, description="Tanggal efektif (YYYY-MM-DD). NULL = current operations, DATE = future plan. Planner hanya boleh edit dengan effective_date > today.")
    
    class Config:
        json_schema_extra = {
            "example": {
                "slot_id": "SPV-BDG-B",
                "is_active": False,
                "effective_date": "2025-02-01"
            }
        }


class AssignmentResponse(BaseModel):
    """Assignment information response"""
    nik: str
    slot_id: str
    is_active: bool
    effective_date: Optional[str] = None  # Tanggal efektif (YYYY-MM-DD). NULL = current operations
    employee_name: Optional[str] = None
    slot_job_title: Optional[str] = None


# ========================================
# LIST RESPONSES
# ========================================

class PaginationInfo(BaseModel):
    """Pagination information"""
    page: int
    limit: int
    total: int
    total_pages: int
    has_next: bool
    has_prev: bool


class SlotListResponse(BaseModel):
    """List of slots with pagination"""
    status: str = Field(default="success")
    slots: List[SlotResponse]
    pagination: PaginationInfo


class EmployeeListResponse(BaseModel):
    """List of employees with pagination"""
    status: str = Field(default="success")
    employees: List[EmployeeResponse]
    pagination: PaginationInfo


class AssignmentListResponse(BaseModel):
    """List of assignments with pagination"""
    status: str = Field(default="success")
    assignments: List[AssignmentResponse]
    pagination: PaginationInfo

