"""
Plan Adjustment Service
Handles plan adjustments: save batch adjustments and adjust single store
"""
from __future__ import annotations

from typing import Any, Dict, List, Tuple

from fastapi import HTTPException
from supabase import Client

from app.core.logger import logger
from app.models.routing import BatchSaveRequest, AdjustRequest, AdjustmentItem
from app.services.plan.common import safe_error


def _get_store_id_from_customer_code(supabase: Client, customer_code: str) -> str:
    """
    Get store_id (UUID) from customer_code.
    Raises HTTPException if not found.
    """
    try:
        store_res = supabase.table("master_stores").select("id").eq("customer_code", customer_code).limit(1).execute()
        if not store_res.data:
            raise HTTPException(404, f"Store dengan customer_code '{customer_code}' tidak ditemukan")
        return str(store_res.data[0]["id"])
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to get store_id for customer_code {customer_code}: {e}", exc_info=True)
        raise HTTPException(500, f"Gagal mencari store: {str(e)}")


def _validate_plan_exists(supabase: Client, plan_id: str) -> None:
    """
    Validate that plan exists.
    Raises HTTPException if not found.
    """
    try:
        plan_res = supabase.table("route_plans").select("id, status").eq("id", plan_id).limit(1).execute()
        if not plan_res.data:
            raise HTTPException(404, f"Plan dengan ID '{plan_id}' tidak ditemukan")
        
        plan_status = plan_res.data[0].get("status")
        if plan_status == "submitted":
            raise HTTPException(400, "Plan sudah di-submit, tidak bisa di-edit. Buat plan baru untuk perubahan.")
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to validate plan {plan_id}: {e}", exc_info=True)
        raise HTTPException(500, f"Gagal validasi plan: {str(e)}")


def _convert_pekan_to_visit_flags(target_pekan: str) -> Tuple[bool, bool]:
    """
    Convert target_pekan string to visit_ganjil and visit_genap flags.
    
    Args:
        target_pekan: "ganjil", "genap", atau "weekly"
        
    Returns:
        Tuple of (visit_ganjil, visit_genap)
    """
    target_pekan_lower = str(target_pekan or "").strip().lower()
    
    if target_pekan_lower == "ganjil":
        return (True, False)
    elif target_pekan_lower == "genap":
        return (False, True)
    elif target_pekan_lower == "weekly":
        return (True, True)
    else:
        # Default: weekly (both)
        logger.warning(f"Unknown target_pekan '{target_pekan}', defaulting to weekly")
        return (True, True)


def save_adjustments_service(supabase: Client, payload: BatchSaveRequest) -> Dict[str, Any]:
    """
    Save batch adjustments to generated_routes table.
    Updates: sales_person_name, day_of_week, visit_ganjil, visit_genap
    
    Args:
        supabase: Supabase client
        payload: BatchSaveRequest with plan_id and list of adjustments
        
    Returns:
        Dict with status and message
    """
    try:
        # Validate plan exists and not submitted
        _validate_plan_exists(supabase, payload.plan_id)
        
        # Get store_id mapping for all customer_codes
        customer_codes = [adj.customer_code for adj in payload.adjustments]
        store_mapping: Dict[str, str] = {}
        
        # Batch fetch store_ids
        stores_res = supabase.table("master_stores").select("id, customer_code").in_("customer_code", customer_codes).execute()
        if stores_res.data:
            for store in stores_res.data:
                customer_code = str(store.get("customer_code", "")).strip()
                store_id = str(store.get("id", ""))
                if customer_code and store_id:
                    store_mapping[customer_code] = store_id
        
        # Check for missing stores
        missing_codes = [code for code in customer_codes if code not in store_mapping]
        if missing_codes:
            raise HTTPException(404, f"Store tidak ditemukan untuk customer_code: {', '.join(missing_codes[:5])}")
        
        # Update generated_routes in batch
        updated_count = 0
        failed_count = 0
        created_count = 0
        
        for adj in payload.adjustments:
            try:
                store_id = store_mapping[adj.customer_code]
                
                # Strategy: 
                # 1. Hapus semua record lama untuk store ini di plan ini
                # 2. Buat record baru dengan data yang di-adjust
                # Ini memastikan tidak ada duplikasi dan data konsisten
                
                # Delete all existing records for this store in this plan
                delete_res = supabase.table("generated_routes").delete().eq(
                    "plan_id", payload.plan_id
                ).eq("store_id", store_id).execute()
                
                # Get store details for new record
                store_res = supabase.table("master_stores").select(
                    "id, customer_code, latitude, longitude"
                ).eq("id", store_id).limit(1).execute()
                
                if not store_res.data:
                    logger.warning(f"Store {adj.customer_code} not found in master_stores")
                    failed_count += 1
                    continue
                
                # Create new record with adjusted data
                new_record = {
                    "plan_id": payload.plan_id,
                    "store_id": store_id,
                    "sales_person_name": adj.sales_name,
                    "day_of_week": adj.day,
                    "visit_ganjil": adj.visit_ganjil,
                    "visit_genap": adj.visit_genap,
                    "visit_order": 0,  # Reset order, will be recalculated if needed
                    "visit_cycle": "M1"  # Default cycle
                }
                
                insert_res = supabase.table("generated_routes").insert(new_record).execute()
                
                if insert_res.data:
                    created_count += 1
                    updated_count += 1
                else:
                    failed_count += 1
                    
            except Exception as e:
                logger.error(f"Failed to update adjustment for {adj.customer_code}: {e}", exc_info=True)
                failed_count += 1
        
        message = f"Berhasil update {updated_count} adjustment(s)"
        if created_count > 0:
            message += f" ({created_count} created)"
        if failed_count > 0:
            message += f", {failed_count} gagal"
        
        return {
            "status": "success",
            "message": message,
            "updated": updated_count,
            "created": created_count,
            "failed": failed_count
        }
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"save_adjustments_service failed: {e}", exc_info=True)
        raise safe_error("Gagal menyimpan adjustments", details=str(e))


def adjust_store_service(supabase: Client, payload: AdjustRequest) -> Dict[str, Any]:
    """
    Adjust single store assignment (move to different sales/day/pekan).
    Updates: sales_person_name, day_of_week, visit_ganjil, visit_genap
    
    Args:
        supabase: Supabase client
        payload: AdjustRequest with plan_id, customer_code, and target values
        
    Returns:
        Dict with status and message
    """
    try:
        # Validate plan exists and not submitted
        _validate_plan_exists(supabase, payload.plan_id)
        
        # Get store_id from customer_code
        store_id = _get_store_id_from_customer_code(supabase, payload.customer_code)
        
        # Convert target_pekan to visit flags
        visit_ganjil, visit_genap = _convert_pekan_to_visit_flags(payload.target_pekan)
        
        # Strategy: Hapus semua record lama untuk store ini di plan ini, lalu buat record baru
        # Ini memastikan tidak ada duplikasi dan data konsisten dengan save_adjustments
        
        # Delete all existing records for this store in this plan
        delete_res = supabase.table("generated_routes").delete().eq(
            "plan_id", payload.plan_id
        ).eq("store_id", store_id).execute()
        
        deleted_count = len(delete_res.data) if delete_res.data else 0
        
        # Create new record with adjusted data
        new_record = {
            "plan_id": payload.plan_id,
            "store_id": store_id,
            "sales_person_name": payload.target_sales_name,
            "day_of_week": payload.target_day,
            "visit_ganjil": visit_ganjil,
            "visit_genap": visit_genap,
            "visit_order": 0,  # Reset order, will be recalculated if needed
            "visit_cycle": "M1"  # Default cycle
        }
        
        insert_res = supabase.table("generated_routes").insert(new_record).execute()
        
        if not insert_res.data:
            raise HTTPException(500, "Gagal membuat record baru untuk toko")
        
        action = "created" if deleted_count == 0 else "updated"
        
        return {
            "status": "success",
            "message": f"Toko {payload.customer_code} berhasil dipindah ke {payload.target_sales_name} - {payload.target_day}",
            "action": action,
            "deleted_count": deleted_count
        }
            
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"adjust_store_service failed: {e}", exc_info=True)
        raise safe_error("Gagal memindahkan toko", details=str(e))

