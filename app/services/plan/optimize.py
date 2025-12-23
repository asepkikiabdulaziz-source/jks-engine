from __future__ import annotations

from typing import Any, Dict, List, Tuple

import pandas as pd
from fastapi import HTTPException
from supabase import Client

from app.core.logger import logger
from app.engine import solve_tsp
from app.services.plan.common import safe_error
from app.services.plan.progress import set_progress, format_tsp_message


def get_plan_depo_coords(supabase: Client, plan_id: str) -> Tuple[str, float, float]:
    try:
        plan_res = supabase.table("route_plans").select("id, depo_id").eq("id", plan_id).single().execute()
        if not plan_res.data:
            raise HTTPException(404, "Plan not found")
        depo_id: str = str(plan_res.data.get("depo_id") or "")
        if not depo_id:
            raise HTTPException(500, "Plan missing depo_id")
        d_res = supabase.table("master_depos").select("depo_id, lat, lon").eq("depo_id", depo_id).single().execute()
        if not d_res.data:
            raise HTTPException(404, f"Depo dengan ID {depo_id} tidak ditemukan di database")
        return (depo_id, float(d_res.data.get("lat")), float(d_res.data.get("lon")))
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"get_plan_depo_coords failed for plan_id={plan_id}: {e}", exc_info=True)
        raise safe_error("Gagal mengambil koordinat depo untuk plan", details=str(e))


def fetch_plan_points_for_tsp(supabase: Client, plan_id: str) -> List[Dict[str, Any]]:
    try:
        # Fetch all records using pagination (Supabase default limit is 1000)
        # IMPORTANT: Create new query object in each iteration to avoid state reuse issues
        all_data: List[Dict[str, Any]] = []
        page_size = 1000
        start = 0
        
        while True:
            # Create new query object in each iteration
            query = supabase.table("view_plan_details").select(
                "store_id, customer_code, latitude, longitude, sales_person_name, day_of_week, visit_ganjil, visit_genap"
            ).eq("plan_id", plan_id)
            
            res = query.range(start, start + page_size - 1).execute()
            if not res.data or len(res.data) == 0:
                break
            all_data.extend(res.data)
            if len(res.data) < page_size:
                break
            start += page_size
        
        return all_data
    except Exception as e:
        logger.error(f"fetch_plan_points_for_tsp failed for plan_id={plan_id}: {e}", exc_info=True)
        raise safe_error("Gagal mengambil data plan untuk TSP", details=str(e))


def group_rows_for_tsp(rows: List[Dict[str, Any]]) -> Dict[Tuple[str, str, bool, bool], List[Dict[str, Any]]]:
    grouped: Dict[Tuple[str, str, bool, bool], List[Dict[str, Any]]] = {}
    for r in (rows or []):
        s: str = str(r.get("sales_person_name") or "")
        d: str = str(r.get("day_of_week") or "")
        if not s or not d:
            continue
        key = (s, d, bool(r.get("visit_ganjil")), bool(r.get("visit_genap")))
        grouped.setdefault(key, []).append(r)
    return grouped


def optimize_codes_for_group(df_group: pd.DataFrame, depo_lat: float, depo_lon: float) -> List[str]:
    try:
        if df_group.empty:
            return []
        if len(df_group) <= 1:
            return df_group["customer_code"].astype(str).tolist()
        ordered_codes: List[str] = solve_tsp(df_group[["customer_code", "latitude", "longitude"]], depo_lat, depo_lon)
        if ordered_codes:
            return [str(x) for x in ordered_codes]
        return df_group.sort_values(by="latitude", ascending=False)["customer_code"].astype(str).tolist()
    except Exception as e:
        logger.warning(f"[TSP] optimize group failed, fallback sort: {e}")
        return df_group.sort_values(by="latitude", ascending=False)["customer_code"].astype(str).tolist()


def apply_visit_order_updates(supabase: Client, plan_id: str, rows: List[Dict[str, Any]], ordered_codes: List[str]) -> int:
    try:
        code_to_store_id: Dict[str, Any] = {}
        for r in rows:
            code = str(r.get("customer_code") or "")
            sid = r.get("store_id")
            if code and sid:
                code_to_store_id[code] = sid
        updated: int = 0
        for no, code in enumerate(ordered_codes, 1):
            store_id = code_to_store_id.get(str(code))
            if not store_id:
                continue
            supabase.table("generated_routes").update({"visit_order": int(no)}).eq("plan_id", plan_id).eq("store_id", str(store_id)).execute()
            updated += 1
        return updated
    except Exception as e:
        logger.error(f"apply_visit_order_updates failed for plan_id={plan_id}: {e}", exc_info=True)
        raise safe_error("Gagal update visit_order hasil TSP", details=str(e))


def reoptimize_plan_visit_order(supabase: Client, plan_id: str, job_id: Optional[str] = None) -> Dict[str, Any]:
    # ✅ DISABLED: TSP optimization disabled untuk future development
    # Fitur ini sering gagal untuk dataset yang kompleks
    # TODO: Improve TSP algorithm stability dan error handling
    from fastapi import HTTPException
    raise HTTPException(
        status_code=503,
        detail="Fitur Optimasi Urutan (TSP) sedang dalam tahap pengembangan. Fitur ini akan tersedia di versi berikutnya setelah perbaikan algoritma."
    )
    
    # Original implementation (commented for future reference):
    # try:
    #     # Initialize progress tracking
    #     if not job_id:
    #         job_id = f"reoptimize-{plan_id}"
    #     set_progress(job_id, "🔄 Memulai optimasi urutan kunjungan (TSP)...")
    #     
    #     _, depo_lat, depo_lon = get_plan_depo_coords(supabase, plan_id)
    #     set_progress(job_id, "📍 Mengambil koordinat depo...")
    #     
    #     rows = fetch_plan_points_for_tsp(supabase, plan_id)
    #     if not rows:
    #         set_progress(job_id, "⚠️ Tidak ada data rute untuk dioptimasi")
    #         return {"status": "success", "message": "Tidak ada data rute untuk dioptimasi", "updated": 0}
    #
    #     set_progress(job_id, f"📊 Memproses {len(rows)} toko...")
    #     grouped = group_rows_for_tsp(rows)
    #     
    #     total_groups = len(grouped)
    #     set_progress(job_id, f"📋 Ditemukan {total_groups} grup rute untuk dioptimasi", current=0, total=total_groups)
    #     
    #     updated_total: int = 0
    #     groups_total: int = 0
    #     current_group = 0
    #     
    #     for (sales_name, day_name, is_ganjil, is_genap), group_rows in grouped.items():
    #         current_group += 1
    #         
    #         # Update progress BEFORE processing (untuk sinkronisasi yang lebih baik)
    #         progress_msg = format_tsp_message(sales_name, day_name, is_ganjil, is_genap, 0)
    #         set_progress(job_id, f"🔄 {progress_msg}", current=current_group, total=total_groups)
    #         
    #         df_group = pd.DataFrame(group_rows)
    #         df_group["latitude"] = pd.to_numeric(df_group.get("latitude"), errors="coerce")
    #         df_group["longitude"] = pd.to_numeric(df_group.get("longitude"), errors="coerce")
    #         df_group = df_group.dropna(subset=["latitude", "longitude"])
    #         if df_group.empty or len(df_group) <= 1:
    #             # Update progress even if skipped
    #             set_progress(job_id, f"⏭️ Melewati {sales_name} - {day_name} (tidak cukup data)", current=current_group, total=total_groups)
    #             continue
    #         
    #         # Update progress: sedang memproses
    #         set_progress(job_id, f"⚙️ Memproses {sales_name} - {day_name}...", current=current_group, total=total_groups)
    #         
    #         ordered_codes = optimize_codes_for_group(df_group[["customer_code", "latitude", "longitude"]], float(depo_lat), float(depo_lon))
    #         if not ordered_codes:
    #             set_progress(job_id, f"⚠️ {sales_name} - {day_name}: Gagal optimasi", current=current_group, total=total_groups)
    #             continue
    #         
    #         # Update progress: sedang update database
    #         set_progress(job_id, f"💾 Menyimpan hasil untuk {sales_name} - {day_name}...", current=current_group, total=total_groups)
    #         
    #         updated = apply_visit_order_updates(supabase, plan_id, group_rows, ordered_codes)
    #         updated_total += int(updated)
    #         groups_total += 1
    #         
    #         # Update progress with completion message
    #         completed_msg = format_tsp_message(sales_name, day_name, is_ganjil, is_genap, updated)
    #         set_progress(job_id, completed_msg, current=current_group, total=total_groups)
    #         
    #         logger.info(f"[TSP] optimized plan={plan_id} sales={sales_name} day={day_name} ganjil={is_ganjil} genap={is_genap} updated={updated}")
    #
    #     set_progress(job_id, f"✅ Optimasi selesai! {groups_total} grup dioptimasi, {updated_total} toko diupdate")
    #     return {"status": "success", "message": f"TSP optimization selesai untuk {groups_total} group.", "groups": groups_total, "updated": updated_total}
    # except HTTPException:
    #     raise
    # except Exception as e:
    #     logger.error(f"reoptimize_plan_visit_order failed for {plan_id}: {e}", exc_info=True)
    #     raise safe_error("Gagal optimasi urutan (TSP)", details=str(e))


