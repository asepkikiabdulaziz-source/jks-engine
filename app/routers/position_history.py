"""
Position History Router
Handles employee position history endpoints (CRUD position history, eligible employees)
"""
from fastapi import APIRouter, HTTPException, Depends, Request, Path
from typing import Optional, Dict, List, Any, Tuple, Set
from datetime import date, timedelta

from app.auth import get_current_user, check_permission
from app.models.position_history import (
    CreatePositionHistoryRequest, UpdatePositionHistoryRequest,
    PositionHistoryResponse, PositionHistoryListResponse,
    EligibleEmployeesResponse, EligibleEmployeeResponse
)
from app.core.config import settings
from app.core.logger import logger
from app.core.supabase_singleton import supabase
from app.core.rate_limit import limiter
from app.core.path_validators import validate_position_id
from app.core.cache import get_cached_batch_lookup, get_cached_single_record

# Initialize router
router = APIRouter(prefix="/api/user-management", tags=["Position History"])

# Supabase client (process-wide singleton)


# ========================================
# HELPER FUNCTIONS
# ========================================

def get_scope_type_from_job_title(job_title_code: str) -> str:
    """
    Derive scope_type dari ref_job_title berdasarkan req_* fields.
    Zero hardcode - semua dari database.
    
    Returns:
        'DEPO', 'BRANCH', 'REGION', or 'ALL'
    """
    try:
        # ✅ OPTIMIZED: Query ref_job_title dengan cache (TTL: 15 menit)
        req = get_cached_single_record(
            table_name="ref_job_title",
            field="code",
            value=job_title_code,
            select_fields="code, req_region, req_branch, req_depo"
        )
        
        if not req or not req.get('code'):
            raise ValueError(f"Job title {job_title_code} not found or inactive")
        
        # Derive scope_type (zero hardcode)
        if req.get('req_depo'):
            return 'DEPO'
        elif req.get('req_branch') and not req.get('req_depo'):
            return 'BRANCH'
        elif req.get('req_region') and not req.get('req_branch') and not req.get('req_depo'):
            return 'REGION'
        else:
            return 'ALL'
    
    except Exception as e:
        logger.error(f"Failed to get scope_type for {job_title_code}: {e}", exc_info=True)
        raise ValueError(f"Failed to get scope_type: {str(e)}")


def validate_position_history_location(job_title_code: str, depo_id: Optional[str], 
                                       branch_id: Optional[str], region_id: Optional[str]):
    """
    Validate position history location berdasarkan scope dari job_title.
    """
    scope_type = get_scope_type_from_job_title(job_title_code)
    
    if scope_type == 'DEPO':
        if not depo_id:
            raise ValueError(f"{job_title_code} requires depo_id")
        if branch_id or region_id:
            raise ValueError(f"{job_title_code} should not have branch_id or region_id")
    
    elif scope_type == 'BRANCH':
        if not branch_id:
            raise ValueError(f"{job_title_code} requires branch_id")
        if depo_id or region_id:
            raise ValueError(f"{job_title_code} should not have depo_id or region_id")
    
    elif scope_type == 'REGION':
        if not region_id:
            raise ValueError(f"{job_title_code} requires region_id")
        if depo_id or branch_id:
            raise ValueError(f"{job_title_code} should not have depo_id or branch_id")
    
    elif scope_type == 'ALL':
        if depo_id or branch_id or region_id:
            raise ValueError(f"{job_title_code} should not have location constraints")


# ========================================
# POSITION HISTORY HELPER FUNCTIONS (Refactored for Single Responsibility)
# ========================================

def _build_position_history_queries(
    employee_nik: Optional[str],
    job_title_code: Optional[str],
    depo_id: Optional[str],
    branch_id: Optional[str],
    region_id: Optional[str],
    is_active: Optional[bool],
    offset: int,
    limit: int
) -> Tuple[Any, Any]:
    """
    Build COUNT and data queries for position history with all filters applied.
    
    Args:
        employee_nik: Optional employee_nik filter
        job_title_code: Optional job_title_code filter
        depo_id: Optional depo_id filter
        branch_id: Optional branch_id filter
        region_id: Optional region_id filter
        is_active: Optional is_active filter (null check on end_date)
        offset: Pagination offset
        limit: Pagination limit
        
    Returns:
        Tuple of (count_query, data_query)
    """
    # Build COUNT query (minimal - hanya primary key untuk performa lebih baik)
    count_query = supabase.table("employee_position_history").select("id", count="exact")
    
    # Apply semua filter ke COUNT query
    if employee_nik:
        count_query = count_query.eq("employee_nik", employee_nik)
    if job_title_code:
        count_query = count_query.eq("job_title_code", job_title_code)
    if depo_id:
        count_query = count_query.eq("depo_id", depo_id)
    if branch_id:
        count_query = count_query.eq("branch_id", branch_id)
    if region_id:
        count_query = count_query.eq("region_id", region_id)
    if is_active is not None:
        if is_active:
            count_query = count_query.is_("end_date", "null")
        else:
            count_query = count_query.not_.is_("end_date", "null")
    
    # Build data query (tanpa count untuk performa lebih baik)
    data_query = supabase.table("employee_position_history").select("*")
    
    # Apply semua filter yang sama ke data query
    if employee_nik:
        data_query = data_query.eq("employee_nik", employee_nik)
    if job_title_code:
        data_query = data_query.eq("job_title_code", job_title_code)
    if depo_id:
        data_query = data_query.eq("depo_id", depo_id)
    if branch_id:
        data_query = data_query.eq("branch_id", branch_id)
    if region_id:
        data_query = data_query.eq("region_id", region_id)
    if is_active is not None:
        if is_active:
            data_query = data_query.is_("end_date", "null")
        else:
            data_query = data_query.not_.is_("end_date", "null")
    
    # Apply pagination ke data query
    data_query = data_query.order("effective_date", desc=True).range(offset, offset + limit - 1)
    
    return count_query, data_query


def _extract_unique_ids_from_positions(positions_data: List[Dict[str, Any]]) -> Tuple[List[str], List[str], List[str], List[str], List[str]]:
    """
    Extract unique IDs from positions data for batch lookup.
    
    Args:
        positions_data: List of position dictionaries from database
        
    Returns:
        Tuple of (job_title_codes, employee_niks, depo_ids, branch_ids, region_ids)
    """
    job_title_codes = list(set([p.get('job_title_code') for p in (positions_data or []) if p.get('job_title_code')]))
    employee_niks = list(set([p.get('employee_nik') for p in (positions_data or []) if p.get('employee_nik')]))
    depo_ids = list(set([p.get('depo_id') for p in (positions_data or []) if p.get('depo_id')]))
    branch_ids = list(set([p.get('branch_id') for p in (positions_data or []) if p.get('branch_id')]))
    region_ids = list(set([p.get('region_id') for p in (positions_data or []) if p.get('region_id')]))
    
    return job_title_codes, employee_niks, depo_ids, branch_ids, region_ids


def _fetch_position_history_lookup_data(
    job_title_codes: List[str],
    employee_niks: List[str],
    depo_ids: List[str],
    branch_ids: List[str],
    region_ids: List[str]
) -> Tuple[Dict[str, str], Dict[str, str], Dict[str, str], Dict[str, str], Dict[str, str]]:
    """
    Fetch all lookup data needed for position history response.
    
    Args:
        job_title_codes: List of job_title_codes to lookup
        employee_niks: List of employee_niks to lookup
        depo_ids: List of depo_ids to lookup
        branch_ids: List of branch_ids to lookup
        region_ids: List of region_ids to lookup
        
    Returns:
        Tuple of (job_title_map, employee_map, depo_map, branch_map, region_map)
    """
    job_title_map = {}
    employee_map = {}
    depo_map = {}
    branch_map = {}
    region_map = {}
    
    # Fetch job titles
    if job_title_codes:
        try:
            job_titles = get_cached_batch_lookup(
                table_name="ref_job_title",
                field="code",
                values=job_title_codes,
                select_fields="code, name",
                return_dict=True,
                key_field="code"
            )
            job_title_map = {code: data.get('name') for code, data in job_titles.items() if data.get('name')}
        except Exception as e:
            logger.warning(f"Could not fetch job title names: {e}", exc_info=True)
    
    # Fetch employees
    if employee_niks:
        try:
            employees = get_cached_batch_lookup(
                table_name="master_employee",
                field="nik",
                values=employee_niks,
                select_fields="nik, full_name",
                return_dict=True,
                key_field="nik"
            )
            employee_map = {nik: data.get('full_name') for nik, data in employees.items() if data.get('full_name')}
        except Exception as e:
            logger.warning(f"Could not fetch employee names: {e}", exc_info=True)
    
    # Fetch depos
    if depo_ids:
        try:
            depos = get_cached_batch_lookup(
                table_name="master_depos",
                field="depo_id",
                values=depo_ids,
                select_fields="depo_id, depo_name",
                return_dict=True,
                key_field="depo_id"
            )
            depo_map = {depo_id: data.get('depo_name') for depo_id, data in depos.items() if data.get('depo_name')}
        except Exception as e:
            logger.warning(f"Could not fetch depo names: {e}", exc_info=True)
    
    # Fetch branches
    if branch_ids:
        try:
            branches = get_cached_batch_lookup(
                table_name="master_branches",
                field="branch_id",
                values=branch_ids,
                select_fields="branch_id, branch_name",
                return_dict=True,
                key_field="branch_id"
            )
            branch_map = {branch_id: data.get('branch_name') for branch_id, data in branches.items() if data.get('branch_name')}
        except Exception as e:
            logger.warning(f"Could not fetch branch names: {e}", exc_info=True)
    
    # Fetch regions
    if region_ids:
        try:
            regions = get_cached_batch_lookup(
                table_name="master_regions",
                field="region_id",
                values=region_ids,
                select_fields="region_id, region_name",
                return_dict=True,
                key_field="region_id"
            )
            region_map = {region_id: data.get('region_name') for region_id, data in regions.items() if data.get('region_name')}
        except Exception as e:
            logger.warning(f"Could not fetch region names: {e}", exc_info=True)
    
    return job_title_map, employee_map, depo_map, branch_map, region_map


def _build_location_display(
    depo_id: Optional[str],
    branch_id: Optional[str],
    region_id: Optional[str],
    depo_map: Dict[str, str],
    branch_map: Dict[str, str],
    region_map: Dict[str, str]
) -> str:
    """
    Build location display string with priority: depo > branch > region.
    
    Args:
        depo_id: Optional depo_id
        branch_id: Optional branch_id
        region_id: Optional region_id
        depo_map: Map of depo_id -> depo_name
        branch_map: Map of branch_id -> branch_name
        region_map: Map of region_id -> region_name
        
    Returns:
        Formatted location display string
    """
    if depo_id:
        depo_name = depo_map.get(depo_id, '')
        return f"{depo_id} - {depo_name}" if depo_name else depo_id
    elif branch_id:
        branch_name = branch_map.get(branch_id, '')
        return f"{branch_id} - {branch_name}" if branch_name else branch_id
    elif region_id:
        region_name = region_map.get(region_id, '')
        return f"{region_id} - {region_name}" if region_name else region_id
    else:
        return '-'


def _build_position_history_response(
    positions_data: List[Dict[str, Any]],
    job_title_map: Dict[str, str],
    employee_map: Dict[str, str],
    depo_map: Dict[str, str],
    branch_map: Dict[str, str],
    region_map: Dict[str, str]
) -> List[PositionHistoryResponse]:
    """
    Build PositionHistoryResponse objects from positions data with lookup maps applied.
    
    Args:
        positions_data: List of position dictionaries from database
        job_title_map: Map of job_title_code -> job_title_name
        employee_map: Map of employee_nik -> employee_name
        depo_map: Map of depo_id -> depo_name
        branch_map: Map of branch_id -> branch_name
        region_map: Map of region_id -> region_name
        
    Returns:
        List of PositionHistoryResponse objects
    """
    positions = []
    
    for pos in (positions_data or []):
        location_display = _build_location_display(
            pos.get('depo_id'),
            pos.get('branch_id'),
            pos.get('region_id'),
            depo_map,
            branch_map,
            region_map
        )
        
        positions.append(PositionHistoryResponse(
            id=pos.get('id'),
            employee_nik=pos.get('employee_nik'),
            employee_name=employee_map.get(pos.get('employee_nik')),
            job_title_code=pos.get('job_title_code'),
            job_title_name=job_title_map.get(pos.get('job_title_code')),
            depo_id=pos.get('depo_id'),
            depo_name=depo_map.get(pos.get('depo_id')),
            branch_id=pos.get('branch_id'),
            branch_name=branch_map.get(pos.get('branch_id')),
            region_id=pos.get('region_id'),
            region_name=region_map.get(pos.get('region_id')),
            location_display=location_display,
            effective_date=pos.get('effective_date'),
            end_date=pos.get('end_date'),
            created_at=pos.get('created_at'),
            created_by=pos.get('created_by'),
            notes=pos.get('notes'),
            is_active=pos.get('end_date') is None
        ))
    
    return positions


# ========================================
# POSITION HISTORY ENDPOINTS
# ========================================

@router.get("/position-history")
@limiter.limit(f"{settings.rate_limit_per_minute}/minute")
def get_position_history(
    request: Request,
    current_user = Depends(get_current_user),
    page: int = 1,
    limit: int = 50,
    employee_nik: Optional[str] = None,
    job_title_code: Optional[str] = None,
    depo_id: Optional[str] = None,
    branch_id: Optional[str] = None,
    region_id: Optional[str] = None,
    is_active: Optional[bool] = None
):
    """
    Get position history dengan pagination dan filtering.
    Requires employee.view permission.
    REFACTORED: Now uses modular helper functions for better maintainability.
    """
    try:
        if not check_permission(current_user, "employee.view"):
            raise HTTPException(403, "Permission denied. Required: employee.view")
        
        # Validate and limit page size
        limit = min(max(1, limit), 200)
        page = max(1, page)
        offset = (page - 1) * limit
        
        # Build queries
        count_query, data_query = _build_position_history_queries(
            employee_nik, job_title_code, depo_id, branch_id, region_id, is_active, offset, limit
        )
        
        # Execute queries
        count_res = count_query.execute()
        positions_res = data_query.execute()
        
        # Extract unique IDs for batch lookup
        job_title_codes, employee_niks, depo_ids, branch_ids, region_ids = _extract_unique_ids_from_positions(
            positions_res.data or []
        )
        
        # Fetch lookup data
        job_title_map, employee_map, depo_map, branch_map, region_map = _fetch_position_history_lookup_data(
            job_title_codes, employee_niks, depo_ids, branch_ids, region_ids
        )
        
        # Build response
        positions = _build_position_history_response(
            positions_res.data or [],
            job_title_map, employee_map, depo_map, branch_map, region_map
        )
        
        # Get total count and build pagination
        try:
            total = count_res.count if hasattr(count_res, 'count') and count_res.count is not None else 0
        except Exception as e:
            logger.warning(f"Error getting count: {e}")
            total = len(positions) if positions else 0
        total_pages = (total + limit - 1) // limit
        
        return PositionHistoryListResponse(
            status="success",
            positions=positions,
            pagination={
                "page": page,
                "limit": limit,
                "total": total,
                "total_pages": total_pages,
                "has_next": page < total_pages,
                "has_prev": page > 1
            }
        )
    
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"get_position_history failed: {e}", exc_info=True)
        raise HTTPException(500, f"Failed to get position history: {str(e)}")


@router.get("/position-history/{position_id}")
@limiter.limit(f"{settings.rate_limit_per_minute}/minute")
def get_position_history_by_id(
    request: Request,
    position_id: str = Path(..., description="Position History ID"),
    current_user = Depends(get_current_user)
) -> PositionHistoryResponse:
    """
    Get a single position history record by ID.
    Requires employee.view permission.
    """
    try:
        if not check_permission(current_user, "employee.view"):
            raise HTTPException(403, "Permission denied. Required: employee.view")
        
        # Validate position_id
        position_id = validate_position_id(position_id)
        
        # Get position
        pos_res = supabase.table("employee_position_history").select("*").eq("id", position_id).execute()
        if not pos_res.data:
            raise HTTPException(404, f"Position history dengan ID {position_id} tidak ditemukan")
        
        pos = pos_res.data[0]
        
        # Get related data sequentially (avoids thread explosion under high concurrency)
        # ✅ OPTIMIZED: Use cache untuk single record lookups
        job_title_data = get_cached_single_record("ref_job_title", "code", pos.get('job_title_code'), select_fields="code, name") if pos.get('job_title_code') else None
        employee_data = get_cached_single_record("master_employee", "nik", pos.get('employee_nik'), select_fields="nik, full_name") if pos.get('employee_nik') else None
        depo_data = get_cached_single_record("master_depos", "depo_id", pos.get('depo_id'), select_fields="depo_id, depo_name") if pos.get('depo_id') else None
        branch_data = get_cached_single_record("master_branches", "branch_id", pos.get('branch_id'), select_fields="branch_id, branch_name") if pos.get('branch_id') else None
        region_data = get_cached_single_record("master_regions", "region_id", pos.get('region_id'), select_fields="region_id, region_name") if pos.get('region_id') else None
        
        # Build location display
        location_display = '-'
        if pos.get('depo_id'):
            depo_name = depo_data.get('depo_name') if depo_data else ''
            location_display = f"{pos.get('depo_id')} - {depo_name}" if depo_name else pos.get('depo_id')
        elif pos.get('branch_id'):
            branch_name = branch_data.get('branch_name') if branch_data else ''
            location_display = f"{pos.get('branch_id')} - {branch_name}" if branch_name else pos.get('branch_id')
        elif pos.get('region_id'):
            region_name = region_data.get('region_name') if region_data else ''
            location_display = f"{pos.get('region_id')} - {region_name}" if region_name else pos.get('region_id')
        
        return PositionHistoryResponse(
            id=pos.get('id'),
            employee_nik=pos.get('employee_nik'),
            employee_name=employee_data.get('full_name') if employee_data else None,
            job_title_code=pos.get('job_title_code'),
            job_title_name=job_title_data.get('name') if job_title_data else None,
            depo_id=pos.get('depo_id'),
            depo_name=depo_data.get('depo_name') if depo_data else None,
            branch_id=pos.get('branch_id'),
            branch_name=branch_data.get('branch_name') if branch_data else None,
            region_id=pos.get('region_id'),
            region_name=region_data.get('region_name') if region_data else None,
            location_display=location_display,
            effective_date=pos.get('effective_date'),
            end_date=pos.get('end_date'),
            created_at=pos.get('created_at'),
            created_by=pos.get('created_by'),
            notes=pos.get('notes'),
            is_active=pos.get('end_date') is None
        )
    
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"get_position_history_by_id failed: {e}", exc_info=True)
        raise HTTPException(500, f"Failed to get position history: {str(e)}")


@router.post("/position-history")
@limiter.limit(f"{settings.rate_limit_per_minute}/minute")
def create_position_history(
    request: Request,
    payload: CreatePositionHistoryRequest,
    current_user = Depends(get_current_user)
):
    """
    Create a new position history record.
    Requires employee.create permission.
    Validates location berdasarkan scope dari job_title.
    """
    try:
        if not check_permission(current_user, "employee.create"):
            raise HTTPException(403, "Permission denied. Required: employee.create")
        
        # Validate location berdasarkan scope
        validate_position_history_location(
            payload.job_title_code,
            payload.depo_id,
            payload.branch_id,
            payload.region_id
        )
        
        # Check if employee exists
        emp_res = supabase.table("master_employee").select("nik").eq("nik", payload.employee_nik).execute()
        if not emp_res.data:
            raise HTTPException(404, f"Employee dengan NIK {payload.employee_nik} tidak ditemukan")
        
        # ✅ OPTIMIZED: Check if job_title exists dengan cache
        jt_data = get_cached_single_record("ref_job_title", "code", payload.job_title_code, select_fields="code")
        if not jt_data:
            raise HTTPException(404, f"Job title {payload.job_title_code} tidak ditemukan atau tidak aktif")
        
        # If creating active position (end_date IS NULL), check if there's an active position
        if payload.effective_date and payload.end_date is None:
            # Check if employee already has an active position
            active_pos_res = supabase.table("employee_position_history").select("id, effective_date").eq("employee_nik", payload.employee_nik).is_("end_date", "null").execute()
            
            if active_pos_res.data:
                # Employee has active position - auto-end it (end_date = effective_date baru - 1 hari)
                end_date_previous = payload.effective_date - timedelta(days=1)
                
                # Validate: end_date_previous must be >= effective_date of active position
                active_effective_date = active_pos_res.data[0].get('effective_date')
                if isinstance(active_effective_date, str):
                    from datetime import datetime
                    active_effective_date = datetime.fromisoformat(active_effective_date).date()
                
                if end_date_previous < active_effective_date:
                    raise HTTPException(400, f"Cannot create new position: effective_date baru ({payload.effective_date}) terlalu dekat dengan posisi aktif yang dimulai {active_effective_date}. Minimal gap 1 hari.")
                
                # End current active position
                supabase.table("employee_position_history").update({
                    "end_date": end_date_previous.isoformat() if isinstance(end_date_previous, date) else str(end_date_previous)
                }).eq("employee_nik", payload.employee_nik).is_("end_date", "null").execute()
        
        # Create position history
        pos_data = {
            "employee_nik": payload.employee_nik,
            "job_title_code": payload.job_title_code,
            "depo_id": payload.depo_id,
            "branch_id": payload.branch_id,
            "region_id": payload.region_id,
            "effective_date": payload.effective_date.isoformat() if isinstance(payload.effective_date, date) else str(payload.effective_date),
            "end_date": payload.end_date.isoformat() if payload.end_date and isinstance(payload.end_date, date) else (None if payload.end_date is None else str(payload.end_date)),
            "created_by": current_user.login_code or current_user.email,
            "notes": payload.notes
        }
        
        pos_res = supabase.table("employee_position_history").insert(pos_data).execute()
        if not pos_res.data:
            raise HTTPException(500, "Gagal membuat position history")
        
        # Get job title name
        # ✅ OPTIMIZED: Get job title name dengan cache
        jt_data = get_cached_single_record("ref_job_title", "code", payload.job_title_code, select_fields="name")
        job_title_name = jt_data.get('name') if jt_data else None
        
        return {
            "status": "success",
            "message": f"Position history berhasil dibuat untuk {payload.employee_nik}",
            "position": PositionHistoryResponse(
                id=pos_res.data[0].get('id'),
                employee_nik=pos_res.data[0].get('employee_nik'),
                job_title_code=pos_res.data[0].get('job_title_code'),
                job_title_name=job_title_name,
                depo_id=pos_res.data[0].get('depo_id'),
                branch_id=pos_res.data[0].get('branch_id'),
                region_id=pos_res.data[0].get('region_id'),
                effective_date=pos_res.data[0].get('effective_date'),
                end_date=pos_res.data[0].get('end_date'),
                created_at=pos_res.data[0].get('created_at'),
                created_by=pos_res.data[0].get('created_by'),
                notes=pos_res.data[0].get('notes'),
                is_active=pos_res.data[0].get('end_date') is None
            )
        }
    
    except HTTPException:
        raise
    except ValueError as e:
        raise HTTPException(400, str(e))
    except Exception as e:
        logger.error(f"create_position_history failed: {e}", exc_info=True)
        raise HTTPException(500, f"Failed to create position history: {str(e)}")


# ========================================
# ELIGIBLE EMPLOYEES ENDPOINT
# ========================================

@router.get("/employees/eligible-for-slot")
@limiter.limit(f"{settings.rate_limit_per_minute}/minute")
def get_eligible_employees_for_slot(
    request: Request,
    slot_id: str,
    current_user = Depends(get_current_user)
):
    """
    Get employees eligible untuk di-assign ke slot tertentu.
    Filter berdasarkan location dari employee_position_history yang sesuai dengan slot location.
    
    Use case: Slot di Lumajang → hanya show employees dengan depo_id/branch_id/region_id = Lumajang
    """
    try:
        if not check_permission(current_user, "assignment.view"):
            raise HTTPException(403, "Permission denied. Required: assignment.view")
        
        # 1. Get slot information (job_title and location)
        slot_res = supabase.table("master_slots").select("job_title, depo_id, branch_id, region_id").eq("slot_id", slot_id).execute()
        if not slot_res.data:
            raise HTTPException(404, f"Slot {slot_id} tidak ditemukan")
        
        slot = slot_res.data[0]
        slot_job_title = slot.get('job_title')
        slot_depo_id = slot.get('depo_id')
        slot_branch_id = slot.get('branch_id')
        slot_region_id = slot.get('region_id')
        
        if not slot_job_title:
            raise HTTPException(400, f"Slot {slot_id} tidak memiliki job_title. Please set job_title for this slot first.")
        
        # ✅ OPTIMIZED: 2. Get job_title requirements dengan cache
        job_title_info = get_cached_single_record(
            "ref_job_title",
            "code",
            slot_job_title,
            select_fields="code, name, req_region, req_branch, req_depo"
        )
        
        if not job_title_info:
            raise HTTPException(404, f"Job title {slot_job_title} tidak ditemukan atau tidak aktif")
        scope_type = get_scope_type_from_job_title(slot_job_title)
        
        # 3. Query employees from position history with matching job_title_code
        pos_query = supabase.table("employee_position_history").select("employee_nik, depo_id, branch_id, region_id")
        pos_query = pos_query.eq("job_title_code", slot_job_title).is_("end_date", "null")
        
        # 4. Filter by location based on scope
        if scope_type == 'DEPO':
            if slot_depo_id:
                pos_query = pos_query.eq("depo_id", slot_depo_id)
            else:
                # Slot tidak punya depo_id, tidak ada employee eligible
                return EligibleEmployeesResponse(
                    status="success",
                    eligible_employees=[],
                    slot_location={
                        "slot_id": slot_id,
                        "depo_id": slot_depo_id,
                        "branch_id": slot_branch_id,
                        "region_id": slot_region_id
                    },
                    cost_centre_filter=None,
                    total_eligible=0
                )
        elif scope_type == 'BRANCH':
            if slot_branch_id:
                pos_query = pos_query.eq("branch_id", slot_branch_id)
            else:
                # Slot tidak punya branch_id, tidak ada employee eligible
                return EligibleEmployeesResponse(
                    status="success",
                    eligible_employees=[],
                    slot_location={
                        "slot_id": slot_id,
                        "depo_id": slot_depo_id,
                        "branch_id": slot_branch_id,
                        "region_id": slot_region_id
                    },
                    cost_centre_filter=None,
                    total_eligible=0
                )
        elif scope_type == 'REGION':
            if slot_region_id:
                pos_query = pos_query.eq("region_id", slot_region_id)
            else:
                # Slot tidak punya region_id, tidak ada employee eligible
                return EligibleEmployeesResponse(
                    status="success",
                    eligible_employees=[],
                    slot_location={
                        "slot_id": slot_id,
                        "depo_id": slot_depo_id,
                        "branch_id": slot_branch_id,
                        "region_id": slot_region_id
                    },
                    cost_centre_filter=None,
                    total_eligible=0
                )
        elif scope_type == 'ALL':
            # Semua employees dengan job_title ini eligible (tidak perlu filter location)
            pass
        
        pos_res = pos_query.execute()
        
        # Get employee NIKs
        eligible_niks = [p.get('employee_nik') for p in (pos_res.data or []) if p.get('employee_nik')]
        
        if not eligible_niks:
            return EligibleEmployeesResponse(
                status="success",
                eligible_employees=[],
                slot_location={
                    "slot_id": slot_id,
                    "depo_id": slot_depo_id,
                    "branch_id": slot_branch_id,
                    "region_id": slot_region_id
                },
                cost_centre_filter=None,
                total_eligible=0
            )
        
        # Get employee details
        emp_res = supabase.table("master_employee").select(
            "nik, full_name, email"
        ).in_("nik", eligible_niks).execute()
        
        # Get current positions
        pos_map = {p.get('employee_nik'): p for p in (pos_res.data or [])}
        
        # Get job title name
        jt_name = job_title_info.get('name', slot_job_title)
        
        # ✅ PERBAIKAN: Check which employees already assigned dengan filter effective_date dan end_date
        # Hanya current assignments (effective dan belum berakhir)
        today = date.today()
        today_str = today.isoformat()
        
        assignment_res = supabase.table("master_assignment").select(
            "nik, slot_id, effective_date, end_date"
        ).in_("nik", eligible_niks).eq("is_active", True).execute()
        
        # Filter effective_date dan end_date: Hanya current assignments
        current_assignments = []
        if assignment_res.data:
            for assignment in assignment_res.data:
                assignment_effective_date = assignment.get("effective_date")
                assignment_end_date = assignment.get("end_date")
                
                # Check if assignment is effective on today
                is_effective = (assignment_effective_date is None or assignment_effective_date <= today_str)
                
                # Check if assignment hasn't ended yet on today
                not_ended = (assignment_end_date is None or assignment_end_date > today_str)
                
                # Include assignment yang efektif dan belum berakhir pada today
                if is_effective and not_ended:
                    current_assignments.append(assignment)
        
        assigned_map = {a.get('nik'): a.get('slot_id') for a in current_assignments if a.get("nik") and a.get("slot_id")}
        
        # Build eligible employees list
        eligible_employees = []
        for emp in (emp_res.data or []):
            nik = emp.get('nik')
            pos = pos_map.get(nik, {})
            
            eligible_employees.append(EligibleEmployeeResponse(
                nik=nik,
                full_name=emp.get('full_name', ''),
                email=emp.get('email'),
                phone=None,  # Phone column doesn't exist in master_employee
                job_title_code=slot_job_title,
                job_title_name=jt_name,
                depo_id=pos.get('depo_id'),
                branch_id=pos.get('branch_id'),
                region_id=pos.get('region_id'),
                is_assigned=nik in assigned_map,
                assigned_slot_id=assigned_map.get(nik)
            ))
        
        return EligibleEmployeesResponse(
            status="success",
            eligible_employees=eligible_employees,
            slot_location={
                "slot_id": slot_id,
                "depo_id": slot_depo_id,
                "branch_id": slot_branch_id,
                "region_id": slot_region_id
            },
            cost_centre_filter=None,  # Not used, location filter sudah berdasarkan scope
            total_eligible=len(eligible_employees)
        )
    
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"get_eligible_employees_for_slot failed: {e}", exc_info=True)
        raise HTTPException(500, f"Failed to get eligible employees: {str(e)}")


