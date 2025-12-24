"""
Plan Adjustment Service
Handles plan adjustments: save batch adjustments and adjust single store
"""
from __future__ import annotations

from typing import Any, Dict, List, Tuple

from fastapi import HTTPException
from supabase import Client

from app.core.logger import logger
from app.models.routing import BatchSaveRequest, AdjustRequest, AdjustmentItem, AddStoreRequest, RemoveStoreRequest, SwapStoresRequest, CloneStoreRequest
from app.services.plan.common import safe_error
from app.services.plan.persist import update_plan_store_count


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


def add_store_to_plan_service(supabase: Client, payload: AddStoreRequest) -> Dict[str, Any]:
    """
    Add store to plan.
    IMPORTANT: Does NOT require valid coordinates - allows invalid coordinates
    to accommodate stores that were not assigned during generation.
    
    Args:
        supabase: Supabase client
        payload: AddStoreRequest with plan_id, customer_code, and target values
        
    Returns:
        Dict with status, message, and optional warning
    """
    try:
        # 1. Validate plan exists and not submitted
        _validate_plan_exists(supabase, payload.plan_id)
        
        # 2. Get store_id from customer_code
        store_id = _get_store_id_from_customer_code(supabase, payload.customer_code)
        
        # 3. Check if store already in plan
        existing_res = supabase.table("generated_routes").select("id").eq(
            "plan_id", payload.plan_id
        ).eq("store_id", store_id).execute()
        
        if existing_res.data:
            raise HTTPException(400, f"Toko {payload.customer_code} sudah ada di plan")
        
        # 4. Get store details (tidak validasi koordinat!)
        store_res = supabase.table("master_stores").select(
            "id, customer_code, customer_name, latitude, longitude, depo_id"
        ).eq("id", store_id).limit(1).execute()
        
        if not store_res.data:
            raise HTTPException(404, f"Toko {payload.customer_code} tidak ditemukan di master_stores")
        
        store = store_res.data[0]
        
        # 5. Validate depo_id match
        plan_res = supabase.table("route_plans").select("depo_id").eq("id", payload.plan_id).limit(1).execute()
        if not plan_res.data:
            raise HTTPException(404, f"Plan {payload.plan_id} tidak ditemukan")
        
        plan_depo_id = plan_res.data[0].get("depo_id")
        store_depo_id = store.get("depo_id")
        
        if plan_depo_id != store_depo_id:
            raise HTTPException(400, f"Toko {payload.customer_code} tidak berada di depo yang sama dengan plan")
        
        # 6. Check coordinates (untuk warning, bukan error)
        lat = store.get("latitude")
        lon = store.get("longitude")
        # Check for invalid coordinates (None, 0, NaN, or inf)
        try:
            lat_float = float(lat) if lat is not None else None
            lon_float = float(lon) if lon is not None else None
            has_invalid_coords = (
                lat_float is None or lon_float is None or
                lat_float == 0 or lon_float == 0 or
                math.isnan(lat_float) or math.isnan(lon_float) or
                math.isinf(lat_float) or math.isinf(lon_float)
            )
        except (ValueError, TypeError):
            has_invalid_coords = True
        
        # 7. Convert pekan to flags
        visit_ganjil, visit_genap = _convert_pekan_to_visit_flags(payload.target_pekan)
        
        # 8. Insert to generated_routes (tetap bisa meski koordinat invalid)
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
            raise HTTPException(500, "Gagal menambahkan toko ke plan")
        
        # 9. Update store_count
        count_res = supabase.table("generated_routes").select(
            "id", count="exact"
        ).eq("plan_id", payload.plan_id).execute()
        
        new_count = count_res.count or 0
        update_plan_store_count(supabase, payload.plan_id, new_count)
        
        # 10. Return result with warning if needed
        result: Dict[str, Any] = {
            "status": "success",
            "message": f"Toko {payload.customer_code} berhasil ditambahkan ke plan",
            "store_code": payload.customer_code,
            "store_name": store.get("customer_name", "")
        }
        
        if has_invalid_coords:
            result["warning"] = "Koordinat toko invalid (null atau 0,0). Perbaiki koordinat di master_stores agar toko muncul di peta."
            logger.warning(f"Store {payload.customer_code} added with invalid coordinates")
        
        return result
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"add_store_to_plan_service failed: {e}", exc_info=True)
        raise safe_error("Gagal menambahkan toko ke plan", details=str(e))


def remove_store_from_plan_service(supabase: Client, payload: RemoveStoreRequest) -> Dict[str, Any]:
    """
    Remove store from plan.
    Deletes from generated_routes and updates store_count.
    
    Args:
        supabase: Supabase client
        payload: RemoveStoreRequest with plan_id and customer_code
        
    Returns:
        Dict with status and message
    """
    try:
        # 1. Validate plan exists and not submitted
        _validate_plan_exists(supabase, payload.plan_id)
        
        # 2. Get store_id from customer_code
        store_id = _get_store_id_from_customer_code(supabase, payload.customer_code)
        
        # 3. Check if store exists in plan
        existing_res = supabase.table("generated_routes").select("id").eq(
            "plan_id", payload.plan_id
        ).eq("store_id", store_id).execute()
        
        if not existing_res.data:
            raise HTTPException(404, f"Toko {payload.customer_code} tidak ditemukan di plan")
        
        # 4. Delete from generated_routes
        delete_res = supabase.table("generated_routes").delete().eq(
            "plan_id", payload.plan_id
        ).eq("store_id", store_id).execute()
        
        deleted_count = len(delete_res.data) if delete_res.data else 0
        
        if deleted_count == 0:
            raise HTTPException(500, "Gagal menghapus toko dari plan")
        
        # 5. Update store_count
        count_res = supabase.table("generated_routes").select(
            "id", count="exact"
        ).eq("plan_id", payload.plan_id).execute()
        
        new_count = count_res.count or 0
        update_plan_store_count(supabase, payload.plan_id, new_count)
        
        return {
            "status": "success",
            "message": f"Toko {payload.customer_code} berhasil dihapus dari plan",
            "store_code": payload.customer_code,
            "deleted_count": deleted_count,
            "new_store_count": new_count
        }
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"remove_store_from_plan_service failed: {e}", exc_info=True)
        raise safe_error("Gagal menghapus toko dari plan", details=str(e))


def swap_stores_service(supabase: Client, payload: SwapStoresRequest) -> Dict[str, Any]:
    """
    Swap assignments between two stores.
    Exchanges sales_person_name, day_of_week, visit_ganjil, visit_genap between two stores.
    
    Args:
        supabase: Supabase client
        payload: SwapStoresRequest with plan_id and two customer_codes
        
    Returns:
        Dict with status and message
    """
    try:
        # 1. Validate plan exists and not submitted
        _validate_plan_exists(supabase, payload.plan_id)
        
        # 2. Get store_ids
        store_id_1 = _get_store_id_from_customer_code(supabase, payload.customer_code_1)
        store_id_2 = _get_store_id_from_customer_code(supabase, payload.customer_code_2)
        
        if store_id_1 == store_id_2:
            raise HTTPException(400, "Tidak bisa menukar toko dengan dirinya sendiri")
        
        # 3. Get current assignments for both stores
        route_1_res = supabase.table("generated_routes").select(
            "sales_person_name, day_of_week, visit_ganjil, visit_genap"
        ).eq("plan_id", payload.plan_id).eq("store_id", store_id_1).limit(1).execute()
        
        route_2_res = supabase.table("generated_routes").select(
            "sales_person_name, day_of_week, visit_ganjil, visit_genap"
        ).eq("plan_id", payload.plan_id).eq("store_id", store_id_2).limit(1).execute()
        
        if not route_1_res.data:
            raise HTTPException(404, f"Toko {payload.customer_code_1} tidak ditemukan di plan")
        if not route_2_res.data:
            raise HTTPException(404, f"Toko {payload.customer_code_2} tidak ditemukan di plan")
        
        route_1 = route_1_res.data[0]
        route_2 = route_2_res.data[0]
        
        # 4. Store original records for potential rollback
        # Get full original records (including visit_order and visit_cycle) for rollback if needed
        original_record_1 = {
            "plan_id": payload.plan_id,
            "store_id": store_id_1,
            "sales_person_name": route_1["sales_person_name"],
            "day_of_week": route_1["day_of_week"],
            "visit_ganjil": route_1["visit_ganjil"],
            "visit_genap": route_1["visit_genap"],
            "visit_order": 0,  # Will be reset anyway
            "visit_cycle": "M1"
        }
        
        original_record_2 = {
            "plan_id": payload.plan_id,
            "store_id": store_id_2,
            "sales_person_name": route_2["sales_person_name"],
            "day_of_week": route_2["day_of_week"],
            "visit_ganjil": route_2["visit_ganjil"],
            "visit_genap": route_2["visit_genap"],
            "visit_order": 0,  # Will be reset anyway
            "visit_cycle": "M1"
        }
        
        # 5. Get store details for new records
        store_1_res = supabase.table("master_stores").select("id, customer_code, latitude, longitude").eq("id", store_id_1).limit(1).execute()
        store_2_res = supabase.table("master_stores").select("id, customer_code, latitude, longitude").eq("id", store_id_2).limit(1).execute()
        
        if not store_1_res.data or not store_2_res.data:
            raise HTTPException(500, "Gagal mendapatkan detail toko")
        
        # 6. Delete existing records
        supabase.table("generated_routes").delete().eq("plan_id", payload.plan_id).eq("store_id", store_id_1).execute()
        supabase.table("generated_routes").delete().eq("plan_id", payload.plan_id).eq("store_id", store_id_2).execute()
        
        # 7. Create new records with swapped assignments
        new_record_1 = {
            "plan_id": payload.plan_id,
            "store_id": store_id_1,
            "sales_person_name": route_2["sales_person_name"],
            "day_of_week": route_2["day_of_week"],
            "visit_ganjil": route_2["visit_ganjil"],
            "visit_genap": route_2["visit_genap"],
            "visit_order": 0,  # Reset order
            "visit_cycle": "M1"
        }
        
        new_record_2 = {
            "plan_id": payload.plan_id,
            "store_id": store_id_2,
            "sales_person_name": route_1["sales_person_name"],
            "day_of_week": route_1["day_of_week"],
            "visit_ganjil": route_1["visit_ganjil"],
            "visit_genap": route_1["visit_genap"],
            "visit_order": 0,  # Reset order
            "visit_cycle": "M1"
        }
        
        # 8. Insert new records and validate both succeeded
        # CRITICAL: Must validate inserts to prevent data loss if deletion succeeded but insert fails
        insert_res_1 = supabase.table("generated_routes").insert(new_record_1).execute()
        if not insert_res_1.data:
            # Rollback: Restore original record for store 1
            supabase.table("generated_routes").insert(original_record_1).execute()
            raise HTTPException(500, f"Gagal menambahkan record baru untuk toko {payload.customer_code_1} setelah swap. Data telah dikembalikan ke kondisi semula")
        
        insert_res_2 = supabase.table("generated_routes").insert(new_record_2).execute()
        if not insert_res_2.data:
            # Rollback: Delete the first insert and restore both original records
            supabase.table("generated_routes").delete().eq("plan_id", payload.plan_id).eq("store_id", store_id_1).execute()
            supabase.table("generated_routes").insert(original_record_1).execute()
            supabase.table("generated_routes").insert(original_record_2).execute()
            raise HTTPException(500, f"Gagal menambahkan record baru untuk toko {payload.customer_code_2} setelah swap. Data telah dikembalikan ke kondisi semula")
        
        return {
            "status": "success",
            "message": f"Berhasil menukar assignment antara {payload.customer_code_1} dan {payload.customer_code_2}",
            "store_1_code": payload.customer_code_1,
            "store_2_code": payload.customer_code_2,
            "store_1_new_assignment": {
                "sales": route_2["sales_person_name"],
                "day": route_2["day_of_week"],
                "pekan": "weekly" if (route_2["visit_ganjil"] and route_2["visit_genap"]) else ("ganjil" if route_2["visit_ganjil"] else "genap")
            },
            "store_2_new_assignment": {
                "sales": route_1["sales_person_name"],
                "day": route_1["day_of_week"],
                "pekan": "weekly" if (route_1["visit_ganjil"] and route_1["visit_genap"]) else ("ganjil" if route_1["visit_ganjil"] else "genap")
            }
        }
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"swap_stores_service failed: {e}", exc_info=True)
        raise safe_error("Gagal menukar assignment toko", details=str(e))


def clone_store_service(supabase: Client, payload: CloneStoreRequest) -> Dict[str, Any]:
    """
    Clone store to new assignment.
    Creates a duplicate entry with new sales/day/pekan assignment.
    Original store remains unchanged.
    
    Args:
        supabase: Supabase client
        payload: CloneStoreRequest with plan_id, customer_code, and target assignment
        
    Returns:
        Dict with status and message
    """
    try:
        # 1. Validate plan exists and not submitted
        _validate_plan_exists(supabase, payload.plan_id)
        
        # 2. Get store_id from customer_code
        store_id = _get_store_id_from_customer_code(supabase, payload.customer_code)
        
        # 3. Check if source store exists in plan
        source_res = supabase.table("generated_routes").select(
            "sales_person_name, day_of_week, visit_ganjil, visit_genap"
        ).eq("plan_id", payload.plan_id).eq("store_id", store_id).limit(1).execute()
        
        if not source_res.data:
            raise HTTPException(404, f"Toko {payload.customer_code} tidak ditemukan di plan")
        
        # 4. Get store details
        store_res = supabase.table("master_stores").select(
            "id, customer_code, customer_name, latitude, longitude, depo_id"
        ).eq("id", store_id).limit(1).execute()
        
        if not store_res.data:
            raise HTTPException(404, f"Toko {payload.customer_code} tidak ditemukan di master_stores")
        
        store = store_res.data[0]
        
        # 5. Validate depo_id match
        plan_res = supabase.table("route_plans").select("depo_id").eq("id", payload.plan_id).limit(1).execute()
        if not plan_res.data:
            raise HTTPException(404, f"Plan {payload.plan_id} tidak ditemukan")
        
        plan_depo_id = plan_res.data[0].get("depo_id")
        store_depo_id = store.get("depo_id")
        
        if plan_depo_id != store_depo_id:
            raise HTTPException(400, f"Toko {payload.customer_code} tidak berada di depo yang sama dengan plan")
        
        # 6. Convert pekan to flags
        visit_ganjil, visit_genap = _convert_pekan_to_visit_flags(payload.target_pekan)
        
        # 7. Check coordinates (untuk warning)
        lat = store.get("latitude")
        lon = store.get("longitude")
        try:
            lat_float = float(lat) if lat is not None else None
            lon_float = float(lon) if lon is not None else None
            has_invalid_coords = (
                lat_float is None or lon_float is None or
                lat_float == 0 or lon_float == 0 or
                math.isnan(lat_float) or math.isnan(lon_float) or
                math.isinf(lat_float) or math.isinf(lon_float)
            )
        except (ValueError, TypeError):
            has_invalid_coords = True
        
        # 8. Insert cloned record (duplicate with new assignment)
        new_record = {
            "plan_id": payload.plan_id,
            "store_id": store_id,  # Same store_id (duplicate entry)
            "sales_person_name": payload.target_sales_name,
            "day_of_week": payload.target_day,
            "visit_ganjil": visit_ganjil,
            "visit_genap": visit_genap,
            "visit_order": 0,  # Reset order
            "visit_cycle": "M1"  # Default cycle
        }
        
        insert_res = supabase.table("generated_routes").insert(new_record).execute()
        
        if not insert_res.data:
            raise HTTPException(500, "Gagal membuat clone toko")
        
        # 9. Update store_count
        count_res = supabase.table("generated_routes").select(
            "id", count="exact"
        ).eq("plan_id", payload.plan_id).execute()
        
        new_count = count_res.count or 0
        update_plan_store_count(supabase, payload.plan_id, new_count)
        
        # 10. Return result with warning if needed
        result: Dict[str, Any] = {
            "status": "success",
            "message": f"Toko {payload.customer_code} berhasil di-clone ke {payload.target_sales_name} - {payload.target_day}",
            "store_code": payload.customer_code,
            "store_name": store.get("customer_name", ""),
            "original_assignment": {
                "sales": source_res.data[0]["sales_person_name"],
                "day": source_res.data[0]["day_of_week"],
                "pekan": "weekly" if (source_res.data[0]["visit_ganjil"] and source_res.data[0]["visit_genap"]) else ("ganjil" if source_res.data[0]["visit_ganjil"] else "genap")
            },
            "new_assignment": {
                "sales": payload.target_sales_name,
                "day": payload.target_day,
                "pekan": payload.target_pekan
            }
        }
        
        if has_invalid_coords:
            result["warning"] = "Koordinat toko invalid (null atau 0,0). Perbaiki koordinat di master_stores agar toko muncul di peta."
            logger.warning(f"Store {payload.customer_code} cloned with invalid coordinates")
        
        return result
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"clone_store_service failed: {e}", exc_info=True)
        raise safe_error("Gagal clone toko", details=str(e))

