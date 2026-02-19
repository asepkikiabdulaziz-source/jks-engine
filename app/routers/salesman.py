"""
Salesman Router
Handles all salesman/position management endpoints
"""
from fastapi import APIRouter, HTTPException, Depends, Request, Path
from typing import Optional, List, Dict, Any
from collections import defaultdict
from datetime import date
import uuid

from app.auth import get_current_user, check_permission
from app.models.salesman import (
    UpdateSalesmanRequest, UpdateTeamTypeRequest, ReassignEmployeeRequest
)
from app.core.config import settings
from app.core.logger import logger
from app.core.supabase_singleton import supabase
from app.core.http_errors import safe_error_response
from app.core.rate_limit import limiter
from app.core.path_validators import validate_position_code

# Initialize router
router = APIRouter(prefix="/api", tags=["Salesman Management"])

# Supabase client (process-wide singleton)


# ========================================
# HELPER FUNCTIONS
# ========================================

def calculate_slot_actual_status(
    is_active: bool,
    effective_date: Optional[str],
    target_date_str: str
) -> bool:
    """
    Calculate actual status of slot for target_date.
    
    Logic:
    - If is_active = TRUE:
      - effective_date IS NULL OR effective_date <= target_date → ACTIVE ✅
      - effective_date > target_date → NOT YET ACTIVE ❌ (future activation)
    
    - If is_active = FALSE:
      - effective_date IS NULL OR effective_date <= target_date → INACTIVE ❌
      - effective_date > target_date → STILL ACTIVE ✅ (future inactivation)
    
    Args:
        is_active: Status in database (TRUE/FALSE)
        effective_date: When status change takes effect (NULL = already effective)
        target_date_str: Target date to check (YYYY-MM-DD format)
    
    Returns:
        True if slot is ACTIVE for target_date, False if INACTIVE
    """
    if is_active:
        # Active slot: check if already effective
        if effective_date is None or effective_date <= target_date_str:
            return True  # Already active
        else:
            return False  # Not yet active (future activation)
    else:
        # Inactive slot: check if already effective
        if effective_date is None or effective_date <= target_date_str:
            return False  # Already inactive
        else:
            return True  # Still active (future inactivation)


# ========================================
# SALESMAN LIST & QUERY ENDPOINTS
# ========================================

@router.get("/salesman/list")
@limiter.limit(f"{settings.rate_limit_per_minute}/minute")
def get_salesman_list(
    request: Request,
    depo_id: Optional[str] = None,
    effective_date: Optional[str] = None,  # ✅ NEW: Parameter untuk melihat kondisi di tanggal tertentu
    include_future: bool = False,  # ✅ NEW: Parameter untuk include future assignments
    current_user = Depends(get_current_user)
):
    """
    Get detailed list of salesmen with their team types.
    Returns: Depo | Team Type | Kode Sales | NIK | Nama Sales
    Uses master_slots + master_assignment + master_employee (JOIN).
    Used for Salesman Management Table in dashboard.
    
    Args:
        effective_date: Tanggal untuk melihat kondisi (YYYY-MM-DD). 
                       Jika tidak di-set, menggunakan today (current operations).
                       Jika di-set, menampilkan kondisi pada tanggal tersebut.
        include_future: Include future assignments (effective_date > effective_date param)
    
    Default hanya menampilkan current operations (effective_date IS NULL OR effective_date <= effective_date param).
    Set include_future=true untuk menampilkan juga future assignments.
    """
    if not check_permission(current_user, "salesman.view"):
        raise HTTPException(403, "Permission denied. Required: salesman.view")
    try:
        logger.info(f"get_salesman_list called with depo_id={depo_id}, include_future={include_future}")
        
        # Validasi: depo_id harus spesifik, tidak boleh null atau "ALL"
        if not depo_id or depo_id.strip() == "" or depo_id == "ALL":
            logger.warning(f"get_salesman_list called without valid depo_id: {depo_id}")
            return {
                "status": "error",
                "message": "depo_id harus spesifik. Pilih depo terlebih dahulu dari header.",
                "salesmen": []
            }
        
        # ✅ Filter berdasarkan effective_date
        today = date.today()
        today_str = today.isoformat()
        
        # Use effective_date parameter jika di-set, otherwise use today
        # Ini untuk melihat kondisi pada tanggal tertentu (bukan hanya current)
        target_date_str = effective_date if effective_date else today_str
        target_date = date.fromisoformat(target_date_str) if effective_date else today
        logger.info(f"Using target_date: {target_date_str} for salesman list (effective_date param: {effective_date})")
        
        # Step 1: Get ALL SALESMAN slots from master_slots (tanpa filter is_active)
        # ✅ PERUBAHAN: Tampilkan semua slot agar user mendapat informasi yang utuh
        # Fetch all records using pagination (Supabase default limit is 1000)
        # IMPORTANT: Create new query object in each iteration to avoid state reuse issues
        all_slots_data: List[Dict[str, Any]] = []
        page_size = 1000
        start = 0
        
        while True:
            # Create new query object in each iteration
            # ✅ HAPUS filter .eq("is_active", True) - tampilkan semua slot
            slots_query = supabase.table("master_slots").select(
                "slot_id, div_sls, depo_id, is_active, sales_code, effective_date"
            ).eq("job_title", "SALESMAN").eq("depo_id", depo_id)
            
            slots_res = slots_query.range(start, start + page_size - 1).execute()
            if not slots_res.data or len(slots_res.data) == 0:
                break
            
            all_slots_data.extend(slots_res.data)
            
            if len(slots_res.data) < page_size:
                break
            start += page_size
        
        # Create slots_res object with all_slots_data
        class SlotsResult:
            def __init__(self, data):
                self.data = data
        slots_res = SlotsResult(all_slots_data)
        
        if not slots_res.data:
            logger.info("No SALESMAN slots found")
            return {"status": "success", "salesmen": []}
        
        slot_ids = [slot["slot_id"] for slot in slots_res.data]
        slot_map = {slot["slot_id"]: slot for slot in slots_res.data}
        
        logger.info(f"Found {len(slot_ids)} SALESMAN slots (all statuses)")
        logger.debug(f"Sample slot_ids: {slot_ids[:5] if len(slot_ids) > 5 else slot_ids}")
        
        # Step 2: Get assignments from master_assignment (JOIN dengan master_slots via slot_id)
        if not slot_ids:
            logger.warning("slot_ids is empty, cannot query assignments")
            assignment_map = {}
        else:
            try:
                # Log untuk debugging
                logger.info(f"Querying master_assignment for {len(slot_ids)} slot_ids")
                logger.debug(f"Sample slot_ids for query: {slot_ids[:3]}")
                
                assignments_query = supabase.table("master_assignment").select(
                    "nik, slot_id, effective_date, end_date"  # ✅ Include end_date
                ).eq("is_active", True).in_("slot_id", slot_ids)
                
                assignments_res = assignments_query.execute()
                
                # ✅ Filter effective_date dan end_date: Default hanya current operations
                if not include_future and assignments_res.data:
                    # Filter di Python: 
                    # - effective_date IS NULL OR effective_date <= target_date (assignment sudah berlaku)
                    # - end_date IS NULL OR end_date > target_date (assignment belum berakhir)
                    filtered_assignments = []
                    for assignment in assignments_res.data:
                        assignment_effective_date = assignment.get("effective_date")
                        assignment_end_date = assignment.get("end_date")
                        
                        # Check if assignment is effective on target_date
                        is_effective = (assignment_effective_date is None or assignment_effective_date <= target_date_str)
                        
                        # Check if assignment hasn't ended yet on target_date
                        not_ended = (assignment_end_date is None or assignment_end_date > target_date_str)
                        
                        # Include assignment yang efektif dan belum berakhir pada target_date
                        if is_effective and not_ended:
                            filtered_assignments.append(assignment)
                    assignments_res.data = filtered_assignments
                    
                    # Jika ada multiple assignments untuk slot yang sama, ambil yang paling relevan
                    # Priority: assignment dengan effective_date terdekat <= target_date
                    if filtered_assignments:
                        # Group by slot_id
                        from collections import defaultdict
                        assignments_by_slot = defaultdict(list)
                        for a in filtered_assignments:
                            assignments_by_slot[a.get('slot_id')].append(a)
                        
                        # Untuk setiap slot, ambil assignment dengan effective_date terdekat <= target_date
                        best_assignments = []
                        for slot_id, slot_assignments in assignments_by_slot.items():
                            # Sort by effective_date (NULL = oldest, then by date descending)
                            sorted_assignments = sorted(
                                slot_assignments,
                                key=lambda x: (
                                    x.get('effective_date') is None,  # NULL first
                                    x.get('effective_date') or '',  # Then by date
                                ),
                                reverse=True  # NULL and latest dates first
                            )
                            # Ambil yang pertama (paling relevan untuk target_date)
                            best_assignments.append(sorted_assignments[0])
                        
                        assignments_res.data = best_assignments
                
                logger.info(f"Raw assignments response count: {len(assignments_res.data) if assignments_res.data else 0}")
                if assignments_res.data:
                    logger.debug(f"Sample assignments: {assignments_res.data[:3]}")
                
                # Map slot_id to nik - pastikan ada slot_id dan nik
                assignment_map = {
                    a["slot_id"]: a["nik"] 
                    for a in (assignments_res.data or []) 
                    if a.get("slot_id") and a.get("nik")
                }
                
                logger.info(f"Created assignment_map with {len(assignment_map)} entries")
                if assignment_map:
                    sample_map = dict(list(assignment_map.items())[:3])
                    logger.debug(f"Sample assignment_map: {sample_map}")
                else:
                    logger.warning(f"No assignments found for {len(slot_ids)} slot_ids. Sample slot_ids: {slot_ids[:5]}")
                    
            except Exception as e:
                logger.error(f"Failed to query master_assignment: {e}", exc_info=True)
                assignment_map = {}
        
        # Step 3: Get employee data from master_employee (JOIN dengan master_assignment via nik)
        assigned_niks = list(assignment_map.values())
        employee_map = {}
        
        if assigned_niks:
            try:
                emp_res = supabase.table("master_employee").select(
                    "nik, full_name"
                ).in_("nik", assigned_niks).execute()
                if emp_res.data:
                    employee_map = {
                        emp["nik"]: emp.get("full_name", "").strip() 
                        for emp in emp_res.data 
                        if emp.get("nik")
                    }
                logger.info(f"Found {len(employee_map)} employee records")
            except Exception as e:
                logger.warning(f"Could not batch fetch employees: {e}")
        
        # Step 4: Get depo info for display
        all_depo_ids = set([slot.get("depo_id") for slot in slots_res.data if slot.get("depo_id")])
        depo_map = {}
        if all_depo_ids:
            try:
                depo_res = supabase.table("master_depos").select(
                    "depo_id, depo_name"
                ).in_("depo_id", list(all_depo_ids)).execute()
                depo_map = {d["depo_id"]: d for d in (depo_res.data or [])}
            except Exception as e:
                logger.warning(f"Failed to get depo info: {e}")
        
        # Step 5: Build salesmen list (JOIN result)
        salesmen = []
        for slot_id in slot_ids:
            slot_info = slot_map[slot_id]
            nik = assignment_map.get(slot_id)  # From master_assignment
            full_name = employee_map.get(nik, "") if nik else ""  # From master_employee
            
            depo_id_from_slot = slot_info.get("depo_id")
            depo_info = depo_map.get(depo_id_from_slot, {}) if depo_id_from_slot else {}
            depo_display = (
                f"{depo_id_from_slot} - {depo_info.get('depo_name', 'Unknown')}" 
                if depo_info and depo_id_from_slot 
                else (depo_id_from_slot or 'N/A')
            )
            
            # div_sls is the team_type
            team_type = slot_info.get("div_sls") or "N/A"
            
            # sales_code from database, fallback to slot_id
            sales_code = slot_info.get("sales_code") or slot_id
            
            # ✅ PERUBAHAN: Calculate ACTUAL status untuk target_date
            slot_is_active_db = slot_info.get("is_active", True)
            slot_effective_date = slot_info.get("effective_date")
            is_active_actual = calculate_slot_actual_status(
                is_active=slot_is_active_db,
                effective_date=slot_effective_date,
                target_date_str=target_date_str
            )
            
            salesmen.append({
                "position_code": slot_id,
                "depo": depo_display,
                "assigned_depo_ids": [depo_id_from_slot] if depo_id_from_slot else [],
                "team_type": team_type,  # From master_slots.div_sls
                "sales_code": sales_code,  # From master_slots.sales_code
                "nik": nik if nik else "N/A",  # From master_assignment
                "nama_sales": full_name if full_name else "Unknown",  # From master_employee
                "is_active": is_active_actual,  # ✅ ACTUAL status untuk target_date
                "effective_date": slot_effective_date  # Kapan status berubah (optional, untuk reference)
            })
        
        # Sort by nama_sales
        salesmen.sort(key=lambda x: x['nama_sales'])
        
        logger.info(f"Returning {len(salesmen)} salesmen")
        return {"status": "success", "salesmen": salesmen}
    
    except Exception as e:
        logger.error(f"get_salesman_list failed: {e}", exc_info=True)
        raise safe_error_response("Gagal mengambil daftar salesman", 500, str(e))


@router.get("/salesman")
@limiter.limit(f"{settings.rate_limit_per_minute}/minute")
def get_salesman(
    request: Request,
    depo_id: Optional[str] = None,
    include_future: bool = False,  # ✅ NEW: Parameter untuk include future assignments
    current_user = Depends(get_current_user)
):
    """
    Get list of available salesmen.
    Returns all active salesmen from master_slots with assignments from master_assignment.
    Default hanya menampilkan current operations (effective_date IS NULL OR effective_date <= today).
    Set include_future=true untuk menampilkan juga future assignments.
    """
    if not check_permission(current_user, "salesman.view"):
        raise HTTPException(403, "Permission denied. Required: salesman.view")
    try:
        # Step 1: Get all active SALESMAN slots
        # Fetch all records using pagination (Supabase default limit is 1000)
        # IMPORTANT: Create new query object in each iteration to avoid state reuse issues
        all_slots_data: List[Dict[str, Any]] = []
        page_size = 1000
        start = 0
        
        # ✅ Filter berdasarkan effective_date
        today = date.today()
        today_str = today.isoformat()
        
        while True:
            # Create new query object in each iteration
            slots_query = supabase.table("master_slots").select("slot_id, div_sls, depo_id, is_active, effective_date").eq("job_title", "SALESMAN").eq("is_active", True)
            
            # Filter by depo if provided
            if depo_id:
                slots_query = slots_query.eq("depo_id", depo_id)
            
            slots_res = slots_query.range(start, start + page_size - 1).execute()
            if not slots_res.data or len(slots_res.data) == 0:
                break
            
            # Note: master_slots tidak punya effective_date, jadi semua slot langsung di-include
            # Filter effective_date hanya berlaku untuk master_assignment
            all_slots_data.extend(slots_res.data)
            
            if len(slots_res.data) < page_size:
                break
            start += page_size
        
        # Create slots_res object with all_slots_data
        class SlotsResult:
            def __init__(self, data):
                self.data = data
        slots_res = SlotsResult(all_slots_data)
        
        if not slots_res.data:
            return {
                "status": "success",
                "salesmen": []
            }
        
        slot_ids = [slot["slot_id"] for slot in slots_res.data]
        slot_map = {slot["slot_id"]: slot for slot in slots_res.data}
        
        # Step 2: Get assignments from master_assignment
        assignments_query = supabase.table("master_assignment").select("nik, slot_id, effective_date, end_date").eq("is_active", True).in_("slot_id", slot_ids)
        
        assignments_res = assignments_query.execute()
        
        # ✅ Filter effective_date dan end_date: Default hanya current operations
        if not include_future and assignments_res.data:
            # Filter di Python: 
            # - effective_date IS NULL OR effective_date <= today (assignment sudah berlaku)
            # - end_date IS NULL OR end_date > today (assignment belum berakhir)
            filtered_assignments = []
            for assignment in assignments_res.data:
                effective_date = assignment.get("effective_date")
                end_date = assignment.get("end_date")
                
                # Check if assignment is effective and not ended
                is_effective = (effective_date is None or effective_date <= today_str)
                not_ended = (end_date is None or end_date > today_str)
                
                # Include jika assignment efektif dan belum berakhir
                if is_effective and not_ended:
                    filtered_assignments.append(assignment)
            assignments_res.data = filtered_assignments
        
        # Map slot_id to nik
        assignment_map = {a["slot_id"]: a["nik"] for a in (assignments_res.data or [])}
        
        # Step 3: Get employee data for assigned slots
        assigned_niks = list(assignment_map.values())
        employee_map = {}
        
        if assigned_niks:
            try:
                emp_res = supabase.table("master_employee").select("nik, full_name").in_("nik", assigned_niks).execute()
                if emp_res.data:
                    employee_map = {emp["nik"]: emp.get("full_name", "").strip() for emp in emp_res.data if emp.get("nik")}
            except Exception as e:
                logger.warning(f"Could not batch fetch employees: {e}")
        
        # Step 4: Build salesmen list
        salesmen = []
        for slot_id in slot_ids:
            slot_info = slot_map[slot_id]
            nik = assignment_map.get(slot_id)
            
            # Get full_name from employee_map
            full_name = employee_map.get(nik, "") if nik else ""
            
            # Use slot_id as login_code (format: {depo_id}-{sequence})
            # Extract sequence for display
            login_code = slot_id.split('-')[-1] if '-' in slot_id else slot_id
            
            salesmen.append({
                "id": slot_id,  # Use slot_id as ID
                "login_code": login_code,
                "full_name": full_name if full_name else "VACANT",
                "depo_id": slot_info.get("depo_id"),
                "position_code": slot_id  # slot_id is the position_code
            })
        
        # Sort by full_name
        salesmen.sort(key=lambda x: x["full_name"])
        
        return {
            "status": "success",
            "salesmen": salesmen
        }
        
    except Exception as e:
        logger.error(f"Failed to get salesman list: {e}", exc_info=True)
        raise safe_error_response("Gagal mengambil daftar salesman", 500, str(e))


@router.get("/team-types")
def get_team_types(current_user = Depends(get_current_user)):
    """
    Get list of valid team types from master_slots.
    Note: standard_team_config table has been removed.
    """
    if not check_permission(current_user, "salesman.view"):
        raise HTTPException(403, "Permission denied. Required: salesman.view")
    try:
        # Get unique team types from master_slots instead
        res = supabase.table("master_slots")\
            .select("div_sls")\
            .not_.is_("div_sls", "null")\
            .eq("is_active", True)\
            .execute()
        
        if not res.data:
            return {"status": "success", "team_types": []}
        
        # Extract unique team types
        team_types = list(set([s.get("div_sls") for s in res.data if s.get("div_sls")]))
        team_types.sort()
        
        # Format response (without description, work_days, cycle, strategy since standard_team_config is removed)
        formatted = [{"team_type": tt} for tt in team_types]
        
        return {"status": "success", "team_types": formatted}
    
    except Exception as e:
        logger.error(f"get_team_types failed: {e}", exc_info=True)
        raise HTTPException(500, f"Failed to load team types: {str(e)}")


@router.get("/employees")
def get_available_employees(depo_id: Optional[str] = None, current_user = Depends(get_current_user)):
    """
    Get list of employees available for assignment.
    ✅ PERBAIKAN: Filter berdasarkan employee_position_history sesuai depo_id.
    Shows current assignment status.
    """
    if not check_permission(current_user, "salesman.view"):
        raise HTTPException(403, "Permission denied. Required: salesman.view")
    try:
        # ✅ PERBAIKAN: Get employees dari employee_position_history sesuai depo_id
        # Jika depo_id tidak ada, tampilkan semua employee
        today = date.today()
        today_str = today.isoformat()
        
        # Get slot info untuk mendapatkan job_title (default: SALESMAN)
        slot_job_title = "SALESMAN"  # Default untuk salesman management
        
        # Query employee_position_history untuk mendapatkan employee yang eligible
        pos_query = supabase.table("employee_position_history").select("employee_nik, depo_id, branch_id, region_id, job_title_code")
        pos_query = pos_query.eq("job_title_code", slot_job_title).is_("end_date", "null")
        
        # Filter by depo_id jika provided
        # ✅ PERBAIKAN: Parse depo_id dari format "ID - NAME" menjadi hanya "ID"
        parsed_depo_id = depo_id
        if depo_id and depo_id != "ALL" and " - " in depo_id:
            parsed_depo_id = depo_id.split(" - ")[0].strip()
            logger.info(f"Parsed depo_id from '{depo_id}' to '{parsed_depo_id}'")
        
        if parsed_depo_id and parsed_depo_id != "ALL":
            pos_query = pos_query.eq("depo_id", parsed_depo_id)
        
        pos_res = pos_query.execute()
        
        # Get employee NIKs dari position history
        eligible_niks = [p.get('employee_nik') for p in (pos_res.data or []) if p.get('employee_nik')]
        
        if not eligible_niks:
            return {"status": "success", "employees": []}
        
        # Get employee details dari master_employee
        emp_query = supabase.table("master_employee").select("nik, full_name, email, phone")
        emp_query = emp_query.in_("nik", eligible_niks)
        
        employees_res = emp_query.execute()
        
        if not employees_res.data:
            return {"status": "success", "employees": []}
        
        # ✅ PERBAIKAN: Get all assignments from master_assignment dengan filter effective_date dan end_date
        # Filter by depo_id if provided (via slot's depo_id)
        assignments_query = supabase.table("master_assignment").select("nik, slot_id, effective_date, end_date").eq("is_active", True)
        
        # If depo_id provided, filter assignments by slot's depo_id
        # ✅ PERBAIKAN: Jika depo_id=ALL atau null, tampilkan semua employee (tidak filter by depo)
        if parsed_depo_id and parsed_depo_id != "ALL":
            # Get slot_ids for this depo
            slots_res = supabase.table("master_slots").select("slot_id").eq("depo_id", parsed_depo_id).execute()
            depo_slot_ids = [s["slot_id"] for s in (slots_res.data or []) if s.get("slot_id")]
            if depo_slot_ids:
                assignments_query = assignments_query.in_("slot_id", depo_slot_ids)
            else:
                # No slots for this depo, tapi tetap tampilkan semua employee (hanya tidak ada yang assigned)
                # Jangan return empty, biarkan employee list tetap ditampilkan
                pass
        
        assignments_res = assignments_query.execute()
        
        # ✅ Filter effective_date dan end_date: Hanya current assignments (effective dan belum berakhir)
        # - effective_date IS NULL OR effective_date <= today (assignment sudah berlaku)
        # - end_date IS NULL OR end_date > today (assignment belum berakhir)
        current_assignments = []
        if assignments_res.data:
            for assignment in assignments_res.data:
                assignment_effective_date = assignment.get("effective_date")
                assignment_end_date = assignment.get("end_date")
                
                # Check if assignment is effective on today
                is_effective = (assignment_effective_date is None or assignment_effective_date <= today_str)
                
                # Check if assignment hasn't ended yet on today
                not_ended = (assignment_end_date is None or assignment_end_date > today_str)
                
                # Include assignment yang efektif dan belum berakhir pada today
                if is_effective and not_ended:
                    current_assignments.append(assignment)
        
        # Map nik to slot_id (hanya dari current assignments)
        nik_to_slot = {a["nik"]: a["slot_id"] for a in current_assignments if a.get("nik") and a.get("slot_id")}
        
        # Get slot_ids to fetch sales_code and depo_id from master_slots
        slot_ids = list(nik_to_slot.values())
        slot_info_map = {}
        
        if slot_ids:
            try:
                slots_res = supabase.table("master_slots").select("slot_id, sales_code, depo_id").in_("slot_id", slot_ids).execute()
                slot_info_map = {
                    s["slot_id"]: {
                        "sales_code": s.get("sales_code"),
                        "depo_id": s.get("depo_id")
                    }
                    for s in (slots_res.data or []) if s.get("slot_id")
                }
            except Exception as e:
                logger.warning(f"Could not fetch slot info from master_slots: {e}")
        
        # Build employee list with assignment status
        employees = []
        for emp in employees_res.data:
            nik = emp.get('nik')
            if not nik:
                continue
                
            assignment_slot_id = nik_to_slot.get(nik)
            slot_info = slot_info_map.get(assignment_slot_id) if assignment_slot_id else None
            sales_code = slot_info.get("sales_code") if slot_info else None
            assigned_depo_id = slot_info.get("depo_id") if slot_info else None
            
            employees.append({
                "nik": nik,
                "full_name": emp.get('full_name', 'Unknown'),
                "email": emp.get('email'),
                "phone": emp.get('phone'),
                "assigned_depo_id": assigned_depo_id,  # Depo from slot assignment
                "is_assigned": assignment_slot_id is not None,
                "current_position": assignment_slot_id,
                "current_username": sales_code  # Use sales_code from master_slots
            })
        
        # Sort by full_name
        employees.sort(key=lambda x: x['full_name'])
        
        return {"status": "success", "employees": employees}
    
    except Exception as e:
        logger.error(f"get_available_employees failed: {e}", exc_info=True)
        raise HTTPException(500, f"Failed to load employees: {str(e)}")


# ========================================
# SALESMAN CRUD ENDPOINTS
# ========================================

# REMOVED: POST /api/salesman endpoint
# Logic create slot sudah dipindah ke HR Dashboard (user_management.py)
# Endpoint ini dihapus untuk menghindari duplikasi dan konsistensi data


@router.get("/salesman/verify/{position_code}")
@limiter.limit(f"{settings.rate_limit_per_minute}/minute")
def verify_salesman_data(
    request: Request,
    position_code: str = Path(..., description="Position Code"),
    current_user = Depends(get_current_user)
):
    """
    Verify if salesman data exists in database.
    Checks both master_slots and master_assignment tables.
    Useful for debugging missing data issues.
    """
    if not check_permission(current_user, "salesman.view"):
        raise HTTPException(403, "Permission denied. Required: salesman.view")
    
    # Validate position_code
    position_code = validate_position_code(position_code)
    
    try:
        # ✅ OPTIMIZED: Single query dengan foreign key joins (3 queries → 1 query)
        # Get slot dengan assignment dan employee dalam 1 query
        slot_res = supabase.table("master_slots").select(
            "*, master_assignment(*, master_employee(*))"
        ).eq("slot_id", position_code).eq("job_title", "SALESMAN").execute()
        
        if not slot_res.data:
            return {
                "status": "success",
                "position_code": position_code,
                "slot_exists": False,
                "assignment_exists": False,
                "employee_exists": False,
                "slot_data": None,
                "assignment_data": None,
                "employee_data": None,
                "is_visible_in_list": False
            }
        
        slot_data = slot_res.data[0]
        
        # Extract nested data dari FK join
        assignment_data = None
        employee_data = None
        
        # Handle FK join response (bisa berupa list atau dict)
        assignment_list = slot_data.get('master_assignment')
        if assignment_list:
            # Supabase FK join bisa return list atau single object
            if isinstance(assignment_list, list):
                # Filter hanya yang is_active = True
                active_assignments = [a for a in assignment_list if a.get('is_active') == True]
                assignment_data = active_assignments[0] if active_assignments else None
            else:
                # Single object, check is_active
                if assignment_list.get('is_active') == True:
                    assignment_data = assignment_list
            
            # Extract employee data dari assignment
            if assignment_data:
                employee_list = assignment_data.get('master_employee')
                if employee_list:
                    if isinstance(employee_list, list):
                        employee_data = employee_list[0] if employee_list else None
                    else:
                        employee_data = employee_list
        
        return {
            "status": "success",
            "position_code": position_code,
            "slot_exists": slot_data is not None,
            "assignment_exists": assignment_data is not None,
            "employee_exists": employee_data is not None,
            "slot_data": slot_data,
            "assignment_data": assignment_data,
            "employee_data": employee_data,
            "is_visible_in_list": (
                slot_data is not None and 
                slot_data.get('is_active') == True and
                slot_data.get('job_title') == 'SALESMAN'
            ) if slot_data else False
        }
    
    except Exception as e:
        logger.error(f"verify_salesman_data failed: {e}", exc_info=True)
        raise HTTPException(500, f"Failed to verify data: {str(e)}")


@router.put("/salesman/{position_code}")
def update_salesman_comprehensive(
    request: Request,
    payload: UpdateSalesmanRequest,
    position_code: str = Path(..., description="Position Code"),
    current_user = Depends(get_current_user)
):
    """
    Comprehensive update for salesman position (ALL-IN-ONE endpoint).
    
    Can handle:
    1. Team type change (div_sls) - requires slot.edit
    2. Employee reassignment (change employee or make vacant) - requires assignment.edit
    3. Status change (ACTIVE / VACANT / NON_AKTIF) - requires slot.edit and/or assignment.edit
    
    Status logic:
    - ACTIVE: slot active, employee assigned (master_assignment exists)
    - VACANT: slot active, no employee (master_assignment deleted)
    - NON_AKTIF: slot deactivated (is_active = False, master_assignment deleted)
    
    Permissions:
    - slot.edit: Required for updating team_type (div_sls) and status (is_active)
    - assignment.edit: Required for reassigning employee or making vacant
    """
    try:
        # Validate position_code
        position_code = validate_position_code(position_code)
        
        # ✅ OPTIMIZED: Single query untuk slot + assignment (cache untuk reuse)
        # Query slot terlebih dahulu untuk check permission yang tepat
        slot_res = supabase.table("master_slots").select(
            "*, master_assignment(*)"
        ).eq("slot_id", position_code).eq("job_title", "SALESMAN").execute()
        
        if not slot_res.data:
            raise HTTPException(404, f"Slot {position_code} not found or not a SALESMAN role")
        
        slot = slot_res.data[0]
        
        # Check permissions based on actions that will be performed
        needs_slot_edit = False
        needs_assignment_edit = False
        
        # ✅ DIV_SLS tidak boleh diubah, jadi tidak perlu slot.edit untuk team_type
        # if payload.team_type:
        #     needs_slot_edit = True  # REMOVED: DIV_SLS is immutable
        
        if payload.nik or payload.status.upper() in ["VACANT", "NON_AKTIF"]:
            needs_assignment_edit = True
        
        if payload.status.upper() == "NON_AKTIF":
            needs_slot_edit = True  # Still need slot.edit untuk set is_active = False
        elif payload.status.upper() == "ACTIVE" and payload.nik:
            # ✅ PERBAIKAN: ACTIVE dengan assignment mungkin perlu slot.edit jika slot sebelumnya inactive
            # Cek apakah slot saat ini inactive
            slot_current_is_active = slot.get('is_active', True)
            if not slot_current_is_active:
                needs_slot_edit = True  # Perlu slot.edit untuk mengaktifkan slot
        
        # Check permissions
        if needs_slot_edit and not check_permission(current_user, "slot.edit"):
            raise HTTPException(403, "Permission denied. Required: slot.edit")
        
        if needs_assignment_edit and not check_permission(current_user, "assignment.edit"):
            raise HTTPException(403, "Permission denied. Required: assignment.edit")
        
        # Extract assignment dari FK join (cache untuk reuse, avoid redundant query)
        assignment_list = slot.get('master_assignment')
        current_assignment_data = None
        if assignment_list:
            if isinstance(assignment_list, list):
                # Filter hanya yang is_active = True
                active_assignments = [a for a in assignment_list if a.get('is_active') == True]
                current_assignment_data = active_assignments[0] if active_assignments else None
            else:
                # Single object, check is_active
                if assignment_list.get('is_active') == True:
                    current_assignment_data = assignment_list
        
        # Handle effective_date (didefinisikan di sini agar bisa digunakan di validasi team_type)
        today = date.today()
        today_str = today.isoformat()
        effective_date = payload.effective_date if payload.effective_date else today_str
        is_future_date = effective_date > today_str
        
        # ✅ DIV_SLS TIDAK BOLEH DIUBAH (IMMUTABLE FIELD)
        # Jika payload.team_type dikirim, kita ignore (tidak update div_sls)
        if payload.team_type:
            logger.info(f"Ignoring team_type update request for slot {position_code} - DIV_SLS is immutable")
            # Tidak perlu update div_sls, langsung skip ke assignment logic
        
        # Handle employee reassignment via master_assignment
        new_nik = None
        
        # ✅ PERBAIKAN: VACANT dan NON_AKTIF dihandle dengan end_date
        # - VACANT: Set end_date untuk assignment (make vacant)
        # - effective_date dan end_date HANYA untuk filter di query/view (menampilkan kondisi di tanggal tertentu)
        # - Login tetap sederhana: hanya cek is_active = TRUE (tidak filter tanggal)
        if payload.status.upper() in ["VACANT", "NON_AKTIF"]:
            # Make VACANT: Set end_date untuk assignment
            if current_assignment_data:
                old_nik = current_assignment_data.get('nik')
                if is_future_date:
                    # ✅ Future date: Set end_date (assignment berakhir di effective_date)
                    # is_active tetap TRUE agar employee masih bisa login sampai end_date tercapai
                    # Filter tanggal hanya untuk query/view, bukan untuk login
                    supabase.table("master_assignment").update({
                        "end_date": effective_date
                        # ✅ TIDAK ubah is_active - tetap TRUE agar login tidak terpengaruh
                        # Filter end_date hanya untuk query/view, bukan untuk login
                    }).eq("slot_id", position_code).eq("is_active", True).execute()
                    logger.info(f"Scheduled vacancy for slot {position_code} (NIK: {old_nik}), end_date: {effective_date} (is_active tetap TRUE untuk login)")
                else:
                    # Today or past: Delete assignment immediately
                    supabase.table("master_assignment").delete().eq("slot_id", position_code).eq("is_active", True).execute()
                    logger.info(f"Deleted assignment for slot {position_code} (NIK: {old_nik}) - Made VACANT")
        else:
            # ACTIVE status with employee change
            if payload.nik:
                # Validate new employee exists
                # NOTE: master_employee uses 'nik' as primary key
                try:
                    emp_res = supabase.table("master_employee").select("nik").eq("nik", payload.nik).execute()
                    if not emp_res.data:
                        raise HTTPException(404, f"Employee dengan NIK {payload.nik} tidak ditemukan")
                    new_nik = payload.nik
                except HTTPException:
                    raise
                except Exception as e:
                    logger.error(f"Error looking up employee: {e}", exc_info=True)
                    raise HTTPException(500, f"Error saat mencari employee: {str(e)}")
                
                # Check if new employee is already assigned elsewhere (current assignments only)
                existing_assignment = supabase.table("master_assignment").select("*").eq("nik", new_nik).eq("is_active", True).execute()
                if existing_assignment.data:
                    # Filter only current assignments (effective_date IS NULL OR <= today)
                    current_existing = [
                        a for a in existing_assignment.data
                        if a.get('effective_date') is None or a.get('effective_date') <= today_str
                    ]
                    if current_existing:
                        # Make old slot VACANT (delete old assignment if today, or schedule if future)
                        old_slot_id = current_existing[0]['slot_id']
                        if not is_future_date:
                            supabase.table("master_assignment").delete().eq("slot_id", old_slot_id).eq("is_active", True).execute()
                            logger.info(f"Auto-vacancy: {old_slot_id} is now VACANT (employee moved)")
                
                # ✅ UPSERT LOGIC: Handle assignment update/create (termasuk reassign setelah VACANT)
                if is_future_date:
                    # Future date: Create new assignment with effective_date (preserve current)
                    supabase.table("master_assignment").insert({
                        "slot_id": position_code,
                        "nik": new_nik,
                        "is_active": True,
                        "effective_date": effective_date,
                        "end_date": None  # ✅ Assignment baru belum berakhir
                    }).execute()
                    logger.info(f"Created future assignment for slot {position_code} with NIK {new_nik}, effective {effective_date}")
                else:
                    # Today or past: UPSERT logic
                    # ✅ PERBAIKAN: Cek apakah ada assignment (termasuk yang sudah di-delete dengan is_active=False)
                    # untuk handle reassign ke employee yang sama setelah VACANT
                    all_assignments = supabase.table("master_assignment").select("*").eq("slot_id", position_code).execute()
                    existing_assignment = None
                    if all_assignments.data:
                        # Cari assignment yang aktif atau yang baru saja di-delete
                        existing_assignment = all_assignments.data[0] if all_assignments.data else None
                    
                    if existing_assignment:
                        # ✅ UPSERT: Update existing assignment (termasuk yang is_active=False untuk reactivate)
                        supabase.table("master_assignment").update({
                            "nik": new_nik,
                            "is_active": True,  # ✅ Reactivate jika sebelumnya di-delete
                            "effective_date": None,  # Clear effective_date for immediate effect
                            "end_date": None  # ✅ Clear end_date jika reassign
                        }).eq("slot_id", position_code).execute()  # ✅ Tidak filter is_active agar bisa reactivate
                        logger.info(f"UPSERT: Updated/reactivated assignment for slot {position_code} to NIK {new_nik}")
                    else:
                        # Insert new assignment
                        supabase.table("master_assignment").insert({
                            "slot_id": position_code,
                            "nik": new_nik,
                            "is_active": True,
                            "effective_date": None,
                            "end_date": None  # ✅ Assignment baru belum berakhir
                        }).execute()
                        logger.info(f"Created new assignment for slot {position_code} with NIK {new_nik}")
        
        # ✅ PERBAIKAN: Status update logic
        # - VACANT: Hanya hapus assignment (sudah dihandle di atas), TIDAK ubah is_active
        # - NON_AKTIF: Ubah is_active = False dengan effective_date (agar engine calculate benar)
        #   Login tetap bisa karena view_auth_session TIDAK menggunakan effective_date dari slot sebagai filter
        # - ACTIVE: Pastikan slot aktif (jika perlu)
        if payload.status.upper() == "NON_AKTIF":
            # NON_AKTIF: Set is_active = False dengan effective_date (jika kolom ada)
            # Engine akan calculate dengan benar (menggunakan calculate_slot_actual_status)
            # Login tetap bisa karena view_auth_session TIDAK filter berdasarkan effective_date dari slot
            try:
                if is_future_date:
                    # Future date: Schedule deactivation (is_active = False dengan effective_date)
                    supabase.table("master_slots").update({
                        "is_active": False,
                        "effective_date": effective_date
                    }).eq("slot_id", position_code).execute()
                    logger.info(f"Scheduled slot deactivation for {position_code}, effective {effective_date}")
                else:
                    # Today or past: Deactivate immediately
                    supabase.table("master_slots").update({
                        "is_active": False,
                        "effective_date": None  # NULL = current operations
                    }).eq("slot_id", position_code).execute()
                    logger.info(f"Deactivated slot {position_code} (immediate)")
            except Exception as e:
                # ✅ Fallback: Jika update dengan effective_date gagal (kolom mungkin tidak ada), update hanya is_active
                error_msg = str(e).lower()
                if "effective_date" in error_msg or "column" in error_msg:
                    logger.warning(f"effective_date column may not exist, updating is_active only: {e}")
                    supabase.table("master_slots").update({"is_active": False}).eq("slot_id", position_code).execute()
                    logger.info(f"Deactivated slot {position_code} (is_active only)")
                else:
                    # Jika error bukan karena kolom tidak ada, re-raise
                    raise
        elif payload.status.upper() == "VACANT":
            # VACANT: Hanya hapus assignment, slot tetap aktif (is_active tidak diubah)
            # Jika slot sebelumnya NON_AKTIF dan sekarang VACANT, aktifkan slot
            slot_current_is_active = slot.get('is_active', True)
            if not slot_current_is_active:
                # Slot sebelumnya inactive, aktifkan sekarang
                try:
                    if is_future_date:
                        # Future date: Schedule activation
                        supabase.table("master_slots").update({
                            "is_active": True,
                            "effective_date": effective_date
                        }).eq("slot_id", position_code).execute()
                        logger.info(f"Scheduled slot activation for {position_code}, effective {effective_date}")
                    else:
                        # Today or past: Activate immediately
                        supabase.table("master_slots").update({
                            "is_active": True,
                            "effective_date": None
                        }).eq("slot_id", position_code).execute()
                        logger.info(f"Activated slot {position_code} (from NON_AKTIF to VACANT)")
                except Exception as e:
                    # ✅ Fallback: Jika update dengan effective_date gagal (kolom mungkin tidak ada), update hanya is_active
                    error_msg = str(e).lower()
                    if "effective_date" in error_msg or "column" in error_msg:
                        logger.warning(f"effective_date column may not exist, updating is_active only: {e}")
                        supabase.table("master_slots").update({"is_active": True}).eq("slot_id", position_code).execute()
                        logger.info(f"Activated slot {position_code} (is_active only)")
                    else:
                        # Jika error bukan karena kolom tidak ada, re-raise
                        raise
        elif payload.status.upper() == "ACTIVE":
            # ✅ ACTIVE: Bisa dengan atau tanpa assignment
            # - Jika dengan NIK: Assign employee (sudah dihandle di atas)
            # - Jika tanpa NIK: Hanya aktifkan slot (VACANT tapi aktif)
            slot_current_is_active = slot.get('is_active', True)
            if not slot_current_is_active:
                # Slot sebelumnya inactive, aktifkan sekarang
                try:
                    if is_future_date:
                        supabase.table("master_slots").update({
                            "is_active": True,
                            "effective_date": effective_date
                        }).eq("slot_id", position_code).execute()
                        logger.info(f"Scheduled slot activation for {position_code}, effective {effective_date}")
                    else:
                        supabase.table("master_slots").update({
                            "is_active": True,
                            "effective_date": None
                        }).eq("slot_id", position_code).execute()
                        logger.info(f"Activated slot {position_code} (from NON_AKTIF to ACTIVE)")
                except Exception as e:
                    # ✅ Fallback: Jika update dengan effective_date gagal (kolom mungkin tidak ada), update hanya is_active
                    error_msg = str(e).lower()
                    if "effective_date" in error_msg or "column" in error_msg:
                        logger.warning(f"effective_date column may not exist, updating is_active only: {e}")
                        supabase.table("master_slots").update({"is_active": True}).eq("slot_id", position_code).execute()
                        logger.info(f"Activated slot {position_code} (is_active only)")
                    else:
                        # Jika error bukan karena kolom tidak ada, re-raise
                        raise
        
        return {
            "status": "success",
            "message": f"Slot {position_code} updated successfully",
            "details": {
                "position_code": position_code,
                "team_type": payload.team_type or slot.get('div_sls'),
                "employee_status": payload.status.upper(),
                "is_vacant": new_nik is None
            }
        }
    
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"update_salesman_comprehensive failed: {e}", exc_info=True)
        raise HTTPException(500, f"Failed to update salesman: {str(e)}")


# ========================================
# TEAM STRATEGY CONFIGURATION ENDPOINTS
# ========================================

@router.get("/team-strategy-config")
def get_team_strategy_config(
    depo_id: str,
    effective_date: Optional[str] = None,  # ✅ NEW: Parameter untuk melihat kondisi di tanggal tertentu
    current_user = Depends(get_current_user)
):
    """
    Get team strategy configuration based on ACTIVE salesman slots.
    This auto-populates the "STRATEGI TIM" form with actual salesman count.
    
    Returns team configs grouped by team_type (div_sls) with actual personnel count.
    Only counts: is_active = TRUE and assignment exists in master_assignment (assigned, not vacant).
    
    Args:
        depo_id: Depo ID untuk filter slots
        effective_date: Tanggal efektif untuk melihat kondisi (format: YYYY-MM-DD). 
                       Jika None, menggunakan tanggal hari ini (current operations).
    """
    if not check_permission(current_user, "salesman.view"):
        raise HTTPException(403, "Permission denied. Required: salesman.view")
    try:
        # ✅ PERUBAHAN: Gunakan effective_date jika diberikan, jika tidak gunakan today
        if effective_date:
            try:
                target_date = date.fromisoformat(effective_date)
                target_date_str = target_date.isoformat()
            except ValueError:
                raise HTTPException(400, f"Invalid effective_date format. Expected YYYY-MM-DD, got: {effective_date}")
        else:
            target_date = date.today()
            target_date_str = target_date.isoformat()
        
        # Query semua salesman slots untuk depo ini (tanpa filter is_active)
        slots_res_all = supabase.table("master_slots")\
            .select("slot_id, div_sls, is_active, depo_id, effective_date")\
            .eq("job_title", "SALESMAN")\
            .eq("depo_id", depo_id)\
            .execute()
        
        if not slots_res_all.data:
            return {
                "status": "success",
                "depo_id": depo_id,
                "team_configs": [],
                "message": "No salesman slots found"
            }
        
        # ✅ Filter: Hanya slot yang AKTIF untuk target_date (status AKTUAL)
        active_slots = []
        for slot in slots_res_all.data:
            is_active_actual = calculate_slot_actual_status(
                is_active=slot.get("is_active", True),
                effective_date=slot.get("effective_date"),
                target_date_str=target_date_str
            )
            if is_active_actual:
                active_slots.append(slot)
        
        if not active_slots:
            return {
                "status": "success",
                "depo_id": depo_id,
                "team_configs": [],
                "message": f"No active salesman slots found for {target_date_str}"
            }
        
        # Get slot_ids to check assignments
        slot_ids = [s['slot_id'] for s in active_slots]
        
        # Get master_assignment to check which slots are actually assigned (not vacant)
        # ✅ Filter assignment berdasarkan effective_date untuk current operations
        slot_to_nik = {}
        if slot_ids:
            try:
                assignments_res = supabase.table("master_assignment")\
                    .select("slot_id, nik, effective_date")\
                    .eq("is_active", True)\
                    .in_("slot_id", slot_ids)\
                    .execute()
                
                # Filter: Hanya assignment yang effective untuk target_date
                filtered_assignments = []
                for assignment in (assignments_res.data or []):
                    assignment_effective_date = assignment.get("effective_date")
                    if assignment_effective_date is None or assignment_effective_date <= target_date_str:
                        filtered_assignments.append(assignment)
                
                # Map slot_id to nik (if nik exists, slot is assigned)
                slot_to_nik = {
                    a['slot_id']: a.get('nik')
                    for a in filtered_assignments
                    if a.get('slot_id') and a.get('nik')
                }
            except Exception as e:
                logger.warning(f"Failed to query master_assignment for slot codes: {e}")
                # Continue with empty mapping - all slots will be considered vacant
        
        # Group by team_type (div_sls)
        # ✅ LOGIC: Engine menghitung semua slot ACTIVE (assigned + vacant)
        # - VACANT = slot aktif tapi tidak ada employee → MASIH DIHITUNG (slot tetap ada)
        # - INACTIVE = slot tidak aktif → TIDAK DIHITUNG (slot tidak akan dipakai)
        team_stats = defaultdict(lambda: {"total_slots": 0, "assigned": 0, "vacant": 0, "active_slots": 0})
        
        # ✅ Gunakan active_slots (sudah di-filter berdasarkan status AKTUAL)
        # active_slots = semua slot yang ACTIVE untuk target_date (baik assigned maupun vacant)
        for slot in active_slots:
            team_type = slot.get('div_sls') or 'UNASSIGNED'
            slot_id = slot['slot_id']
            
            team_stats[team_type]["total_slots"] += 1
            team_stats[team_type]["active_slots"] += 1  # ✅ Semua active_slots dihitung untuk engine
            
            nik = slot_to_nik.get(slot_id)
            if nik:
                team_stats[team_type]["assigned"] += 1
            else:
                team_stats[team_type]["vacant"] += 1
        
        # Get standard team config for each team type (for default strategy, cycle, etc.)
        team_types = list(team_stats.keys())
        # standard_team_config table has been removed - use defaults only
        
        # Build team_configs for API response
        team_configs = []
        for team_type, stats in team_stats.items():
            # Use default values (standard_team_config removed)
            std_config = {}
            
            # ✅ personnel default = assigned count agar sama dengan "Jml Sales" di Division Summary (angka bawah)
            # User bisa edit MPP di form sampai max active_slots jika ingin pakai slot vacant juga.
            assigned_count = stats["assigned"]
            active_slots_count = stats["active_slots"]
            team_configs.append({
                "team_type": team_type,
                "flags": [team_type],  # TeamConfig.flags expects List[str]
                "personnel": assigned_count,  # Default = assigned (sama dengan Jml Sales di Division Summary)
                "active_slots": active_slots_count,  # Max MPP yang bisa dipakai (assigned + vacant)
                "total_slots": stats["total_slots"],
                "vacant_slots": stats["vacant"],
                # Default strategy: NATURAL (works for both CURRENT and NEXT engine)
                "strategy": std_config.get("strategy", "NATURAL"),
                "cycle": std_config.get("cycle", "WEEKLY"),
                # New mix-and-match defaults (aligned with TeamConfig model)
                "admin_lock": "TOKO",  # Default: TOKO (was "NONE" in legacy)
                "split_direction": "VERTICAL",  # For FLEET linear slicing fallback
                "balance_ratio": 0.8,
                # Legacy fields (kept for backward compatibility with CURRENT engine)
                "lock_level": "TOKO",  # Alias for admin_lock (was "NONE" in legacy)
                "split_dir": "Utara-Selatan",  # Legacy format (FLEET split direction)
                "work_days": std_config.get("work_days", 6),
                "std_stores_per_salesman": std_config.get("std_stores_per_salesman"),
                "description": std_config.get("description"),
                "has_vacant": stats["vacant"] > 0,
                "is_ready": stats["assigned"] > 0  # Ready if at least 1 assigned
            })
        
        # Sort by team_type
        team_configs.sort(key=lambda x: x['team_type'])
        
        return {
            "status": "success",
            "depo_id": depo_id,
            "team_configs": team_configs,
            "summary": {
                "total_team_types": len(team_configs),
                "total_assigned_personnel": sum(t['personnel'] for t in team_configs),
                "total_slots": sum(t['total_slots'] for t in team_configs),
                "total_vacant": sum(t['vacant_slots'] for t in team_configs),
                "ready_teams": [t['team_type'] for t in team_configs if t['is_ready']]
            }
        }
    
    except Exception as e:
        logger.error(f"get_team_strategy_config failed: {e}", exc_info=True)
        raise HTTPException(500, f"Failed to load team strategy config: {str(e)}")

