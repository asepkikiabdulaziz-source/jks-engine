"""
Position History Models
=======================
Pydantic models for employee position history endpoints.
"""

from typing import List, Optional
from pydantic import BaseModel, Field
from datetime import date


# ========================================
# POSITION HISTORY MODELS
# ========================================

class CreatePositionHistoryRequest(BaseModel):
    """Request to create a new position history record"""
    employee_nik: str = Field(..., min_length=1, description="NIK employee")
    job_title_code: str = Field(..., min_length=1, description="Job title code (SALESMAN, SPV, BM, RBM, etc)")
    depo_id: Optional[str] = Field(None, description="Depo ID (untuk scope DEPO)")
    branch_id: Optional[str] = Field(None, description="Branch ID (untuk scope BRANCH)")
    region_id: Optional[str] = Field(None, description="Region ID (untuk scope REGION)")
    effective_date: date = Field(..., description="Tanggal mulai posisi")
    end_date: Optional[date] = Field(None, description="Tanggal akhir posisi (NULL = active)")
    notes: Optional[str] = Field(None, description="Catatan perubahan")
    
    class Config:
        json_schema_extra = {
            "example": {
                "employee_nik": "EMP001",
                "job_title_code": "SALESMAN",
                "depo_id": "1000580",
                "branch_id": None,
                "region_id": None,
                "effective_date": "2025-01-01",
                "end_date": None,
                "notes": "Mutasi dari depo lain"
            }
        }


class UpdatePositionHistoryRequest(BaseModel):
    """Request to update an existing position history record"""
    job_title_code: Optional[str] = Field(None, min_length=1, description="Job title code")
    depo_id: Optional[str] = Field(None, description="Depo ID")
    branch_id: Optional[str] = Field(None, description="Branch ID")
    region_id: Optional[str] = Field(None, description="Region ID")
    effective_date: Optional[date] = Field(None, description="Tanggal mulai posisi")
    end_date: Optional[date] = Field(None, description="Tanggal akhir posisi")
    notes: Optional[str] = Field(None, description="Catatan perubahan")
    
    class Config:
        json_schema_extra = {
            "example": {
                "job_title_code": "SPV",
                "depo_id": None,
                "branch_id": "R14.01",
                "region_id": None,
                "effective_date": "2025-01-15",
                "end_date": None,
                "notes": "Promosi ke SPV"
            }
        }


class PositionHistoryResponse(BaseModel):
    """Position history information response"""
    id: str
    employee_nik: str
    employee_name: Optional[str] = None  # Full name from master_employee
    job_title_code: str
    job_title_name: Optional[str] = None
    depo_id: Optional[str] = None
    depo_name: Optional[str] = None  # Depo name from master_depos
    branch_id: Optional[str] = None
    branch_name: Optional[str] = None  # Branch name from master_branches
    region_id: Optional[str] = None
    region_name: Optional[str] = None  # Region name from master_regions
    location_display: Optional[str] = None  # Formatted location display
    effective_date: date
    end_date: Optional[date] = None
    created_at: Optional[str] = None
    created_by: Optional[str] = None
    notes: Optional[str] = None
    is_active: bool = Field(default=False, description="Apakah posisi ini masih aktif (end_date IS NULL)")


class PositionHistoryListResponse(BaseModel):
    """List of position history with pagination"""
    status: str = Field(default="success")
    positions: List[PositionHistoryResponse]
    pagination: dict  # PaginationInfo format


class EligibleEmployeeResponse(BaseModel):
    """Eligible employee for slot assignment"""
    nik: str
    full_name: str
    email: Optional[str] = None
    phone: Optional[str] = None
    job_title_code: str
    job_title_name: Optional[str] = None
    depo_id: Optional[str] = None
    branch_id: Optional[str] = None
    region_id: Optional[str] = None
    is_assigned: bool = Field(default=False, description="Apakah sudah di-assign ke slot lain")
    assigned_slot_id: Optional[str] = None


class EligibleEmployeesResponse(BaseModel):
    """Response for eligible employees for slot"""
    status: str = Field(default="success")
    eligible_employees: List[EligibleEmployeeResponse]
    slot_location: dict  # {slot_id, depo_id, branch_id, region_id}
    cost_centre_filter: Optional[str] = None
    total_eligible: int

