"""
Assignment Services Router
Handles plan assignments and slot information endpoints
"""
from fastapi import APIRouter, HTTPException, Depends, Request, Path
from typing import Optional
from app.auth import get_current_user, check_permission
from app.models.routing import AssignSalesmanRequest
from app.core.config import settings
from app.core.logger import logger
from app.core.supabase_singleton import supabase
from app.core.http_errors import safe_error_response
from app.core.rate_limit import limiter
from app.core.path_validators import validate_plan_id

# Initialize router
router = APIRouter(prefix="/api", tags=["Assignment Services"])

# Supabase client (process-wide singleton)


# --- HELPER FUNCTIONS ---
@router.get("/plan-assignments/{plan_id}")
@limiter.limit(f"{settings.rate_limit_per_minute}/minute")
def get_plan_assignments(
    request: Request,
    plan_id: str = Path(..., description="Plan ID"),
    current_user = Depends(get_current_user)
):
    """
    Get all slot assignments for a plan.
    Returns unique sales_person_name (slots) from generated_routes and their current assignments.
    """
    if not check_permission(current_user, "plan.view_assignments"):
        raise HTTPException(403, "Permission denied. Required: plan.view_assignments")
    
    # Validate plan_id
    plan_id = validate_plan_id(plan_id)
    try:
        logger.info(f"Getting plan assignments for plan {plan_id} (user: {current_user.login_code})")

        # 1. Validasi plan exists
        plan_res = supabase.table("route_plans").select("id, depo_id").eq("id", plan_id).execute()
        if not plan_res.data:
            raise HTTPException(404, f"Plan {plan_id} tidak ditemukan")

        # 2. Ambil semua unique sales_person_name (slots) dari generated_routes
        routes_res = supabase.table("generated_routes").select(
            "sales_person_name"
        ).eq("plan_id", plan_id).execute()

        if not routes_res.data:
            return {
                "status": "success",
                "plan_id": plan_id,
                "slots": []
            }

        # Get unique slots
        unique_slots = list(set([r["sales_person_name"] for r in routes_res.data if r.get("sales_person_name")]))
        unique_slots.sort()

        # 3. Ambil assignments dari tabel plan_assignments (jika ada)
        # Handle case where table might not exist yet
        assignment_map = {}
        try:
            assignments_res = supabase.table("plan_assignments").select(
                "slot_code, slot_id, nik, salesman_name"
            ).eq("plan_id", plan_id).execute()

            # Buat mapping slot_code -> assignment
            if assignments_res.data:
                for assignment in assignments_res.data:
                    assignment_map[assignment["slot_code"]] = {
                        "slot_id": assignment.get("slot_id"),
                        "nik": assignment.get("nik"),
                        "salesman_name": assignment.get("salesman_name")
                    }
        except Exception as e:
            # Table might not exist yet - that's OK, just return empty assignments
            logger.warning(f"plan_assignments table might not exist yet: {e}")
            assignment_map = {}

        # 4. Build response dengan assignment info
        slots = []
        for slot_code in unique_slots:
            assignment = assignment_map.get(slot_code, {})
            slots.append({
                "slot_code": slot_code,
                "slot_id": assignment.get("slot_id"),
                "nik": assignment.get("nik"),
                "salesman_name": assignment.get("salesman_name"),
                "is_assigned": assignment.get("slot_id") is not None
            })

        return {
            "status": "success",
            "plan_id": plan_id,
            "slots": slots
        }

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to get plan assignments: {e}", exc_info=True)
        raise safe_error_response("Gagal mengambil data assignment", 500, str(e))


@router.get("/slot-info")
def get_slot_info(
    request: Request,
    div_sls: Optional[str] = None,
    depo_id: Optional[str] = None,
    current_user = Depends(get_current_user)
):
    """
    Get slot information per div_sls for auto-populate info.
    Returns count of active slots per div_sls.
    Requires plan.view permission.
    """
    if not check_permission(current_user, "plan.view"):
        raise HTTPException(403, "Permission denied. Required: plan.view")
    try:
        logger.info(f"Getting slot info for div_sls={div_sls}, depo_id={depo_id} (user: {current_user.login_code})")

        # Build query
        query = supabase.table("master_slots").select("div_sls, slot_id, job_title", count="exact").eq("is_active", True)

        # Apply filters
        if div_sls:
            query = query.eq("div_sls", div_sls)
        if depo_id:
            query = query.eq("depo_id", depo_id)

        # Execute query
        slots_res = query.execute()

        if not slots_res.data:
            return {
                "status": "success",
                "div_sls": div_sls,
                "depo_id": depo_id,
                "total_slots": 0,
                "slots_by_div": {}
            }

        # Count slots by div_sls
        slots_by_div = {}
        for slot in slots_res.data:
            div = slot.get("div_sls") or "UNKNOWN"
            if div not in slots_by_div:
                slots_by_div[div] = {
                    "count": 0,
                    "slots": []
                }
            slots_by_div[div]["count"] += 1
            slots_by_div[div]["slots"].append({
                "slot_id": slot.get("slot_id"),
                "job_title": slot.get("job_title")
            })

        return {
            "status": "success",
            "div_sls": div_sls,
            "depo_id": depo_id,
            "total_slots": len(slots_res.data),
            "slots_by_div": slots_by_div
        }

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to get slot info: {e}", exc_info=True)
        raise safe_error_response("Gagal mengambil info slot", 500, str(e))


@router.post("/assign-salesman")
@limiter.limit(f"{settings.rate_limit_per_minute}/minute")
def assign_salesman(
    request: Request,
    payload: AssignSalesmanRequest,
    current_user = Depends(get_current_user)
):
    """
    Assign slots to routing plan.
    Saves mapping to plan_assignments table (does not modify generated_routes).
    Uses slot_id from master_slots instead of salesman_login.
    """
    if not check_permission(current_user, "plan.assign_salesman"):
        raise HTTPException(403, "Permission denied. Required: plan.assign_salesman")
    try:
        logger.info(f"Assigning slots for plan {payload.plan_id} (user: {current_user.login_code})")

        # 1. Validasi plan exists
        plan_res = supabase.table("route_plans").select("id").eq("id", payload.plan_id).execute()
        if not plan_res.data:
            raise HTTPException(404, f"Plan {payload.plan_id} tidak ditemukan")

        # 2. Validasi semua slot_code ada di generated_routes
        slot_codes = [a.slot_code for a in payload.assignments]

        # Check if slot_codes exist in generated_routes
        routes_res = supabase.table("generated_routes").select(
            "sales_person_name"
        ).eq("plan_id", payload.plan_id).in_("sales_person_name", slot_codes).execute()

        existing_slots = set([r["sales_person_name"] for r in routes_res.data])
        invalid_slots = [s for s in slot_codes if s not in existing_slots]
        if invalid_slots:
            raise HTTPException(400, f"Slot tidak valid di generated_routes: {', '.join(invalid_slots)}")

        # 3. Validasi semua slot_id ada di master_slots dan is_active = true
        slot_ids = [a.slot_id for a in payload.assignments if a.slot_id]
        if slot_ids:
            unique_slot_ids = list(set(slot_ids))
            logger.info(f"Validating {len(unique_slot_ids)} unique slot_ids: {unique_slot_ids}")

            slots_res = supabase.table("master_slots").select("slot_id, is_active").in_("slot_id", unique_slot_ids).execute()
            existing_slot_ids = set([s["slot_id"] for s in slots_res.data if s.get("is_active")])
            invalid_slot_ids = [s for s in unique_slot_ids if s not in existing_slot_ids]

            if invalid_slot_ids:
                raise HTTPException(400, f"Slot ID tidak valid atau tidak aktif: {', '.join(invalid_slot_ids)}")

        # 4. Get nik and salesman_name from master_assignment and master_employee
        # Build mapping: slot_id -> (nik, salesman_name)
        slot_info_map = {}
        if slot_ids:
            # Get assignments from master_assignment
            assignments_res = supabase.table("master_assignment").select("slot_id, nik").eq("is_active", True).in_("slot_id", unique_slot_ids).execute()

            # Get niks from assignments
            niks = [a["nik"] for a in assignments_res.data if a.get("nik")]

            # Get employee names
            emp_map = {}
            if niks:
                emp_res = supabase.table("master_employee").select("nik, full_name").in_("nik", niks).execute()
                emp_map = {emp["nik"]: emp.get("full_name", "Unknown") for emp in emp_res.data}

            # Build slot_info_map
            for assignment in assignments_res.data:
                slot_id = assignment.get("slot_id")
                nik = assignment.get("nik")
                salesman_name = emp_map.get(nik) if nik else None
                slot_info_map[slot_id] = {
                    "nik": nik,
                    "salesman_name": salesman_name
                }

        # 5. Delete existing assignments untuk plan ini
        try:
            supabase.table("plan_assignments").delete().eq("plan_id", payload.plan_id).execute()
        except Exception as e:
            error_msg = str(e)
            if "relation" in error_msg.lower() and "does not exist" in error_msg.lower():
                raise HTTPException(500, "Tabel plan_assignments belum dibuat. Silakan jalankan script SQL migrations/009_refactor_plan_assignments.sql terlebih dahulu.")
            logger.warning(f"Could not delete from plan_assignments: {e}")

        # 6. Insert new assignments
        assignment_records = []
        for assignment in payload.assignments:
            slot_info = slot_info_map.get(assignment.slot_id, {}) if assignment.slot_id else {}

            assignment_records.append({
                "plan_id": payload.plan_id,
                "slot_code": assignment.slot_code,  # Kode acak dari generated_routes
                "slot_id": assignment.slot_id,  # Slot ID dari master_slots
                "nik": assignment.nik if assignment.nik else slot_info.get("nik"),  # NIK dari master_assignment atau dari input
                "salesman_name": assignment.salesman_name if assignment.salesman_name else slot_info.get("salesman_name")  # Nama dari master_employee atau dari input
            })

        if assignment_records:
            # Batch insert
            batch_size = 100
            for i in range(0, len(assignment_records), batch_size):
                try:
                    supabase.table("plan_assignments").insert(assignment_records[i:i+batch_size]).execute()
                except Exception as e:
                    error_msg = str(e)
                    if "relation" in error_msg.lower() and "does not exist" in error_msg.lower():
                        raise HTTPException(500, "Tabel plan_assignments belum dibuat. Silakan jalankan script SQL create_plan_assignments_table.sql terlebih dahulu.")
                    raise

        logger.info(f"Successfully assigned {len(assignment_records)} slots for plan {payload.plan_id}")

        return {
            "status": "success",
            "plan_id": payload.plan_id,
            "assignments_saved": len(assignment_records),
            "message": f"Berhasil menyimpan {len(assignment_records)} assignment"
        }

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to assign slots: {e}", exc_info=True)
        raise safe_error_response("Gagal menyimpan assignment", 500, str(e))
