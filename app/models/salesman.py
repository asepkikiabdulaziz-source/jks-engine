"""
Salesman Management Models
Pydantic models for salesman/position management endpoints
"""
from pydantic import BaseModel, Field
from typing import Optional


class CreateSalesmanRequest(BaseModel):
    """Request to create a new salesman position/slot"""
    depo_id: str = Field(..., min_length=1, max_length=20, description="Depot ID")
    team_type: str = Field(..., min_length=1, max_length=50, description="Team type (e.g., TX2, AEP)")
    nik: Optional[str] = Field(None, description="Employee NIK (optional, can be vacant initially)")


class UpdateSalesmanRequest(BaseModel):
    """
    Comprehensive update request for salesman position.
    Handles: team type change, employee reassignment, status change.
    """
    team_type: Optional[str] = Field(None, max_length=50, description="New team type (e.g., 'TX2', 'AEP')")
    nik: Optional[str] = Field(None, description="Employee NIK, or None for VACANT")
    status: str = Field(..., description="Status: 'ACTIVE', 'VACANT', or 'NON_AKTIF'")
    effective_date: Optional[str] = Field(None, description="Effective date (YYYY-MM-DD). If future date, current assignment won't be changed until that date")


class UpdateTeamTypeRequest(BaseModel):
    """Request to update team type for a salesman position"""
    team_type: str = Field(..., min_length=1, max_length=50, description="New team type")


class ReassignEmployeeRequest(BaseModel):
    """Request to reassign employee to a salesman position"""
    nik: str = Field(..., description="NIK of new employee")

