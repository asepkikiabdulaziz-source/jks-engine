"""
Call Plan Service
-----------------
Service untuk populate dan export data call_plan untuk Excel export.
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from supabase import Client

from app.core.logger import logger


def populate_call_plan(supabase: Client, plan_id: str) -> Dict[str, Any]:
    """
    Populate call_plan table menggunakan view_plan_details yang sudah direvisi (single query dengan JOIN).
    Lebih efisien daripada multiple queries karena semua data sudah di-join di database.
    
    Args:
        supabase: Supabase client
        plan_id: Plan ID untuk populate
        
    Returns:
        Dict dengan status dan jumlah rows yang di-insert
    """
    try:
        # 1. Validasi plan exists
        plan_res = supabase.table("route_plans").select("id").eq("id", plan_id).execute()
        if not plan_res.data:
            raise ValueError(f"Plan {plan_id} tidak ditemukan")
        
        # 2. Query view_plan_details (single query dengan semua JOIN)
        # Fetch all records using pagination (Supabase default limit is 1000)
        # IMPORTANT: Create new query object in each iteration to avoid state reuse issues
        logger.info(f"Fetching call_plan data from view_plan_details for plan {plan_id}")
        all_view_data: List[Dict[str, Any]] = []
        page_size = 1000
        start = 0
        
        while True:
            # Create new query object in each iteration
            query = supabase.table("view_plan_details").select(
                "plan_id, depo_id, depo_name, customer_code, customer_name, div_sls, slot_id, sales_code, "
                "day_of_week, cycle, pekan, visit_order"
            ).eq("plan_id", plan_id)
            
            view_res = query.range(start, start + page_size - 1).execute()
            if not view_res.data or len(view_res.data) == 0:
                break
            all_view_data.extend(view_res.data)
            if len(view_res.data) < page_size:
                break
            start += page_size
        
        # Create view_res object with all_view_data
        class ViewResult:
            def __init__(self, data):
                self.data = data
        view_res = ViewResult(all_view_data)
        
        if not view_res.data:
            logger.warning(f"No data found in view_plan_details for plan {plan_id}")
            return {
                "status": "success",
                "message": "No routes found",
                "rows_inserted": 0
            }
        
        # 3. Hapus data lama untuk plan_id ini
        try:
            delete_res = supabase.table("call_plan").delete().eq("plan_id", plan_id).execute()
            deleted_count = len(delete_res.data) if delete_res.data else 0
            if deleted_count > 0:
                logger.info(f"Deleted {deleted_count} existing rows for plan {plan_id}")
        except Exception as e:
            logger.warning(f"Failed to delete existing call_plan data for plan {plan_id}: {e}")
            # Continue anyway - will overwrite on insert (if unique constraint exists)
        
        # 4. Build rows untuk insert (data sudah lengkap dari view)
        rows_to_insert: List[Dict[str, Any]] = []
        skipped_count = 0
        
        for row in view_res.data:
            # Validate required fields
            customer_code = row.get("customer_code")
            if not customer_code:
                logger.warning(f"Skipping row with missing customer_code")
                skipped_count += 1
                continue
            
            depo_id = row.get("depo_id")
            if not depo_id:
                logger.warning(f"Skipping row with missing depo_id for customer {customer_code}")
                skipped_count += 1
                continue
            
            hari = row.get("day_of_week")
            if not hari:
                logger.warning(f"Skipping row with missing day_of_week for customer {customer_code}")
                skipped_count += 1
                continue
            
            # Build insert row dengan default values untuk optional fields
            insert_row: Dict[str, Any] = {
                "plan_id": plan_id,
                "depo_id": depo_id,
                "depo_name": row.get("depo_name") or "",
                "customer_code": customer_code,
                "customer_name": row.get("customer_name") or "",
                "div_sls": row.get("div_sls") or "",
                "slot_id": row.get("slot_id"),
                "sales_code": row.get("sales_code") or "",
                "hari": hari,
                "cycle": row.get("cycle") or "",
                "pekan": row.get("pekan") or 0,
                "visit_order": row.get("visit_order") or 0
            }
            
            rows_to_insert.append(insert_row)
        
        if skipped_count > 0:
            logger.warning(f"Skipped {skipped_count} rows due to missing required fields")
        
        # 5. Insert batch
        rows_inserted = 0
        logger.info(f"Preparing to insert {len(rows_to_insert)} rows into call_plan for plan {plan_id}")
        
        if rows_to_insert:
            batch_size = 1000
            for i in range(0, len(rows_to_insert), batch_size):
                batch = rows_to_insert[i:i + batch_size]
                try:
                    logger.info(f"Inserting batch {i//batch_size + 1} ({len(batch)} rows)...")
                    supabase.table("call_plan").insert(batch).execute()
                    rows_inserted += len(batch)
                    logger.info(f"Successfully inserted batch {i//batch_size + 1}: {len(batch)} rows")
                except Exception as e:
                    logger.error(f"Failed to insert batch {i//batch_size + 1}: {e}")
                    logger.error(f"Batch data sample (first row): {batch[0] if batch else 'empty'}")
                    raise
        else:
            logger.warning(f"No rows to insert for plan {plan_id}. Check if routes have customer_code.")
        
        logger.info(f"Populated call_plan for plan {plan_id}: {rows_inserted} rows inserted")
        
        return {
            "status": "success",
            "message": f"Populated {rows_inserted} rows",
            "rows_inserted": rows_inserted
        }
        
    except ValueError:
        raise
    except Exception as e:
        logger.error(f"Failed to populate call_plan for plan {plan_id}: {e}", exc_info=True)
        raise ValueError(f"Gagal populate call_plan: {str(e)}")


def get_call_plan_data(supabase: Client, plan_id: str) -> List[Dict[str, Any]]:
    """
    Get call_plan data untuk export.
    
    Args:
        supabase: Supabase client
        plan_id: Plan ID
        
    Returns:
        List of call_plan rows
    """
    try:
        # Fetch all records using pagination (Supabase default limit is 1000)
        # IMPORTANT: Create new query object in each iteration to avoid state reuse issues
        all_data: List[Dict[str, Any]] = []
        page_size = 1000
        start = 0
        
        while True:
            # Create new query object in each iteration
            query = supabase.table("call_plan").select("*").eq("plan_id", plan_id).order("hari, visit_order")
            
            res = query.range(start, start + page_size - 1).execute()
            if not res.data or len(res.data) == 0:
                break
            all_data.extend(res.data)
            if len(res.data) < page_size:
                break
            start += page_size
        
        if not all_data:
            return []
        
        return all_data
        
    except Exception as e:
        logger.error(f"Failed to get call_plan data for plan {plan_id}: {e}", exc_info=True)
        raise ValueError(f"Gagal mengambil data call_plan: {str(e)}")

