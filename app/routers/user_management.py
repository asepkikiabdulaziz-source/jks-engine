"""
User Management Router
Handles all user management endpoints (slots, employees, assignments)
"""
from fastapi import APIRouter, HTTPException, Depends, Request, Path, Query
from typing import Optional, Dict, List, Any, Tuple, Set
from datetime import datetime, date

from app.auth import get_current_user, check_permission, get_password_hash
from app.models.user_management import (
    CreateSlotRequest, UpdateSlotRequest, SlotResponse,
    CreateEmployeeRequest, UpdateEmployeeRequest, EmployeeResponse,
    CreateAssignmentRequest, UpdateAssignmentRequest, AssignmentResponse
)
from app.core.config import settings
from app.core.logger import logger
from app.core.supabase_singleton import supabase
from app.core.rate_limit import limiter
from app.core.path_validators import validate_slot_id, validate_nik
from app.core.cache import get_cached_reference_data, get_cached_batch_lookup

# Initialize router
router = APIRouter(prefix="/api/user-management", tags=["User Management"])

# Supabase client (process-wide singleton)


# ========================================
# UTILITY ENDPOINTS
# ========================================

@router.get("/job-titles")
@limiter.limit(f"{settings.rate_limit_per_minute}/minute")
def get_job_titles(
    request: Request,
    current_user = Depends(get_current_user)
):
    """
    Get active job titles from ref_job_title.
    Requires employee.view permission.
    Returns list of job titles with code, name, and scope info.
    """
    try:
        if not check_permission(current_user, "employee.view"):
            raise HTTPException(403, "Permission denied. Required: employee.view")
        
        # ✅ OPTIMIZED: Get active job titles dengan cache (TTL: 15 menit)
        jt_data = get_cached_reference_data(
            table_name="ref_job_title",
            select_fields="code, name, role_level, req_region, req_branch, req_depo",
            filter_active=True,
            order_by="name"
        )
        
        if not jt_data:
            return {"status": "success", "job_titles": []}
        
        job_titles = []
        for jt in jt_data:
            # Determine scope type
            scope_type = "ALL"
            if jt.get('req_depo'):
                scope_type = "DEPO"
            elif jt.get('req_branch') and not jt.get('req_depo'):
                scope_type = "BRANCH"
            elif jt.get('req_region') and not jt.get('req_branch') and not jt.get('req_depo'):
                scope_type = "REGION"
            
            job_titles.append({
                "code": jt.get('code'),
                "name": jt.get('name'),
                "role_level": jt.get('role_level'),
                "scope_type": scope_type,
                "req_region": jt.get('req_region', False),
                "req_branch": jt.get('req_branch', False),
                "req_depo": jt.get('req_depo', False)
            })
        
        return {"status": "success", "job_titles": job_titles}
    
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"get_job_titles failed: {e}", exc_info=True)
        raise HTTPException(500, f"Failed to get job titles: {str(e)}")


@router.get("/div-sls")
@limiter.limit(f"{settings.rate_limit_per_minute}/minute")
def get_div_sls(
    request: Request,
    current_user = Depends(get_current_user)
):
    """
    Get active divisions from ref_div_sls.
    Requires slot.view permission.
    Returns list of divisions with code and name.
    """
    try:
        if not check_permission(current_user, "slot.view"):
            raise HTTPException(403, "Permission denied. Required: slot.view")
        
        # ✅ OPTIMIZED: Get active divisions dengan cache (TTL: 15 menit)
        div_data = get_cached_reference_data(
            table_name="ref_div_sls",
            select_fields="code, name",
            filter_active=True,
            order_by="name"
        )
        
        if not div_data:
            return {"status": "success", "div_sls": []}
        
        div_sls = []
        for div in div_data:
            div_sls.append({
                "code": div.get('code'),
                "name": div.get('name')
            })
        
        return {"status": "success", "div_sls": div_sls}
    
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"get_div_sls failed: {e}", exc_info=True)
        raise HTTPException(500, f"Failed to get divisions: {str(e)}")


@router.get("/role-levels")
@limiter.limit(f"{settings.rate_limit_per_minute}/minute")
def get_role_levels(
    request: Request,
    current_user = Depends(get_current_user)
):
    """
    Get distinct role_level values from master_slots.
    Requires slot.view permission.
    Returns unique role_level values for filter dropdown.
    """
    try:
        if not check_permission(current_user, "slot.view"):
            raise HTTPException(403, "Permission denied. Required: slot.view")
        
        # Get distinct role_level values from database
        slots_res = supabase.table("master_slots").select("role_level").execute()
        
        # Extract unique role_level values
        role_levels = set()
        for slot in (slots_res.data or []):
            role_level = slot.get('role_level')
            if role_level:
                role_levels.add(role_level)
        
        # Sort for consistent ordering
        role_levels_list = sorted(list(role_levels))
        
        return {
            "status": "success",
            "role_levels": role_levels_list
        }
    
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"get_role_levels failed: {e}", exc_info=True)
        raise HTTPException(500, f"Failed to get role levels: {str(e)}")


# ========================================
# EMPLOYEES HELPER FUNCTIONS (Refactored for Single Responsibility)
# ========================================

def _build_employees_queries(
    search: Optional[str],
    auth_migrated: Optional[bool],
    cost_centre: Optional[str],
    offset: int,
    limit: int
) -> Tuple[Any, Any, bool]:
    """
    Build COUNT and data queries for employees with all filters applied.
    Handles fallback logic for auth_migrated column if it doesn't exist.
    
    Args:
        search: Optional search filter (nik ilike)
        auth_migrated: Optional auth_migrated filter
        cost_centre: Optional cost_centre filter
        offset: Pagination offset
        limit: Pagination limit
        
    Returns:
        Tuple of (count_query, data_query, filter_by_auth_migrated_flag)
    """
    # Build COUNT query (minimal - hanya primary key untuk performa lebih baik)
    count_query = supabase.table("master_employee").select("nik", count="exact")
    
    # Build data query
    data_query = supabase.table("master_employee").select("*")
    
    # Apply filters ke COUNT query
    if search:
        count_query = count_query.ilike("nik", f"%{search}%")
    
    # Auth migrated filter - move to database
    filter_by_auth_migrated = False
    if auth_migrated is not None:
        try:
            count_query = count_query.eq("auth_migrated", auth_migrated)
        except Exception:
            # Column might not exist, filter in Python
            filter_by_auth_migrated = True
    
    if cost_centre:
        count_query = count_query.eq("cost_centre", cost_centre)
    
    # Apply filters ke data query (same as COUNT query)
    if search:
        data_query = data_query.ilike("nik", f"%{search}%")
    
    if auth_migrated is not None and not filter_by_auth_migrated:
        try:
            data_query = data_query.eq("auth_migrated", auth_migrated)
        except Exception:
            filter_by_auth_migrated = True
    
    if cost_centre:
        data_query = data_query.eq("cost_centre", cost_centre)
    
    # Apply pagination ke data query
    data_query = data_query.order("nik").range(offset, offset + limit - 1)
    
    return count_query, data_query, filter_by_auth_migrated


def _execute_employees_queries_with_fallback(
    count_query: Any,
    data_query: Any,
    search: Optional[str],
    auth_migrated: Optional[bool],
    cost_centre: Optional[str],
    offset: int,
    limit: int
) -> Tuple[Any, Any, bool]:
    """
    Execute employees queries with fallback logic if auth_migrated column doesn't exist.
    
    Args:
        count_query: COUNT query object
        data_query: Data query object
        search: Optional search filter
        auth_migrated: Optional auth_migrated filter
        cost_centre: Optional cost_centre filter
        offset: Pagination offset
        limit: Pagination limit
        
    Returns:
        Tuple of (count_res, employees_res, filter_by_auth_migrated_flag)
    """
    filter_by_auth_migrated = False
    
    try:
        # Execute COUNT query (lebih cepat dengan select minimal)
        count_res = count_query.execute()
        # Execute data query
        employees_res = data_query.execute()
    except Exception as query_error:
        error_msg = str(query_error).lower()
        if "auth_migrated" in error_msg and auth_migrated is not None:
            logger.warning("auth_migrated column may not exist, fetching all and filtering in Python")
            # Fallback: build queries without auth_migrated
            count_query = supabase.table("master_employee").select("nik", count="exact")
            data_query = supabase.table("master_employee").select("nik, full_name, email, phone, cost_centre, join_date")
            if search:
                count_query = count_query.ilike("nik", f"%{search}%")
                data_query = data_query.ilike("nik", f"%{search}%")
            if cost_centre:
                count_query = count_query.eq("cost_centre", cost_centre)
                data_query = data_query.eq("cost_centre", cost_centre)
            data_query = data_query.order("nik").range(offset, offset + limit - 1)
            count_res = count_query.execute()
            employees_res = data_query.execute()
            filter_by_auth_migrated = True
        else:
            raise
    
    return count_res, employees_res, filter_by_auth_migrated


def _fetch_employee_assignments(employee_niks: List[str]) -> Dict[str, str]:
    """
    Fetch assignments for employees in batch.
    
    Args:
        employee_niks: List of employee NIKs
        
    Returns:
        Dictionary mapping NIK to slot_id
    """
    if not employee_niks:
        return {}
    
    try:
        assignments_res = supabase.table("master_assignment").select("nik, slot_id").eq("is_active", True).in_("nik", employee_niks).execute()
        return {a.get('nik'): a.get('slot_id') for a in (assignments_res.data or [])}
    except Exception as e:
        logger.warning(f"Could not fetch assignments: {e}")
        return {}


def _apply_python_filters(
    emp: Dict[str, Any],
    nik: str,
    assigned_slot: Optional[str],
    has_assignment: Optional[bool],
    filter_by_auth_migrated: bool,
    auth_migrated: Optional[bool],
    search: Optional[str]
) -> bool:
    """
    Apply Python-based filters (has_assignment, auth_migrated, full_name search).
    
    Args:
        emp: Employee data dictionary
        nik: Employee NIK
        assigned_slot: Assigned slot ID (if any)
        has_assignment: Optional has_assignment filter
        filter_by_auth_migrated: Flag indicating if auth_migrated should be filtered in Python
        auth_migrated: Optional auth_migrated filter value
        search: Optional search filter
        
    Returns:
        True if employee should be included, False otherwise
    """
    # Filter by assignment status if specified
    if has_assignment is not None:
        if has_assignment and not assigned_slot:
            return False
        if not has_assignment and assigned_slot:
            return False
    
    # Filter by auth_migrated status in Python (if column doesn't exist)
    if filter_by_auth_migrated and auth_migrated is not None:
        emp_auth_migrated = emp.get('auth_migrated', False)
        if emp_auth_migrated != auth_migrated:
            return False
    
    # Additional search filter for full_name (if not already filtered by NIK)
    if search and search.lower() not in nik.lower():
        full_name = (emp.get('full_name', '') or '').lower()
        if search.lower() not in full_name:
            return False
    
    return True


def _build_employees_response(
    employees_data: List[Dict[str, Any]],
    assignment_map: Dict[str, str]
) -> List[EmployeeResponse]:
    """
    Build EmployeeResponse objects from raw employee data.
    
    Args:
        employees_data: List of raw employee data dictionaries
        assignment_map: Dictionary mapping NIK to slot_id
        
    Returns:
        List of EmployeeResponse objects
    """
    employees = []
    for emp in employees_data:
        nik = emp.get('nik')
        assigned_slot = assignment_map.get(nik)
        
        employees.append(EmployeeResponse(
            nik=nik,
            full_name=emp.get('full_name', ''),
            email=emp.get('email'),
            phone=emp.get('phone'),
            join_date=emp.get('join_date'),
            assigned_slot_id=assigned_slot,
            auth_migrated=emp.get('auth_migrated', False),
            auth_user_id=emp.get('auth_user_id')
        ))
    
    return employees


def _calculate_employees_total_count(
    count_res: Any,
    employees_res: Any,
    employees: List[EmployeeResponse],
    page: int,
    limit: int,
    has_assignment: Optional[bool],
    search: Optional[str]
) -> int:
    """
    Calculate total count for employees pagination.
    Adjusts count if Python filters were applied.
    
    Args:
        count_res: COUNT query result
        employees_res: Data query result
        employees: Filtered employees list
        page: Current page number
        limit: Items per page
        has_assignment: Optional has_assignment filter
        search: Optional search filter
        
    Returns:
        Total count for pagination
    """
    # Get total count dari COUNT query (lebih akurat)
    try:
        total_count = count_res.count if hasattr(count_res, 'count') and count_res.count is not None else 0
    except Exception as e:
        logger.warning(f"Error getting count: {e}")
        total_count = len(employees_res.data or []) if employees_res.data else 0
    
    # Adjust total if we filtered in Python (has_assignment atau full_name search)
    filtered_count = len(employees)
    if has_assignment is not None or (search and search.lower() not in (employees_res.data[0].get('nik', '').lower() if employees_res.data else '')):
        # If we filtered in Python, pagination might be inaccurate
        # For now, use filtered count as approximation
        if filtered_count < limit:
            total_count = (page - 1) * limit + filtered_count
        # If filtered_count == limit, there might be more, but we can't know without full scan
        # Note: COUNT query sudah akurat untuk filter di database, hanya adjust untuk filter di Python
    
    return total_count


# ========================================
# SLOTS HELPER FUNCTIONS (Refactored for Single Responsibility)
# ========================================

def _resolve_name_filters_to_ids(region_name: Optional[str], depo_name: Optional[str]) -> Tuple[Optional[str], Optional[str]]:
    """
    Resolve region_name and depo_name filters to their respective IDs.
    
    Args:
        region_name: Optional region name filter
        depo_name: Optional depo name filter
        
    Returns:
        Tuple of (resolved_region_id, resolved_depo_id)
    """
    resolved_region_id = None
    resolved_depo_id = None
    
    if region_name:
        try:
            regions_res = supabase.table("master_regions").select("region_id").ilike("region_name", f"%{region_name}%").execute()
            if regions_res.data:
                region_ids_from_name = [r.get('region_id') for r in regions_res.data if r.get('region_id')]
                if region_ids_from_name:
                    resolved_region_id = region_ids_from_name[0] if len(region_ids_from_name) == 1 else None
        except Exception as e:
            logger.warning(f"Failed to resolve region_name to region_id: {e}")
    
    if depo_name:
        try:
            depos_res = supabase.table("master_depos").select("depo_id").ilike("depo_name", f"%{depo_name}%").execute()
            if depos_res.data:
                depo_ids_from_name = [d.get('depo_id') for d in depos_res.data if d.get('depo_id')]
                if depo_ids_from_name:
                    resolved_depo_id = depo_ids_from_name[0] if len(depo_ids_from_name) == 1 else None
        except Exception as e:
            logger.warning(f"Failed to resolve depo_name to depo_id: {e}")
    
    return resolved_region_id, resolved_depo_id


def _build_slots_queries(
    job_title: Optional[str],
    region_id: Optional[str],
    depo_id: Optional[str],
    branch_id: Optional[str],
    search: Optional[str],
    is_active: Optional[bool],
    offset: int,
    limit: int,
    include_future: bool = False  # ✅ NEW: Parameter untuk include future slots
) -> Tuple[Any, Any]:
    """
    Build COUNT and data queries for slots with all filters applied.
    
    Args:
        job_title: Optional job_title filter
        region_id: Optional region_id filter
        depo_id: Optional depo_id filter
        branch_id: Optional branch_id filter
        search: Optional search filter (slot_id ilike)
        is_active: Optional is_active filter
        offset: Pagination offset
        limit: Pagination limit
        include_future: Include future slots (effective_date > today)
        
    Returns:
        Tuple of (count_query, data_query)
    """
    # ✅ Filter berdasarkan effective_date
    today = date.today()
    today_str = today.isoformat()
    
    # Build COUNT query (minimal - hanya primary key untuk performa lebih baik)
    count_query = supabase.table("master_slots").select("slot_id", count="exact")
    
    # Apply semua filter ke COUNT query
    if job_title:
        count_query = count_query.eq("job_title", job_title)
    if region_id:
        count_query = count_query.eq("region_id", region_id)
    if depo_id:
        count_query = count_query.eq("depo_id", depo_id)
    if branch_id:
        count_query = count_query.eq("branch_id", branch_id)
    if is_active is not None:
        count_query = count_query.eq("is_active", is_active)
    if search:
        count_query = count_query.ilike("slot_id", f"%{search}%")
    
    # Build data query (tanpa count untuk performa lebih baik)
    data_query = supabase.table("master_slots").select("*")
    
    # Apply semua filter yang sama ke data query
    if job_title:
        data_query = data_query.eq("job_title", job_title)
    if region_id:
        data_query = data_query.eq("region_id", region_id)
    if depo_id:
        data_query = data_query.eq("depo_id", depo_id)
    if branch_id:
        data_query = data_query.eq("branch_id", branch_id)
    if is_active is not None:
        data_query = data_query.eq("is_active", is_active)
    if search:
        data_query = data_query.ilike("slot_id", f"%{search}%")
    
    # Execute query untuk count (fetch semua, filter di Python)
    # Note: Untuk count, kita fetch semua data lalu filter di Python
    # Supabase Python client tidak support .or_() untuk filter OR
    all_data_res = data_query.order("slot_id").execute()
    
    # Filter effective_date di Python jika tidak include_future
    if not include_future and all_data_res.data:
        filtered_data = []
        for slot in all_data_res.data:
            effective_date = slot.get("effective_date")
            # Include jika effective_date IS NULL atau effective_date <= today
            if effective_date is None or effective_date <= today_str:
                filtered_data.append(slot)
        all_data_res.data = filtered_data
    
    # Get total count dari filtered data
    total_count = len(all_data_res.data) if all_data_res.data else 0
    
    # Apply pagination ke filtered data
    paginated_data = all_data_res.data[offset:offset + limit] if all_data_res.data else []
    
    # Create result objects
    class CountResult:
        def __init__(self, count):
            self.count = count
    
    class DataResult:
        def __init__(self, data):
            self.data = data
    
    count_res = CountResult(total_count)
    data_res = DataResult(paginated_data)
    
    return count_res, data_res


def _extract_unique_ids_from_slots(slots_data: List[Dict[str, Any]]) -> Tuple[Set[str], Set[str], Set[str], List[str]]:
    """
    Extract unique region_ids, depo_ids, branch_ids, and slot_ids from slots data.
    
    Args:
        slots_data: List of slot dictionaries from database
        
    Returns:
        Tuple of (region_ids set, depo_ids set, branch_ids set, slot_ids list)
    """
    region_ids = set()
    depo_ids = set()
    branch_ids = set()
    slot_ids = []
    
    for slot in (slots_data or []):
        if slot.get('region_id'):
            region_ids.add(slot.get('region_id'))
        if slot.get('depo_id'):
            depo_ids.add(slot.get('depo_id'))
        if slot.get('branch_id'):
            branch_ids.add(slot.get('branch_id'))
        if slot.get('slot_id'):
            slot_ids.append(slot.get('slot_id'))
    
    return region_ids, depo_ids, branch_ids, slot_ids


def _fetch_slots_lookup_data(
    region_ids: Set[str],
    depo_ids: Set[str],
    branch_ids: Set[str],
    slot_ids: List[str]
) -> Tuple[Dict[str, str], Dict[str, str], Dict[str, str], Dict[str, str], Dict[str, str]]:
    """
    Fetch all lookup data needed for slots response (regions, depos, branches, assignments, employees).
    
    Args:
        region_ids: Set of region_ids to lookup
        depo_ids: Set of depo_ids to lookup
        branch_ids: Set of branch_ids to lookup
        slot_ids: List of slot_ids for assignment lookup
        
    Returns:
        Tuple of (region_map, depo_map, branch_map, assignment_map, employee_name_map)
    """
    region_map = {}
    depo_map = {}
    branch_map = {}
    assignment_map = {}
    employee_name_map = {}
    
    # Fetch regions
    if region_ids:
        try:
            region_list = list(region_ids)
            regions = get_cached_batch_lookup(
                table_name="master_regions",
                field="region_id",
                values=region_list,
                select_fields="region_id, region_name",
                return_dict=True,
                key_field="region_id"
            )
            region_map = {rid: data.get('region_name') for rid, data in regions.items() if data.get('region_name')}
        except Exception as e:
            logger.warning(f"Could not fetch region names: {e}", exc_info=True)
            region_map = {rid: rid for rid in region_ids}
    
    # Fetch depos
    if depo_ids:
        try:
            depo_list = list(depo_ids)
            depos = get_cached_batch_lookup(
                table_name="master_depos",
                field="depo_id",
                values=depo_list,
                select_fields="depo_id, depo_name",
                return_dict=True,
                key_field="depo_id"
            )
            depo_map = {did: data.get('depo_name') for did, data in depos.items() if data.get('depo_name')}
        except Exception as e:
            logger.warning(f"Could not fetch depo names: {e}", exc_info=True)
            depo_map = {did: did for did in depo_ids}
    
    # Fetch branches
    if branch_ids:
        try:
            branch_list = list(branch_ids)
            branches = get_cached_batch_lookup(
                table_name="master_branches",
                field="branch_id",
                values=branch_list,
                select_fields="branch_id, branch_name",
                return_dict=True,
                key_field="branch_id"
            )
            branch_map = {bid: data.get('branch_name') for bid, data in branches.items() if data.get('branch_name')}
        except Exception as e:
            logger.warning(f"Could not fetch branch names: {e}", exc_info=True)
            branch_map = {bid: bid for bid in branch_ids}
    
    # Fetch assignments and employees
    if slot_ids:
        try:
            slot_list = list(slot_ids)
            assignments_res = supabase.table("master_assignment").select("nik, slot_id").eq("is_active", True).in_("slot_id", slot_list).execute()
            assignment_map = {a.get('slot_id'): a.get('nik') for a in (assignments_res.data or []) if a.get('slot_id') and a.get('nik')}
            assigned_niks = [a.get('nik') for a in (assignments_res.data or []) if a.get('nik')]
            
            if assigned_niks:
                employees = get_cached_batch_lookup(
                    table_name="master_employee",
                    field="nik",
                    values=assigned_niks,
                    select_fields="nik, full_name",
                    return_dict=True,
                    key_field="nik"
                )
                employee_name_map = {nik: data.get('full_name') for nik, data in employees.items() if data.get('full_name')}
        except Exception as e:
            logger.warning(f"Could not fetch assignments: {e}", exc_info=True)
    
    return region_map, depo_map, branch_map, assignment_map, employee_name_map


def _build_slots_response(
    slots_data: List[Dict[str, Any]],
    region_map: Dict[str, str],
    depo_map: Dict[str, str],
    branch_map: Dict[str, str],
    assignment_map: Dict[str, str],
    employee_name_map: Dict[str, str],
    region_name: Optional[str],
    depo_name: Optional[str],
    region_id: Optional[str],
    depo_id: Optional[str]
) -> List[SlotResponse]:
    """
    Build SlotResponse objects from slots data with lookup maps applied.
    
    Args:
        slots_data: List of slot dictionaries from database
        region_map: Map of region_id -> region_name
        depo_map: Map of depo_id -> depo_name
        branch_map: Map of branch_id -> branch_name
        assignment_map: Map of slot_id -> nik
        employee_name_map: Map of nik -> full_name
        region_name: Optional region_name filter (for post-filtering)
        depo_name: Optional depo_name filter (for post-filtering)
        region_id: Optional region_id (to skip name filtering if ID provided)
        depo_id: Optional depo_id (to skip name filtering if ID provided)
        
    Returns:
        List of SlotResponse objects
    """
    slots = []
    
    for slot in (slots_data or []):
        slot_id = slot.get('slot_id')
        slot_region_id = slot.get('region_id')
        slot_depo_id = slot.get('depo_id')
        slot_branch_id = slot.get('branch_id')
        assigned_nik = assignment_map.get(slot_id)
        
        # Apply filters by name (if provided and exact match needed)
        if region_name and not region_id:
            region_name_from_db = region_map.get(slot_region_id, '')
            if region_name.lower() not in region_name_from_db.lower():
                continue
        
        if depo_name and not depo_id:
            depo_name_from_db = depo_map.get(slot_depo_id, '')
            if depo_name.lower() not in depo_name_from_db.lower():
                continue
        
        # Get branch_name from branch_map
        branch_name = branch_map.get(slot_branch_id) if slot_branch_id else None
        if not branch_name and slot_branch_id:
            branch_name = slot_branch_id
        
        slots.append(SlotResponse(
            slot_id=slot_id,
            job_title=slot.get('job_title'),
            region_id=slot_region_id,
            region_name=region_map.get(slot_region_id),
            depo_id=slot_depo_id,
            depo_name=depo_map.get(slot_depo_id),
            branch_id=slot_branch_id,
            branch_name=branch_name,
            div_sls=slot.get('div_sls'),
            parent_slot_id=slot.get('parent_slot_id'),
            is_active=slot.get('is_active', True),
            assigned_nik=assigned_nik,
            assigned_employee_name=employee_name_map.get(assigned_nik) if assigned_nik else None
        ))
    
    return slots


# ========================================
# SLOTS ENDPOINTS
# ========================================

@router.get("/slots")
@limiter.limit(f"{settings.rate_limit_per_minute}/minute")
def get_slots(
    request: Request,
    current_user = Depends(get_current_user),
    page: int = 1,
    limit: int = 50,
    job_title: Optional[str] = None,
    region_id: Optional[str] = None,
    region_name: Optional[str] = None,
    depo_id: Optional[str] = None,
    depo_name: Optional[str] = None,
    branch_id: Optional[str] = None,
    search: Optional[str] = None,
    is_active: Optional[bool] = None,
    include_future: Optional[bool] = None  # ✅ PERBAIKAN: Default None, auto-detect untuk HR
):
    """
    Get slots (master_slots) with pagination and filtering.
    Requires slot.view permission.
    REFACTORED: Now uses modular helper functions for better maintainability.
    
    ✅ PERBAIKAN: Untuk HR Dashboard, default include_future=True (tampilkan semua slot).
    Untuk Planner, default include_future=False (hanya current operations).
    """
    try:
        if not check_permission(current_user, "slot.view"):
            raise HTTPException(403, "Permission denied. Required: slot.view")
        
        # ✅ PERBAIKAN: Auto-detect include_future untuk HR Dashboard
        # HR (ADMIN_HQ, ADMIN) default include_future=True (tampilkan semua slot)
        # Planner default include_future=False (hanya current operations)
        if include_future is None:
            is_hr_user = current_user.role in ["ADMIN_HQ", "ADMIN"]
            include_future = is_hr_user  # HR: True, Planner: False
        
        # Validate and limit page size
        limit = min(max(1, limit), 200)  # Max 200 items per page
        page = max(1, page)
        offset = (page - 1) * limit
        
        # Resolve name filters to IDs
        resolved_region_id, resolved_depo_id = _resolve_name_filters_to_ids(region_name, depo_name)
        if resolved_region_id:
            region_id = resolved_region_id
        if resolved_depo_id:
            depo_id = resolved_depo_id
        
        # Build queries (already executed in _build_slots_queries, returns CountResult and DataResult)
        count_res, slots_res = _build_slots_queries(
            job_title, region_id, depo_id, branch_id, search, is_active, offset, limit, include_future
        )
        
        # Get total count from CountResult
        try:
            total_count = count_res.count if hasattr(count_res, 'count') and count_res.count is not None else 0
        except Exception as e:
            logger.warning(f"Error getting count: {e}")
            total_count = len(slots_res.data or []) if hasattr(slots_res, 'data') and slots_res.data else 0
        
        total_pages = (total_count + limit - 1) // limit if total_count > 0 else 1
        
        # Extract unique IDs for batch lookup
        slots_data = slots_res.data if hasattr(slots_res, 'data') and slots_res.data else []
        region_ids, depo_ids, branch_ids, slot_ids = _extract_unique_ids_from_slots(slots_data)
        
        # Fetch lookup data
        region_map, depo_map, branch_map, assignment_map, employee_name_map = _fetch_slots_lookup_data(
            region_ids, depo_ids, branch_ids, slot_ids
        )
        
        # Build response
        slots = _build_slots_response(
            slots_data,
            region_map, depo_map, branch_map, assignment_map, employee_name_map,
            region_name, depo_name, region_id, depo_id
        )
        
        return {
            "status": "success",
            "slots": slots,
            "pagination": {
                "page": page,
                "limit": limit,
                "total": total_count,
                "total_pages": total_pages,
                "has_next": page < total_pages,
                "has_prev": page > 1
            }
        }
    
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"get_slots failed: {e}", exc_info=True)
        raise HTTPException(500, f"Failed to get slots: {str(e)}")


@router.post("/slots")
@limiter.limit(f"{settings.rate_limit_per_minute}/minute")
def create_slot(
    request: Request,
    payload: CreateSlotRequest,
    current_user = Depends(get_current_user)
):
    """
    Create a new slot (master_slots).
    Requires slot.create permission.
    """
    try:
        if not check_permission(current_user, "slot.create"):
            raise HTTPException(403, "Permission denied. Required: slot.create")
        
        # ✅ Validasi: sales_code wajib
        if not payload.sales_code or not payload.sales_code.strip():
            raise HTTPException(400, "sales_code tidak boleh kosong")
        
        # Normalize sales_code (trim whitespace)
        normalized_sales_code = payload.sales_code.strip()
        
        # ✅ Query ref_job_title untuk mendapatkan requirements
        from app.core.cache import get_cached_single_record
        
        jt_info = get_cached_single_record(
            table_name="ref_job_title",
            field="code",
            value=payload.job_title,
            select_fields="code, req_region, req_branch, req_depo"
        )
        
        if not jt_info or not jt_info.get('code'):
            raise HTTPException(400, f"Job title '{payload.job_title}' tidak ditemukan di ref_job_title atau tidak aktif")
        
        req_depo = jt_info.get('req_depo', False)
        req_branch = jt_info.get('req_branch', False)
        req_region = jt_info.get('req_region', False)
        
        # ✅ Generate slot_id berdasarkan scope job_title
        location_id = None
        location_type = None
        
        if req_depo:
            # Scope DEPO: slot_id = depo_id-sales_code
            if not payload.depo_id or not payload.depo_id.strip():
                raise HTTPException(400, f"depo_id wajib untuk job_title '{payload.job_title}' (scope DEPO). Format slot_id: depo_id-sales_code")
            location_id = payload.depo_id.strip()
            location_type = "depo_id"
            generated_slot_id = f"{location_id}-{normalized_sales_code}"
        
        elif req_branch:
            # Scope BRANCH: slot_id = branch_id-sales_code
            if not payload.branch_id or not payload.branch_id.strip():
                raise HTTPException(400, f"branch_id wajib untuk job_title '{payload.job_title}' (scope BRANCH). Format slot_id: branch_id-sales_code")
            location_id = payload.branch_id.strip()
            location_type = "branch_id"
            generated_slot_id = f"{location_id}-{normalized_sales_code}"
        
        elif req_region:
            # Scope REGION: slot_id = region_id-sales_code
            if not payload.region_id or not payload.region_id.strip():
                raise HTTPException(400, f"region_id wajib untuk job_title '{payload.job_title}' (scope REGION). Format slot_id: region_id-sales_code")
            location_id = payload.region_id.strip()
            location_type = "region_id"
            generated_slot_id = f"{location_id}-{normalized_sales_code}"
        
        else:
            # Scope ALL: tidak ada location requirement
            # Untuk scope ALL, mungkin tidak bisa create slot atau perlu format khusus
            # Untuk sekarang, raise error karena tidak jelas format slot_id-nya
            raise HTTPException(400, f"Job title '{payload.job_title}' dengan scope ALL tidak dapat membuat slot. Slot harus memiliki location (depo_id, branch_id, atau region_id)")
        
        # ✅ Validasi slot_id uniqueness (wajib unique)
        existing = supabase.table("master_slots").select("slot_id").eq("slot_id", generated_slot_id).execute()
        if existing.data:
            raise HTTPException(
                400, 
                f"Slot dengan ID '{generated_slot_id}' sudah ada. Kombinasi {location_type} '{location_id}' dan sales_code '{normalized_sales_code}' sudah digunakan."
            )
        
        # Create slot
        slot_data = {
            "slot_id": generated_slot_id,  # ✅ Generated berdasarkan job_title scope
            "sales_code": normalized_sales_code,  # ✅ Simpan sales_code ke database
            "job_title": payload.job_title,
            "region_id": payload.region_id.strip() if payload.region_id else None,
            "depo_id": payload.depo_id.strip() if payload.depo_id else None,
            "branch_id": payload.branch_id.strip() if payload.branch_id else None,
            "div_sls": payload.div_sls,
            "parent_slot_id": payload.parent_slot_id,
            "is_active": payload.is_active
        }
        
        try:
            slot_res = supabase.table("master_slots").insert(slot_data).execute()
            if not slot_res.data:
                raise HTTPException(500, "Gagal membuat slot")
        except Exception as db_error:
            error_msg = str(db_error).lower()
            # Handle database constraint violations (slot_id unique constraint)
            if "unique" in error_msg and "slot_id" in error_msg:
                raise HTTPException(
                    400,
                    f"Slot dengan ID '{generated_slot_id}' sudah ada. Kombinasi {location_type} '{location_id}' dan sales_code '{normalized_sales_code}' sudah digunakan."
                )
            # Re-raise other errors
            logger.error(f"Database error creating slot: {db_error}", exc_info=True)
            raise HTTPException(500, f"Gagal membuat slot: {str(db_error)}")
        
        # Get the created slot with all fields
        created_slot = slot_res.data[0]
        slot_response = SlotResponse(
            slot_id=created_slot.get('slot_id'),
            job_title=created_slot.get('job_title'),
            region_id=created_slot.get('region_id'),
            depo_id=created_slot.get('depo_id'),
            branch_id=created_slot.get('branch_id'),
            div_sls=created_slot.get('div_sls'),
            parent_slot_id=created_slot.get('parent_slot_id'),
            is_active=created_slot.get('is_active', True)
        )
        
        return {
            "status": "success",
            "message": f"Slot {generated_slot_id} berhasil dibuat",
            "slot": slot_response
        }
    
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"create_slot failed: {e}", exc_info=True)
        raise HTTPException(500, f"Failed to create slot: {str(e)}")


@router.put("/slots/{slot_id}")
@limiter.limit(f"{settings.rate_limit_per_minute}/minute")
def update_slot(
    request: Request,
    payload: UpdateSlotRequest,
    slot_id: str = Path(..., description="Slot ID"),
    current_user = Depends(get_current_user)
):
    """
    Update an existing slot (master_slots).
    Requires slot.edit permission.
    """
    try:
        if not check_permission(current_user, "slot.edit"):
            raise HTTPException(403, "Permission denied. Required: slot.edit")
        
        # Validate slot_id
        slot_id = validate_slot_id(slot_id)
        
        # Check if slot exists
        existing = supabase.table("master_slots").select("slot_id, effective_date").eq("slot_id", slot_id).execute()
        if not existing.data:
            raise HTTPException(404, f"Slot dengan ID {slot_id} tidak ditemukan")
        
        # ✅ KONTROL KETAT: Validasi effective_date untuk kontrol akses
        today = date.today()
        existing_effective_date = existing.data[0].get("effective_date")
        
        # Parse effective_date dari payload jika ada
        effective_date_value = None
        if payload.effective_date:
            try:
                effective_date_value = datetime.fromisoformat(payload.effective_date).date()
            except (ValueError, AttributeError):
                raise HTTPException(400, f"Format effective_date tidak valid. Gunakan format YYYY-MM-DD: {payload.effective_date}")
        
        # Tentukan apakah ini update untuk current operations atau future plan
        is_current_operation = False
        if effective_date_value:
            # Jika payload punya effective_date, cek apakah <= today
            if effective_date_value <= today:
                is_current_operation = True
        elif existing_effective_date:
            # Jika payload tidak punya effective_date, cek existing
            if isinstance(existing_effective_date, str):
                existing_effective_date = datetime.fromisoformat(existing_effective_date).date()
            if existing_effective_date and existing_effective_date <= today:
                is_current_operation = True
        else:
            # NULL effective_date = current operations
            is_current_operation = True
        
        # Validasi: Planner hanya boleh edit slot untuk future plans
        if is_current_operation:
            # Hanya HR (ADMIN_HQ, ADMIN) yang boleh edit current operations
            # ✅ PERBAIKAN: TokenData menggunakan field 'role', bukan 'role_level'
            if current_user.role not in ["ADMIN_HQ", "ADMIN"]:
                raise HTTPException(
                    403,
                    "Hanya HR yang boleh mengubah slot untuk operasional saat ini. "
                    "Planner hanya boleh mengubah slot untuk plan masa depan (effective_date > today)."
                )
        
        # ✅ FIX KONFLIK: HR yang update slot untuk current operations harus clear effective_date
        # Jika HR update tanpa effective_date, berarti untuk current operations (effective_date = NULL)
        # ✅ PERBAIKAN: TokenData menggunakan field 'role', bukan 'role_level'
        is_hr_user = current_user.role in ["ADMIN_HQ", "ADMIN"]
        if is_hr_user and payload.effective_date is None:
            # HR tidak mengirim effective_date = berarti update untuk current operations
            # Clear effective_date untuk menghindari konflik dengan future plans
            effective_date_value = None
        
        # Build update data (only include fields that are not None)
        update_data = {}
        if payload.job_title is not None:
            update_data["job_title"] = payload.job_title
        if payload.region_id is not None:
            update_data["region_id"] = payload.region_id
        if payload.depo_id is not None:
            update_data["depo_id"] = payload.depo_id
        if payload.branch_id is not None:
            update_data["branch_id"] = payload.branch_id
        if payload.div_sls is not None:
            update_data["div_sls"] = payload.div_sls
        if payload.parent_slot_id is not None:
            update_data["parent_slot_id"] = payload.parent_slot_id
        if payload.is_active is not None:
            update_data["is_active"] = payload.is_active
        
        # Handle effective_date: 
        # - Jika dikirim di payload, gunakan yang dikirim
        # - Jika HR tidak mengirim (None), set NULL untuk current operations
        # - Jika Planner tidak mengirim, preserve existing (untuk future plans)
        if payload.effective_date is not None:
            # Payload explicit mengirim effective_date
            if effective_date_value:
                update_data["effective_date"] = effective_date_value.isoformat()
            else:
                # Empty string or None -> set NULL
                update_data["effective_date"] = None
        elif is_hr_user:
            # HR tidak mengirim effective_date = berarti untuk current operations
            # Clear effective_date untuk menghindari konflik dengan future plans
            update_data["effective_date"] = None
            logger.info(f"HR user {current_user.login_code} updating slot {slot_id} - clearing effective_date for current operations")
        # else: Planner tidak mengirim = preserve existing effective_date (tidak di-update)
        
        if not update_data:
            raise HTTPException(400, "Tidak ada field yang di-update")
        
        # Update slot
        slot_res = supabase.table("master_slots").update(update_data).eq("slot_id", slot_id).execute()
        if not slot_res.data:
            raise HTTPException(500, "Gagal mengupdate slot")
        
        return {
            "status": "success",
            "message": f"Slot {slot_id} berhasil di-update",
            "slot": SlotResponse(**slot_res.data[0])
        }
    
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"update_slot failed: {e}", exc_info=True)
        raise HTTPException(500, f"Failed to update slot: {str(e)}")


# ========================================
# EMPLOYEES ENDPOINTS
# ========================================

@router.get("/employees")
@limiter.limit(f"{settings.rate_limit_per_minute}/minute")
def get_employees(
    request: Request,
    current_user = Depends(get_current_user),
    page: int = 1,
    limit: int = 50,
    search: Optional[str] = None,
    has_assignment: Optional[bool] = None,
    auth_migrated: Optional[bool] = None,
    cost_centre: Optional[str] = None
):
    """
    Get employees (master_employee) with pagination and filtering.
    Requires employee.view permission.
    REFACTORED: Now uses modular helper functions for better maintainability.
    """
    try:
        if not check_permission(current_user, "employee.view"):
            raise HTTPException(403, "Permission denied. Required: employee.view")
        
        # Validate and limit page size
        limit = min(max(1, limit), 200)  # Max 200 items per page
        page = max(1, page)
        offset = (page - 1) * limit
        
        # Build queries
        count_query, data_query, filter_by_auth_migrated = _build_employees_queries(
            search, auth_migrated, cost_centre, offset, limit
        )
        
        # Execute queries with fallback
        count_res, employees_res, filter_by_auth_migrated = _execute_employees_queries_with_fallback(
            count_query, data_query, search, auth_migrated, cost_centre, offset, limit
        )
        
        # Get assignments in batch
        all_niks = [e.get('nik') for e in (employees_res.data or []) if e.get('nik')]
        assignment_map = _fetch_employee_assignments(all_niks) if all_niks else {}
        
        # Apply Python filters and build response
        filtered_employees_data = []
        for emp in (employees_res.data or []):
            nik = emp.get('nik')
            assigned_slot = assignment_map.get(nik)
            
            if _apply_python_filters(emp, nik, assigned_slot, has_assignment, filter_by_auth_migrated, auth_migrated, search):
                filtered_employees_data.append(emp)
        
        # Build response objects
        employees = _build_employees_response(filtered_employees_data, assignment_map)
        
        # Calculate total count
        total_count = _calculate_employees_total_count(
            count_res, employees_res, employees, page, limit, has_assignment, search
        )
        
        total_pages = (total_count + limit - 1) // limit if total_count > 0 else 1
        
        return {
            "status": "success",
            "employees": employees,
            "pagination": {
                "page": page,
                "limit": limit,
                "total": total_count,
                "total_pages": total_pages,
                "has_next": page < total_pages,
                "has_prev": page > 1
            }
        }
    
    except HTTPException:
        raise
    except Exception as e:
        error_detail = str(e)
        logger.error(f"get_employees failed: {error_detail}", exc_info=True)
        
        if "column" in error_detail.lower() and "does not exist" in error_detail.lower():
            missing_column = None
            if "auth_migrated" in error_detail:
                missing_column = "auth_migrated"
            elif "auth_user_id" in error_detail:
                missing_column = "auth_user_id"
            elif "cost_centre" in error_detail:
                missing_column = "cost_centre"
            
            if missing_column:
                raise HTTPException(
                    500, 
                    f"Kolom '{missing_column}' belum ada di tabel master_employee. "
                    f"Silakan jalankan migrasi SQL untuk menambahkan kolom tersebut."
                )
        
        raise HTTPException(500, f"Failed to get employees: {error_detail}")


@router.post("/employees")
@limiter.limit(f"{settings.rate_limit_per_minute}/minute")
def create_employee(
    request: Request,
    payload: CreateEmployeeRequest,
    current_user = Depends(get_current_user)
):
    """
    Create a new employee (master_employee).
    Requires employee.create permission.
    """
    try:
        if not check_permission(current_user, "employee.create"):
            raise HTTPException(403, "Permission denied. Required: employee.create")
        
        # Check if NIK already exists
        existing = supabase.table("master_employee").select("nik").eq("nik", payload.nik).execute()
        if existing.data:
            raise HTTPException(400, f"Employee dengan NIK {payload.nik} sudah ada")
        
        # ✅ Check if email already exists (UNIQUE constraint)
        if payload.email:
            existing_email = supabase.table("master_employee").select("nik").eq("email", payload.email).execute()
            if existing_email.data:
                raise HTTPException(400, f"Email {payload.email} sudah digunakan oleh employee lain")
        
        # Hash password if provided
        password_text = None
        if payload.password:
            password_text = get_password_hash(payload.password)
        
        # Create employee
        emp_data = {
            "nik": payload.nik,
            "full_name": payload.full_name,
            "email": payload.email,
            "phone": payload.phone,
            "password_text": password_text
        }
        
        try:
            emp_res = supabase.table("master_employee").insert(emp_data).execute()
            if not emp_res.data:
                raise HTTPException(500, "Gagal membuat employee")
        except Exception as db_error:
            error_msg = str(db_error).lower()
            # Handle database constraint violations
            if "unique" in error_msg and "email" in error_msg:
                raise HTTPException(400, f"Email {payload.email} sudah digunakan oleh employee lain")
            elif "unique" in error_msg and "nik" in error_msg:
                raise HTTPException(400, f"NIK {payload.nik} sudah ada")
            else:
                logger.error(f"Database error creating employee: {db_error}", exc_info=True)
                raise HTTPException(500, f"Gagal membuat employee: {str(db_error)}")
        
        return {
            "status": "success",
            "message": f"Employee {payload.nik} berhasil dibuat",
            "employee": EmployeeResponse(
                nik=emp_res.data[0].get('nik'),
                full_name=emp_res.data[0].get('full_name'),
                email=emp_res.data[0].get('email'),
                phone=emp_res.data[0].get('phone')
            )
        }
    
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"create_employee failed: {e}", exc_info=True)
        raise HTTPException(500, f"Failed to create employee: {str(e)}")


@router.put("/employees/{nik}")
@limiter.limit(f"{settings.rate_limit_per_minute}/minute")
def update_employee(
    request: Request,
    payload: UpdateEmployeeRequest,
    nik: str = Path(..., description="Employee NIK"),
    current_user = Depends(get_current_user)
):
    """
    Update an existing employee (master_employee).
    Requires employee.edit permission.
    """
    try:
        if not check_permission(current_user, "employee.edit"):
            raise HTTPException(403, "Permission denied. Required: employee.edit")
        
        # Validate NIK
        nik = validate_nik(nik)
        
        # Check if employee exists
        existing = supabase.table("master_employee").select("nik, email").eq("nik", nik).execute()
        if not existing.data:
            raise HTTPException(404, f"Employee dengan NIK {nik} tidak ditemukan")
        
        current_email = existing.data[0].get('email')
        
        # ✅ Check if email already exists (UNIQUE constraint) - only if email is being changed
        if payload.email is not None and payload.email != current_email:
            existing_email = supabase.table("master_employee").select("nik").eq("email", payload.email).execute()
            if existing_email.data:
                raise HTTPException(400, f"Email {payload.email} sudah digunakan oleh employee lain")
        
        # Build update data
        update_data = {}
        if payload.full_name is not None:
            update_data["full_name"] = payload.full_name
        if payload.email is not None:
            update_data["email"] = payload.email
        if payload.phone is not None:
            update_data["phone"] = payload.phone
        if payload.password is not None:
            update_data["password_text"] = get_password_hash(payload.password)
        
        if not update_data:
            raise HTTPException(400, "Tidak ada field yang di-update")
        
        # Update employee
        try:
            emp_res = supabase.table("master_employee").update(update_data).eq("nik", nik).execute()
            if not emp_res.data:
                raise HTTPException(500, "Gagal mengupdate employee")
        except Exception as db_error:
            error_msg = str(db_error).lower()
            # Handle database constraint violations
            if "unique" in error_msg and "email" in error_msg:
                raise HTTPException(400, f"Email {payload.email} sudah digunakan oleh employee lain")
            else:
                logger.error(f"Database error updating employee: {db_error}", exc_info=True)
                raise HTTPException(500, f"Gagal mengupdate employee: {str(db_error)}")
        
        return {
            "status": "success",
            "message": f"Employee {nik} berhasil di-update",
            "employee": EmployeeResponse(
                nik=emp_res.data[0].get('nik'),
                full_name=emp_res.data[0].get('full_name'),
                email=emp_res.data[0].get('email'),
                phone=emp_res.data[0].get('phone')
            )
        }
    
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"update_employee failed: {e}", exc_info=True)
        raise HTTPException(500, f"Failed to update employee: {str(e)}")


@router.delete("/employees/{nik}")
@limiter.limit(f"{settings.rate_limit_per_minute}/minute")
def delete_employee(
    request: Request,
    nik: str = Path(..., description="Employee NIK"),
    current_user = Depends(get_current_user)
):
    """
    Delete an employee (master_employee).
    Requires employee.delete permission.
    Note: This will fail if employee has active assignments.
    """
    try:
        if not check_permission(current_user, "employee.delete"):
            raise HTTPException(403, "Permission denied. Required: employee.delete")
        
        # Validate NIK
        nik = validate_nik(nik)
        
        # Check if employee exists
        existing = supabase.table("master_employee").select("nik").eq("nik", nik).execute()
        if not existing.data:
            raise HTTPException(404, f"Employee dengan NIK {nik} tidak ditemukan")
        
        # Check if employee has active assignments
        assignments = supabase.table("master_assignment").select("slot_id").eq("nik", nik).eq("is_active", True).execute()
        
        if assignments.data:
            raise HTTPException(400, f"Employee {nik} masih memiliki active assignments. Hapus assignment terlebih dahulu.")
        
        # Delete employee
        delete_res = supabase.table("master_employee").delete().eq("nik", nik).execute()
        
        return {
            "status": "success",
            "message": f"Employee {nik} berhasil dihapus"
        }
    
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"delete_employee failed: {e}", exc_info=True)
        raise HTTPException(500, f"Failed to delete employee: {str(e)}")


# ========================================
# ASSIGNMENTS ENDPOINTS
# ========================================

@router.get("/assignments")
@limiter.limit(f"{settings.rate_limit_per_minute}/minute")
def get_assignments(
    request: Request,
    current_user = Depends(get_current_user),
    page: int = 1,
    limit: int = 50,
    nik: Optional[str] = None,
    slot_id: Optional[str] = None,
    is_active: Optional[bool] = None,
    search: Optional[str] = None,
    job_title: Optional[str] = None,
    include_future: bool = False  # ✅ NEW: Parameter untuk include future assignments
):
    """
    Get assignments (master_assignment) with pagination and filtering.
    Requires employee.view permission.
    Default hanya menampilkan current operations (effective_date IS NULL OR effective_date <= today).
    Set include_future=true untuk menampilkan juga future assignments.
    """
    try:
        if not check_permission(current_user, "employee.view"):
            raise HTTPException(403, "Permission denied. Required: employee.view")
        
        # Validate and limit page size
        limit = min(max(1, limit), 200)  # Max 200 items per page
        page = max(1, page)
        offset = (page - 1) * limit
        
        # ✅ Filter berdasarkan effective_date
        today = date.today()
        today_str = today.isoformat()
        
        # ✅ OPTIMIZED: Separate COUNT query dengan select minimal (primary key)
        # Build COUNT query (minimal - hanya primary key untuk performa lebih baik)
        # Note: master_assignment mungkin tidak punya single primary key, gunakan nik atau composite
        count_query = supabase.table("master_assignment").select("nik", count="exact")
        
        # Apply semua filter yang sama ke COUNT query
        if nik:
            count_query = count_query.eq("nik", nik)
        if slot_id:
            count_query = count_query.eq("slot_id", slot_id)
        if is_active is not None:
            count_query = count_query.eq("is_active", is_active)
        if search:
            count_query = count_query.ilike("nik", f"%{search}%")
        
        # Build data query (tanpa count untuk performa lebih baik)
        data_query = supabase.table("master_assignment").select("*")
        
        # Apply semua filter yang sama ke data query
        if nik:
            data_query = data_query.eq("nik", nik)
        if slot_id:
            data_query = data_query.eq("slot_id", slot_id)
        if is_active is not None:
            data_query = data_query.eq("is_active", is_active)
        if search:
            data_query = data_query.ilike("nik", f"%{search}%")
        
        # Execute query (fetch semua, filter di Python)
        # Note: Supabase Python client tidak support .or_() untuk filter OR
        all_data_res = data_query.order("nik").execute()
        
        # Filter effective_date dan end_date di Python jika tidak include_future
        if not include_future and all_data_res.data:
            filtered_data = []
            for assignment in all_data_res.data:
                effective_date = assignment.get("effective_date")
                end_date = assignment.get("end_date")
                
                # Check if assignment is effective and not ended
                is_effective = (effective_date is None or effective_date <= today_str)
                not_ended = (end_date is None or end_date > today_str)
                
                # Include jika assignment efektif dan belum berakhir
                if is_effective and not_ended:
                    filtered_data.append(assignment)
            all_data_res.data = filtered_data
        
        # Get total count dari filtered data
        total_count = len(all_data_res.data) if all_data_res.data else 0
        
        # Apply pagination ke filtered data
        assignments_res_data = all_data_res.data[offset:offset + limit] if all_data_res.data else []
        
        # Create result object
        class AssignmentsResult:
            def __init__(self, data):
                self.data = data
        
        assignments_res = AssignmentsResult(assignments_res_data)
        
        total_pages = (total_count + limit - 1) // limit if total_count > 0 else 1
        
        # Get employee names and slot info
        niks = [a.get('nik') for a in (assignments_res.data or []) if a.get('nik')]
        slot_ids = [a.get('slot_id') for a in (assignments_res.data or []) if a.get('slot_id')]
        
        employees_map = {}
        if niks:
            employees_res = supabase.table("master_employee").select("nik, full_name").in_("nik", niks).execute()
            employees_map = {e.get('nik'): e.get('full_name') for e in (employees_res.data or [])}
        
        slots_map = {}
        if slot_ids:
            slots_res = supabase.table("master_slots").select("slot_id, job_title").in_("slot_id", slot_ids).execute()
            slots_map = {s.get('slot_id'): s.get('job_title') for s in (slots_res.data or [])}
        
        assignments = []
        for assign in (assignments_res.data or []):
            slot_id_val = assign.get('slot_id')
            nik_val = assign.get('nik')
            slot_job_title = slots_map.get(slot_id_val)
            
            # Filter by job_title if specified
            if job_title and slot_job_title != job_title:
                continue
            
            # Additional search filter
            if search and search.lower() not in (nik_val or '').lower() and search.lower() not in (slot_id_val or '').lower():
                continue
            
            assignments.append(AssignmentResponse(
                nik=nik_val,
                slot_id=slot_id_val or '',
                is_active=assign.get('is_active', True),
                effective_date=assign.get('effective_date'),
                employee_name=employees_map.get(nik_val),
                slot_job_title=slot_job_title
            ))
        
        return {
            "status": "success",
            "assignments": assignments,
            "pagination": {
                "page": page,
                "limit": limit,
                "total": total_count,
                "total_pages": total_pages,
                "has_next": page < total_pages,
                "has_prev": page > 1
            }
        }
    
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"get_assignments failed: {e}", exc_info=True)
        raise HTTPException(500, f"Failed to get assignments: {str(e)}")


@router.post("/assignments")
@limiter.limit(f"{settings.rate_limit_per_minute}/minute")
def create_assignment(
    request: Request,
    payload: CreateAssignmentRequest,
    current_user = Depends(get_current_user)
):
    """
    Create an assignment (link employee to slot in master_assignment).
    Requires assignment.create permission.
    """
    try:
        if not check_permission(current_user, "assignment.create"):
            raise HTTPException(403, "Permission denied. Required: assignment.create")
        
        # Check if employee exists
        emp_res = supabase.table("master_employee").select("nik").eq("nik", payload.nik).execute()
        if not emp_res.data:
            raise HTTPException(404, f"Employee dengan NIK {payload.nik} tidak ditemukan")
        
        # Check if slot exists
        slot_res = supabase.table("master_slots").select("slot_id, effective_date").eq("slot_id", payload.slot_id).execute()
        if not slot_res.data:
            raise HTTPException(404, f"Slot dengan ID {payload.slot_id} tidak ditemukan")
        
        # ✅ KONTROL KETAT: Validasi effective_date untuk kontrol akses
        today = date.today()
        effective_date_value = None
        
        if payload.effective_date:
            try:
                effective_date_value = datetime.fromisoformat(payload.effective_date).date()
            except (ValueError, AttributeError):
                raise HTTPException(400, f"Format effective_date tidak valid. Gunakan format YYYY-MM-DD: {payload.effective_date}")
        
        # Tentukan apakah ini assignment untuk current operations atau future plan
        is_current_operation = False
        if effective_date_value:
            if effective_date_value <= today:
                is_current_operation = True
        else:
            # NULL effective_date = current operations
            is_current_operation = True
        
        # Validasi: Planner hanya boleh create assignment untuk future plans
        if is_current_operation:
            # Hanya HR (ADMIN_HQ, ADMIN) yang boleh create assignment untuk current operations
            # ✅ PERBAIKAN: TokenData menggunakan field 'role', bukan 'role_level'
            if current_user.role not in ["ADMIN_HQ", "ADMIN"]:
                raise HTTPException(
                    403,
                    "Hanya HR yang boleh membuat assignment untuk operasional saat ini. "
                    "Planner hanya boleh membuat assignment untuk plan masa depan (effective_date > today)."
                )
        
        # Check if assignment already exists and is active (with same effective_date)
        existing = supabase.table("master_assignment").select("*").eq("nik", payload.nik).eq("is_active", True).execute()
        if existing.data:
            for assign in existing.data:
                if assign.get('slot_id') == payload.slot_id:
                    # Already assigned to same slot and active, return success (idempotent)
                    logger.info(f"Assignment already exists: {payload.nik} -> {payload.slot_id}")
                    return {
                        "status": "success",
                        "message": f"Assignment sudah ada: {payload.nik} -> {payload.slot_id}",
                        "assignment": AssignmentResponse(
                            nik=payload.nik,
                            slot_id=payload.slot_id,
                            is_active=True
                        )
                    }
                else:
                    # Employee assigned to different slot, need to delete old first
                    raise HTTPException(400, f"Employee {payload.nik} sudah di-assign ke slot {assign.get('slot_id')}. Hapus assignment lama terlebih dahulu.")
        
        # Create assignment
        assign_data = {
            "nik": payload.nik,
            "slot_id": payload.slot_id,
            "is_active": payload.is_active if payload.is_active is not None else True,
            "effective_date": effective_date_value.isoformat() if effective_date_value else None,
            "end_date": None  # ✅ Assignment baru belum berakhir
        }
        
        try:
            assign_res = supabase.table("master_assignment").insert(assign_data).execute()
            
            if not assign_res.data:
                logger.error(f"Insert assignment failed: {assign_data}")
                raise HTTPException(500, "Gagal membuat assignment: tidak ada data yang dikembalikan dari database")
        except Exception as db_error:
            logger.error(f"Database error creating assignment: {db_error}", exc_info=True)
            raise HTTPException(500, f"Gagal membuat assignment: {str(db_error)}")
        
        return {
            "status": "success",
            "message": f"Assignment berhasil dibuat: {payload.nik} -> {payload.slot_id}",
            "assignment": AssignmentResponse(
                nik=payload.nik,
                slot_id=payload.slot_id,
                is_active=payload.is_active,
                effective_date=payload.effective_date
            )
        }
    
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"create_assignment failed: {e}", exc_info=True)
        raise HTTPException(500, f"Failed to create assignment: {str(e)}")


@router.put("/assignments/{nik}")
@limiter.limit(f"{settings.rate_limit_per_minute}/minute")
def update_assignment(
    request: Request,
    nik: str,
    payload: UpdateAssignmentRequest,
    current_user = Depends(get_current_user)
):
    """
    Update an existing assignment (master_assignment).
    Requires assignment.create permission.
    Note: NIK cannot be changed, only slot_id and is_active.
    """
    try:
        if not check_permission(current_user, "assignment.create"):
            raise HTTPException(403, "Permission denied. Required: assignment.create")
        
        # Check if assignment exists
        existing = supabase.table("master_assignment").select("*").eq("nik", nik).execute()
        if not existing.data:
            raise HTTPException(404, f"Assignment untuk NIK {nik} tidak ditemukan")
        
        # ✅ KONTROL KETAT: Validasi effective_date untuk kontrol akses
        today = date.today()
        existing_effective_date = existing.data[0].get("effective_date")
        
        # Parse effective_date dari payload jika ada
        effective_date_value = None
        if payload.effective_date:
            try:
                effective_date_value = datetime.fromisoformat(payload.effective_date).date()
            except (ValueError, AttributeError):
                raise HTTPException(400, f"Format effective_date tidak valid. Gunakan format YYYY-MM-DD: {payload.effective_date}")
        
        # Tentukan apakah ini update untuk current operations atau future plan
        is_current_operation = False
        if effective_date_value:
            # Jika payload punya effective_date, cek apakah <= today
            if effective_date_value <= today:
                is_current_operation = True
        elif existing_effective_date:
            # Jika payload tidak punya effective_date, cek existing
            if isinstance(existing_effective_date, str):
                existing_effective_date = datetime.fromisoformat(existing_effective_date).date()
            if existing_effective_date and existing_effective_date <= today:
                is_current_operation = True
        else:
            # NULL effective_date = current operations
            is_current_operation = True
        
        # Validasi: Planner hanya boleh edit assignment untuk future plans
        if is_current_operation:
            # Hanya HR (ADMIN_HQ, ADMIN) yang boleh edit assignment untuk current operations
            # ✅ PERBAIKAN: TokenData menggunakan field 'role', bukan 'role_level'
            if current_user.role not in ["ADMIN_HQ", "ADMIN"]:
                raise HTTPException(
                    403,
                    "Hanya HR yang boleh mengubah assignment untuk operasional saat ini. "
                    "Planner hanya boleh mengubah assignment untuk plan masa depan (effective_date > today)."
                )
        
        # Build update data
        update_data = {}
        if payload.slot_id is not None:
            # Verify slot exists
            slot_res = supabase.table("master_slots").select("slot_id").eq("slot_id", payload.slot_id).execute()
            if not slot_res.data:
                raise HTTPException(404, f"Slot dengan ID {payload.slot_id} tidak ditemukan")
            
            update_data["slot_id"] = payload.slot_id
        
        if payload.is_active is not None:
            update_data["is_active"] = payload.is_active
        
        if payload.effective_date is not None:
            # Convert to ISO format string for database
            if effective_date_value:
                update_data["effective_date"] = effective_date_value.isoformat()
            else:
                # If empty string or None, set to NULL
                update_data["effective_date"] = None
        
        # ✅ Clear end_date jika reassign (slot_id berubah) atau update assignment
        # Ini memastikan assignment aktif kembali jika sebelumnya di-set end_date
        if payload.slot_id is not None or payload.effective_date is not None:
            update_data["end_date"] = None  # Clear end_date jika reassign atau update
        
        if not update_data:
            raise HTTPException(400, "Tidak ada field yang di-update")
        
        # Update assignment
        assign_res = supabase.table("master_assignment").update(update_data).eq("nik", nik).execute()
        
        if not assign_res.data:
            raise HTTPException(500, "Gagal mengupdate assignment")
        
        return {
            "status": "success",
            "message": f"Assignment untuk {nik} berhasil di-update",
            "assignment": AssignmentResponse(
                nik=nik,
                slot_id=assign_res.data[0].get('slot_id', ''),
                is_active=assign_res.data[0].get('is_active', True),
                effective_date=assign_res.data[0].get('effective_date')
            )
        }
    
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"update_assignment failed: {e}", exc_info=True)
        raise HTTPException(500, f"Failed to update assignment: {str(e)}")


@router.delete("/assignments/{nik}")
@limiter.limit(f"{settings.rate_limit_per_minute}/minute")
def delete_assignment(
    request: Request,
    nik: str = Path(..., description="Employee NIK"),
    current_user = Depends(get_current_user)
):
    """
    Delete an assignment (master_assignment).
    Requires assignment.create permission.
    """
    try:
        if not check_permission(current_user, "assignment.create"):
            raise HTTPException(403, "Permission denied. Required: assignment.create")
        
        # Validate NIK
        nik = validate_nik(nik)
        
        # Check if assignment exists
        existing = supabase.table("master_assignment").select("*").eq("nik", nik).execute()
        if not existing.data:
            raise HTTPException(404, f"Assignment untuk NIK {nik} tidak ditemukan")
        
        # Delete assignment
        delete_res = supabase.table("master_assignment").delete().eq("nik", nik).execute()
        
        return {
            "status": "success",
            "message": f"Assignment untuk {nik} berhasil dihapus"
        }
    
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"delete_assignment failed: {e}", exc_info=True)
        raise HTTPException(500, f"Failed to delete assignment: {str(e)}")


@router.delete("/assignments/slot/{slot_id}")
@limiter.limit(f"{settings.rate_limit_per_minute}/minute")
def delete_assignment_by_slot(
    request: Request,
    slot_id: str = Path(..., description="Slot ID"),
    effective_date: Optional[str] = Query(None, description="Effective date for vacancy (YYYY-MM-DD). If future date, sets end_date instead of deleting."),
    current_user = Depends(get_current_user)
):
    """
    Delete an assignment by slot_id (make slot vacant).
    ✅ SAMA LOGIC DENGAN SALESMAN MANAGEMENT:
    - Jika effective_date di masa depan: Set end_date (assignment berakhir di effective_date)
    - Jika effective_date hari ini atau NULL: DELETE assignment langsung
    
    Requires assignment.create permission.
    """
    try:
        if not check_permission(current_user, "assignment.create"):
            raise HTTPException(403, "Permission denied. Required: assignment.create")
        
        # Validate slot_id
        slot_id = validate_slot_id(slot_id)
        
        # Check if assignment exists for this slot
        existing = supabase.table("master_assignment").select("*").eq("slot_id", slot_id).eq("is_active", True).execute()
        
        if not existing.data:
            raise HTTPException(404, f"Assignment untuk slot {slot_id} tidak ditemukan")
        
        # Get NIK from assignment
        nik = existing.data[0].get('nik')
        if not nik:
            raise HTTPException(400, f"Assignment untuk slot {slot_id} tidak memiliki NIK")
        
        # ✅ SAMA LOGIC DENGAN SALESMAN MANAGEMENT: Handle effective_date
        today = date.today()
        today_str = today.isoformat()
        
        effective_date_value = None
        if effective_date:
            try:
                effective_date_value = datetime.fromisoformat(effective_date).date()
            except (ValueError, AttributeError):
                raise HTTPException(400, f"Format effective_date tidak valid. Gunakan format YYYY-MM-DD: {effective_date}")
        
        is_future_date = effective_date_value and effective_date_value > today
        
        if is_future_date:
            # ✅ Future date: Set end_date (assignment berakhir di effective_date)
            # is_active tetap TRUE agar employee masih bisa login sampai end_date tercapai
            supabase.table("master_assignment").update({
                "end_date": effective_date_value.isoformat()
                # ✅ TIDAK ubah is_active - tetap TRUE agar login tidak terpengaruh
            }).eq("slot_id", slot_id).eq("is_active", True).execute()
            
            logger.info(f"Scheduled vacancy for slot {slot_id} (NIK: {nik}), end_date: {effective_date_value.isoformat()} (is_active tetap TRUE untuk login)")
            
            return {
                "status": "success",
                "message": f"Assignment untuk slot {slot_id} akan berakhir pada {effective_date_value.isoformat()}. Slot akan VACANT mulai tanggal tersebut.",
                "nik": nik,
                "end_date": effective_date_value.isoformat()
            }
        else:
            # Today or past: Delete assignment immediately
            delete_res = supabase.table("master_assignment").delete().eq("slot_id", slot_id).execute()
            
            logger.info(f"Deleted assignment for slot {slot_id} (NIK: {nik}) - Made VACANT")
            
            return {
                "status": "success",
                "message": f"Assignment untuk slot {slot_id} berhasil dihapus. Slot sekarang VACANT.",
                "nik": nik
            }
    
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"delete_assignment_by_slot failed: {e}", exc_info=True)
        raise HTTPException(500, f"Failed to delete assignment: {str(e)}")


