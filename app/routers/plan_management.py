"""
Plan Management Router (Thin)
----------------------------
Keep routers thin: permission checks + rate limits + concurrency guard,
then delegate business logic to `app/services/plan/*`.
"""

from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Request, Path
from pydantic import BaseModel

from app.core.rate_limit import limiter
from app.core.logger import logger
from app.auth import check_permission, get_current_user
from app.models.enums import EngineVersion

# Constants untuk engine version management
DEFAULT_ENGINE_VERSION_FLAG_NAME = "default_engine_version"
from app.core.concurrency import heavy_job_guard
from app.core.config import settings
from app.core.supabase_singleton import get_supabase, reset_supabase_client
from app.core.path_validators import validate_plan_id, validate_job_id
from app.models.routing import PlanRequest, BatchSaveRequest, AdjustRequest, AddStoreRequest, RemoveStoreRequest, SwapStoresRequest, CloneStoreRequest
from app.services.plan.actions import delete_plan_service, submit_plan_service
from app.services.plan.create import create_plan_service, get_default_engine_version, set_default_engine_version
from app.services.plan.optimize import reoptimize_plan_visit_order
from app.services.plan.read import fetch_plan_data_rows, fetch_plans_list
from app.services.plan.progress import get_progress, clear_progress
from app.services.plan.call_plan import populate_call_plan, get_call_plan_data
from app.services.plan.adjust import save_adjustments_service, adjust_store_service, add_store_to_plan_service, remove_store_from_plan_service, swap_stores_service, clone_store_service


router = APIRouter(prefix="/api", tags=["Plan Management"])


@router.post("/create-plan")
@limiter.limit(f"{settings.rate_limit_per_minute}/minute")
def create_plan(request: Request, payload: PlanRequest, current_user=Depends(get_current_user)):
    if not (check_permission(current_user, "plan.create") or check_permission(current_user, "create")):
        raise HTTPException(403, "Permission denied. Required: plan.create")
    with heavy_job_guard("create-plan"):
        return create_plan_service(get_supabase(), payload, current_user)


def _is_connection_error(e: Exception) -> bool:
    s = str(e).lower()
    return (
        "connection" in s or "reset" in s or "timeout" in s or "refused" in s
        or "10054" in s or "forcibly closed" in s or "connecterror" in s
    )


@router.get("/plans")
@limiter.limit(f"{settings.rate_limit_per_minute}/minute")
def get_plans(request: Request, depo_id: Optional[str] = None, current_user=Depends(get_current_user)):
    if not (check_permission(current_user, "plan.view") or check_permission(current_user, "view")):
        raise HTTPException(403, "Permission denied. Required: plan.view")
    last_error = None
    for attempt in range(2):
        try:
            plans = fetch_plans_list(get_supabase(), depo_id)
            return {"status": "success", "plans": plans}
        except HTTPException:
            raise
        except Exception as e:
            last_error = e
            if attempt == 0 and _is_connection_error(e):
                logger.warning(f"get_plans connection error, resetting client and retrying: {e}")
                reset_supabase_client()
                continue
            break
    logger.error(f"get_plans failed: {last_error}", exc_info=True)
    detail = "Koneksi database terputus atau timeout. Silakan coba lagi." if last_error and _is_connection_error(last_error) else "Gagal memuat daftar plan."
    if not settings.is_production and last_error:
        detail = f"{detail} ({str(last_error)})"
    raise HTTPException(status_code=500, detail=detail)


@router.get("/get-plan-data/{plan_id}")
@limiter.limit(f"{settings.rate_limit_per_minute}/minute")
def get_plan_data(request: Request, plan_id: str = Path(..., description="Plan ID"), current_user=Depends(get_current_user)):
    if not (check_permission(current_user, "plan.view") or check_permission(current_user, "view")):
        raise HTTPException(403, "Permission denied. Required: plan.view")
    plan_id = validate_plan_id(plan_id)
    data = fetch_plan_data_rows(get_supabase(), plan_id)
    return {"status": "success", "data": data}


@router.post("/submit-plan/{plan_id}")
@limiter.limit(f"{settings.rate_limit_per_minute}/minute")
def submit_plan(request: Request, plan_id: str = Path(..., description="Plan ID"), current_user=Depends(get_current_user)):
    if not (check_permission(current_user, "plan.submit") or check_permission(current_user, "submit")):
        raise HTTPException(403, "Permission denied. Required: plan.submit")
    plan_id = validate_plan_id(plan_id)
    return submit_plan_service(get_supabase(), plan_id)


@router.delete("/delete-plan/{plan_id}")
@limiter.limit(f"{settings.rate_limit_per_minute}/minute")
def delete_plan(request: Request, plan_id: str = Path(..., description="Plan ID"), current_user=Depends(get_current_user)):
    if not (check_permission(current_user, "plan.delete") or check_permission(current_user, "delete")):
        raise HTTPException(403, "Permission denied. Required: plan.delete")
    plan_id = validate_plan_id(plan_id)
    return delete_plan_service(get_supabase(), plan_id)


@router.post("/reoptimize-plan/{plan_id}")
@limiter.limit(f"{settings.rate_limit_per_minute}/minute")
def reoptimize_plan(request: Request, plan_id: str = Path(..., description="Plan ID"), current_user=Depends(get_current_user)):
    """
    Reoptimize visit order for an existing plan.
    Requires plan.reoptimize permission.
    """
    if not check_permission(current_user, "plan.reoptimize"):
        raise HTTPException(403, "Permission denied. Required: plan.reoptimize")
    plan_id = validate_plan_id(plan_id)
    with heavy_job_guard("reoptimize-plan"):
        # Get job_id from query parameter if provided
        job_id = request.query_params.get("job_id") or f"reoptimize-{plan_id}"
        result = reoptimize_plan_visit_order(get_supabase(), plan_id, job_id)
        result["job_id"] = job_id
        return result


@router.get("/progress/{job_id}")
@limiter.limit("300/minute")  # Higher limit untuk progress polling (5 requests/second)
def get_progress_status(request: Request, job_id: str = Path(..., description="Job ID"), current_user=Depends(get_current_user)):
    """
    Get progress status for a long-running job.
    Available to all authenticated users.
    Higher rate limit karena digunakan untuk polling progress (ringan, tidak membebani server).
    """
    job_id = validate_job_id(job_id)
    progress = get_progress(job_id)
    if not progress:
        return {"status": "not_found", "message": "Progress not found or expired"}
    return {"status": "success", "progress": progress}


@router.delete("/progress/{job_id}")
@limiter.limit(f"{settings.rate_limit_per_minute}/minute")
def clear_progress_status(request: Request, job_id: str = Path(..., description="Job ID"), current_user=Depends(get_current_user)):
    """
    Clear progress status for a completed job.
    Available to all authenticated users.
    """
    job_id = validate_job_id(job_id)
    clear_progress(job_id)
    return {"status": "success", "message": "Progress cleared"}


@router.post("/finalize-routes/{plan_id}")
@limiter.limit(f"{settings.rate_limit_per_minute}/minute")
def finalize_routes_legacy(request: Request, plan_id: str = Path(..., description="Plan ID"), current_user=Depends(get_current_user)):
    """
    Legacy alias for post-plan optimization.
    Canonical endpoint: POST /api/reoptimize-plan/{plan_id}
    """
    plan_id = validate_plan_id(plan_id)
    return reoptimize_plan(request=request, plan_id=plan_id, current_user=current_user)


class SetEngineVersionRequest(BaseModel):
    engine_version: str


@router.get("/engine-version")
@limiter.limit(f"{settings.rate_limit_per_minute}/minute")
def get_engine_version(request: Request, current_user=Depends(get_current_user)):
    """
    Get current default engine version.
    Available to all authenticated users (for UI display).
    """
    try:
        default_version = get_default_engine_version(get_supabase())
        # Check if user can override - menggunakan check_permission() yang selalu cek dari database
        # check_permission() akan return True jika:
        # 1. User punya wildcard "*" (ADMIN_HQ dengan permission all)
        # 2. User punya permission spesifik "admin.set_engine_version"
        can_override = check_permission(current_user, "admin.set_engine_version")
        
        return {
            "status": "success",
            "default_engine_version": default_version,
            "can_override": can_override,
        }
    except Exception as e:
        raise HTTPException(500, f"Failed to get engine version: {str(e)}")


@router.post("/engine-version")
@limiter.limit(f"{settings.rate_limit_per_minute}/minute")
def set_engine_version(request: Request, payload: SetEngineVersionRequest, current_user=Depends(get_current_user)):
    """
    Set default engine version for all users.
    Requires admin.set_engine_version permission (ADMIN_HQ only).
    """
    if not check_permission(current_user, "admin.set_engine_version"):
        raise HTTPException(403, "Permission denied. Required: admin.set_engine_version")
    
    engine_version = str(payload.engine_version or EngineVersion.CURRENT.value).strip().upper()
    if not EngineVersion.is_valid(engine_version):
        valid_values = ", ".join(EngineVersion.get_all_values())
        raise HTTPException(400, f"engine_version must be one of: {valid_values}")
    
    if engine_version == EngineVersion.NEXT.value:
        raise HTTPException(400, "Engine NEXT has been removed. Only CURRENT is supported.")
    try:
        success = set_default_engine_version(get_supabase(), engine_version)
        if success:
            return {
                "status": "success",
                "message": f"Default engine version set to {engine_version}",
                "default_engine_version": engine_version,
            }
        else:
            raise HTTPException(500, "Failed to set default engine version")
    except ValueError as e:
        raise HTTPException(400, str(e))
    except Exception as e:
        raise HTTPException(500, f"Failed to set engine version: {str(e)}")


@router.post("/populate-call-plan/{plan_id}")
@limiter.limit(f"{settings.rate_limit_per_minute}/minute")
def populate_call_plan_endpoint(request: Request, plan_id: str = Path(..., description="Plan ID"), current_user=Depends(get_current_user)):
    """
    Populate call_plan table dengan data assignment route plans untuk export.
    Requires plan.view permission.
    """
    if not (check_permission(current_user, "plan.view") or check_permission(current_user, "view")):
        raise HTTPException(403, "Permission denied. Required: plan.view")
    plan_id = validate_plan_id(plan_id)
    try:
        result = populate_call_plan(get_supabase(), plan_id)
        return result
    except ValueError as e:
        raise HTTPException(400, str(e))
    except Exception as e:
        raise HTTPException(500, f"Failed to populate call_plan: {str(e)}")


@router.get("/call-plan/{plan_id}")
@limiter.limit(f"{settings.rate_limit_per_minute}/minute")
def get_call_plan_endpoint(request: Request, plan_id: str = Path(..., description="Plan ID"), current_user=Depends(get_current_user)):
    """
    Get call_plan data untuk export ke Excel.
    Requires plan.view permission.
    """
    if not (check_permission(current_user, "plan.view") or check_permission(current_user, "view")):
        raise HTTPException(403, "Permission denied. Required: plan.view")
    plan_id = validate_plan_id(plan_id)
    try:
        data = get_call_plan_data(get_supabase(), plan_id)
        return {
            "status": "success",
            "data": data,
            "count": len(data)
        }
    except ValueError as e:
        raise HTTPException(400, str(e))
    except Exception as e:
        raise HTTPException(500, f"Failed to get call_plan data: {str(e)}")


@router.post("/save-adjustments")
@limiter.limit(f"{settings.rate_limit_per_minute}/minute")
def save_adjustments(request: Request, payload: BatchSaveRequest, current_user=Depends(get_current_user)):
    """
    Save batch adjustments to generated_routes.
    Updates: sales_person_name, day_of_week, visit_ganjil, visit_genap
    Requires plan.edit permission.
    """
    if not (check_permission(current_user, "plan.edit") or check_permission(current_user, "edit")):
        raise HTTPException(403, "Permission denied. Required: plan.edit")
    
    plan_id = validate_plan_id(payload.plan_id)
    
    try:
        result = save_adjustments_service(get_supabase(), payload)
        return result
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"save_adjustments endpoint failed: {e}", exc_info=True)
        raise HTTPException(500, f"Failed to save adjustments: {str(e)}")


@router.post("/adjust-store")
@limiter.limit(f"{settings.rate_limit_per_minute}/minute")
def adjust_store(request: Request, payload: AdjustRequest, current_user=Depends(get_current_user)):
    """
    Adjust single store assignment (move to different sales/day/pekan).
    Updates: sales_person_name, day_of_week, visit_ganjil, visit_genap
    Requires plan.edit permission.
    """
    try:
        if not (check_permission(current_user, "plan.edit") or check_permission(current_user, "edit")):
            raise HTTPException(403, "Permission denied. Required: plan.edit")
        
        plan_id = validate_plan_id(payload.plan_id)
        
        logger.info(f"[ADJUST] Adjusting store {payload.customer_code} in plan {plan_id} to {payload.target_sales_name} - {payload.target_day} ({payload.target_pekan})")
        
        result = adjust_store_service(get_supabase(), payload)
        
        logger.info(f"[ADJUST] Successfully adjusted store {payload.customer_code}: {result.get('message', 'OK')}")
        return result
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"[ADJUST] adjust_store endpoint failed for store {payload.customer_code} in plan {payload.plan_id}: {e}", exc_info=True)
        raise HTTPException(500, f"Gagal memindahkan toko: {str(e)}")


@router.post("/add-store")
@limiter.limit(f"{settings.rate_limit_per_minute}/minute")
def add_store(request: Request, payload: AddStoreRequest, current_user=Depends(get_current_user)):
    """
    Add store to plan.
    Does NOT require valid coordinates - allows invalid coordinates to accommodate
    stores that were not assigned during generation.
    Requires plan.edit permission.
    """
    if not (check_permission(current_user, "plan.edit") or check_permission(current_user, "edit")):
        raise HTTPException(403, "Permission denied. Required: plan.edit")
    
    plan_id = validate_plan_id(payload.plan_id)
    
    try:
        result = add_store_to_plan_service(get_supabase(), payload)
        return result
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"add_store endpoint failed: {e}", exc_info=True)
        raise HTTPException(500, f"Failed to add store: {str(e)}")


@router.post("/remove-store")
@limiter.limit(f"{settings.rate_limit_per_minute}/minute")
def remove_store(request: Request, payload: RemoveStoreRequest, current_user=Depends(get_current_user)):
    """
    Remove store from plan.
    Deletes from generated_routes and updates store_count.
    Requires plan.edit permission.
    """
    try:
        if not (check_permission(current_user, "plan.edit") or check_permission(current_user, "edit")):
            raise HTTPException(403, "Permission denied. Required: plan.edit")
        
        plan_id = validate_plan_id(payload.plan_id)
        
        logger.info(f"[REMOVE] Removing store {payload.customer_code} from plan {plan_id}")
        
        result = remove_store_from_plan_service(get_supabase(), payload)
        
        logger.info(f"[REMOVE] Successfully removed store {payload.customer_code}: {result.get('message', 'OK')}")
        return result
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"[REMOVE] remove_store endpoint failed for store {payload.customer_code} in plan {payload.plan_id}: {e}", exc_info=True)
        raise HTTPException(500, f"Gagal menghapus toko: {str(e)}")


@router.post("/swap-stores")
@limiter.limit(f"{settings.rate_limit_per_minute}/minute")
def swap_stores(request: Request, payload: SwapStoresRequest, current_user=Depends(get_current_user)):
    """
    Swap assignments between two stores.
    Exchanges sales_person_name, day_of_week, visit_ganjil, visit_genap.
    Requires plan.edit permission.
    """
    try:
        if not (check_permission(current_user, "plan.edit") or check_permission(current_user, "edit")):
            raise HTTPException(403, "Permission denied. Required: plan.edit")
        
        plan_id = validate_plan_id(payload.plan_id)
        
        logger.info(f"[SWAP] Swapping stores {payload.customer_code_1} and {payload.customer_code_2} in plan {plan_id}")
        
        result = swap_stores_service(get_supabase(), payload)
        
        logger.info(f"[SWAP] Successfully swapped stores: {result.get('message', 'OK')}")
        return result
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"[SWAP] swap_stores endpoint failed for stores {payload.customer_code_1} and {payload.customer_code_2} in plan {payload.plan_id}: {e}", exc_info=True)
        raise HTTPException(500, f"Gagal menukar assignment toko: {str(e)}")


@router.post("/clone-store")
@limiter.limit(f"{settings.rate_limit_per_minute}/minute")
def clone_store(request: Request, payload: CloneStoreRequest, current_user=Depends(get_current_user)):
    """
    Clone store to new assignment.
    Creates duplicate entry with new sales/day/pekan. Original remains unchanged.
    Requires plan.edit permission.
    """
    try:
        if not (check_permission(current_user, "plan.edit") or check_permission(current_user, "edit")):
            raise HTTPException(403, "Permission denied. Required: plan.edit")
        
        plan_id = validate_plan_id(payload.plan_id)
        
        logger.info(f"[CLONE] Cloning store {payload.customer_code} in plan {plan_id} to {payload.target_sales_name} - {payload.target_day} ({payload.target_pekan})")
        
        result = clone_store_service(get_supabase(), payload)
        
        logger.info(f"[CLONE] Successfully cloned store {payload.customer_code}: {result.get('message', 'OK')}")
        return result
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"[CLONE] clone_store endpoint failed for store {payload.customer_code} in plan {payload.plan_id}: {e}", exc_info=True)
        raise HTTPException(500, f"Gagal clone toko: {str(e)}")


@router.get("/search-stores-not-in-plan")
@limiter.limit(f"{settings.rate_limit_per_minute}/minute")
def search_stores_not_in_plan(
    request: Request,
    plan_id: str,
    depo_id: Optional[str] = None,
    search: Optional[str] = None,
    limit: int = 50,
    current_user=Depends(get_current_user)
):
    """
    Search stores from master_stores that are NOT in the plan.
    Used for "Add Store" feature.
    Does NOT require valid coordinates.
    """
    if not (check_permission(current_user, "plan.edit") or check_permission(current_user, "edit")):
        raise HTTPException(403, "Permission denied. Required: plan.edit")
    
    plan_id = validate_plan_id(plan_id)
    limit = max(1, min(limit, 100))  # Between 1 and 100
    
    try:
        supabase = get_supabase()
        
        # Get plan depo_id if not provided
        if not depo_id:
            plan_res = supabase.table("route_plans").select("depo_id").eq("id", plan_id).limit(1).execute()
            if not plan_res.data:
                raise HTTPException(404, f"Plan {plan_id} tidak ditemukan")
            depo_id = plan_res.data[0].get("depo_id")
        
        # Get stores already in plan
        existing_res = supabase.table("generated_routes").select("store_id").eq("plan_id", plan_id).execute()
        existing_store_ids = [str(s.get("store_id")) for s in (existing_res.data or [])]
        
        # Build query for master_stores
        query = supabase.table("master_stores").select(
            "id, customer_code, customer_name, kecamatan, kelurahan, div_sls, latitude, longitude"
        ).eq("depo_id", depo_id)
        
        # Exclude stores already in plan
        if existing_store_ids:
            query = query.not_.in_("id", existing_store_ids)
        
        # Search filter (by customer_code or customer_name)
        if search and search.strip():
            search_term = search.strip()
            # Use ilike for case-insensitive search
            query = query.or_(f"customer_code.ilike.%{search_term}%,customer_name.ilike.%{search_term}%")
        
        # Limit and order
        stores_res = query.order("customer_code").limit(limit).execute()
        
        stores = []
        for store in (stores_res.data or []):
            stores.append({
                "id": store.get("id"),
                "customer_code": store.get("customer_code"),
                "customer_name": store.get("customer_name"),
                "kecamatan": store.get("kecamatan"),
                "kelurahan": store.get("kelurahan"),
                "div_sls": store.get("div_sls"),
                "latitude": store.get("latitude"),
                "longitude": store.get("longitude"),
                "has_invalid_coords": (
                    not store.get("latitude") or not store.get("longitude") or
                    store.get("latitude") == 0 or store.get("longitude") == 0
                )
            })
        
        return {
            "status": "success",
            "stores": stores,
            "count": len(stores)
        }
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"search_stores_not_in_plan failed: {e}", exc_info=True)
        raise HTTPException(500, f"Failed to search stores: {str(e)}")


