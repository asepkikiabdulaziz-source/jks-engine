"""
Slot History Tracking Module
Provides helper functions for managing master_slots with history tracking
"""
from datetime import date, datetime, timedelta
from typing import Optional, Dict, Any
from app.core.supabase_singleton import supabase
from app.core.cache import get_cached_single_record
from app.core.logger import logger
from fastapi import HTTPException


# IMMUTABLE FIELDS - tidak boleh diubah (jika perlu berubah = buat slot baru)
IMMUTABLE_FIELDS = ['slot_id', 'depo_id', 'region_id', 'branch_id', 'div_sls', 'job_title']

# TRANSACTIONAL FIELDS - harus di-track di history
TRANSACTIONAL_FIELDS = ['is_active']


def validate_slot_location_fields(
    job_title: str,
    depo_id: Optional[str],
    region_id: Optional[str],
    branch_id: Optional[str]
) -> None:
    """
    Validasi lokasi fields sesuai scope job_title dari ref_job_title.
    
    Rules berdasarkan ref_job_title.req_*:
    - DEPO scope: wajib depo_id, tidak boleh region_id/branch_id
    - BRANCH scope: wajib branch_id, tidak boleh depo_id/region_id
    - REGION scope: wajib region_id, tidak boleh depo_id/branch_id
    - ALL scope: tidak boleh ada location fields
    
    Args:
        job_title: Job title code
        depo_id: Depo ID (optional)
        region_id: Region ID (optional)
        branch_id: Branch ID (optional)
        
    Raises:
        ValueError: Jika lokasi fields tidak sesuai dengan scope job_title
        HTTPException: Jika job_title tidak ditemukan atau query error
    """
    try:
        # Query ref_job_title dengan cache
        req = get_cached_single_record(
            table_name="ref_job_title",
            field="code",
            value=job_title,
            select_fields="code, req_region, req_branch, req_depo"
        )
        
        if not req or not req.get('code'):
            raise HTTPException(
                400,
                f"Job title '{job_title}' tidak ditemukan di ref_job_title atau tidak aktif"
            )
        
        req_depo = req.get('req_depo', False)
        req_branch = req.get('req_branch', False)
        req_region = req.get('req_region', False)
        
        # Determine scope type
        if req_depo:
            scope_type = 'DEPO'
        elif req_branch and not req_depo:
            scope_type = 'BRANCH'
        elif req_region and not req_branch and not req_depo:
            scope_type = 'REGION'
        else:
            scope_type = 'ALL'
        
        # Validate berdasarkan scope type
        if scope_type == 'DEPO':
            if not depo_id:
                raise ValueError(f"{job_title} (scope DEPO) requires depo_id")
            if region_id or branch_id:
                raise ValueError(f"{job_title} (scope DEPO) should not have region_id or branch_id")
        
        elif scope_type == 'BRANCH':
            if not branch_id:
                raise ValueError(f"{job_title} (scope BRANCH) requires branch_id")
            if depo_id or region_id:
                raise ValueError(f"{job_title} (scope BRANCH) should not have depo_id or region_id")
        
        elif scope_type == 'REGION':
            if not region_id:
                raise ValueError(f"{job_title} (scope REGION) requires region_id")
            if depo_id or branch_id:
                raise ValueError(f"{job_title} (scope REGION) should not have depo_id or branch_id")
        
        elif scope_type == 'ALL':
            if depo_id or branch_id or region_id:
                raise ValueError(f"{job_title} (scope ALL) should not have location constraints")
    
    except HTTPException:
        raise
    except ValueError:
        raise
    except Exception as e:
        logger.error(f"Failed to validate slot location fields: {e}", exc_info=True)
        raise HTTPException(500, f"Failed to validate location fields: {str(e)}")


def create_slot_with_history(
    slot_data: Dict[str, Any],
    created_by: str,
    notes: Optional[str] = None
) -> Dict[str, Any]:
    """
    Create slot dengan history tracking.
    
    Akan:
    1. Validasi lokasi fields berdasarkan job_title
    2. Insert ke master_slots
    3. Insert initial history record dengan effective_date = CURRENT_DATE, end_date = NULL
    
    Args:
        slot_data: Dict dengan slot fields (slot_id, job_title, depo_id, region_id, branch_id, div_sls, is_active)
        created_by: User yang membuat (login_code atau user_id)
        notes: Optional notes untuk history record
        
    Returns:
        Dict slot data yang sudah di-create
        
    Raises:
        HTTPException: Jika validasi gagal atau database error
    """
    try:
        # Validasi lokasi fields
        validate_slot_location_fields(
            job_title=slot_data.get('job_title'),
            depo_id=slot_data.get('depo_id'),
            region_id=slot_data.get('region_id'),
            branch_id=slot_data.get('branch_id')
        )
        
        # Prepare master_slots data
        master_slots_data = {
            'slot_id': slot_data['slot_id'],
            'job_title': slot_data.get('job_title'),
            'depo_id': slot_data.get('depo_id'),
            'region_id': slot_data.get('region_id'),
            'branch_id': slot_data.get('branch_id'),
            'div_sls': slot_data.get('div_sls'),
            'is_active': slot_data.get('is_active', True),
            'effective_date': None,  # Current operations
            'parent_slot_id': slot_data.get('parent_slot_id'),
            'sales_code': slot_data.get('sales_code')
        }
        
        # Insert ke master_slots
        slot_res = supabase.table("master_slots").insert(master_slots_data).execute()
        if not slot_res.data:
            raise HTTPException(500, "Gagal membuat slot di master_slots")
        
        created_slot = slot_res.data[0]
        slot_id = created_slot['slot_id']
        today = date.today().isoformat()
        
        # Insert initial history record
        history_data = {
            'slot_id': slot_id,
            'depo_id': slot_data.get('depo_id'),
            'div_sls': slot_data.get('div_sls'),
            'is_active': slot_data.get('is_active', True),
            'job_title': slot_data.get('job_title'),
            'effective_date': today,
            'end_date': None,  # Current
            'created_by': created_by,
            'notes': notes or f"Initial slot creation for {slot_id}"
        }
        
        history_res = supabase.table("master_slots_history").insert(history_data).execute()
        if not history_res.data:
            logger.warning(f"Slot {slot_id} created but history record creation failed. Slot data may be inconsistent.")
        
        logger.info(f"Slot {slot_id} created with history record by {created_by}")
        return created_slot
    
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"create_slot_with_history failed: {e}", exc_info=True)
        raise HTTPException(500, f"Failed to create slot: {str(e)}")


def update_slot_with_history(
    slot_id: str,
    update_data: Dict[str, Any],
    effective_date: Optional[date],
    created_by: str,
    notes: Optional[str] = None
) -> Dict[str, Any]:
    """
    Update slot dengan history tracking.
    
    Akan:
    1. Validasi immutable fields tidak boleh diubah
    2. Jika job_title berubah, validasi lokasi fields baru
    3. End current history record (set end_date)
    4. Insert new history record
    5. Update master_slots snapshot (current state)
    
    Args:
        slot_id: Slot ID yang akan di-update
        update_data: Dict dengan fields yang akan di-update (hanya transactional fields)
        effective_date: Tanggal efektif perubahan (None = current, date = future)
        created_by: User yang melakukan update (login_code atau user_id)
        notes: Optional notes untuk history record
        
    Returns:
        Dict slot data yang sudah di-update
        
    Raises:
        HTTPException: Jika validasi gagal atau database error
    """
    try:
        # Check if slot exists
        existing_res = supabase.table("master_slots").select("*").eq("slot_id", slot_id).execute()
        if not existing_res.data:
            raise HTTPException(404, f"Slot dengan ID '{slot_id}' tidak ditemukan")
        
        existing_slot = existing_res.data[0]
        
        # Validasi: immutable fields tidak boleh diubah
        for field in IMMUTABLE_FIELDS:
            if field in update_data:
                raise HTTPException(
                    400,
                    f"Field '{field}' adalah IMMUTABLE dan tidak boleh diubah. "
                    f"Jika perlu mengubah lokasi, buat slot baru."
                )
        
        # Jika job_title berubah, validasi lokasi fields baru
        new_job_title = update_data.get('job_title')
        if new_job_title and new_job_title != existing_slot.get('job_title'):
            # Job title berubah, perlu validasi lokasi fields baru
            validate_slot_location_fields(
                job_title=new_job_title,
                depo_id=update_data.get('depo_id') or existing_slot.get('depo_id'),
                region_id=update_data.get('region_id') or existing_slot.get('region_id'),
                branch_id=update_data.get('branch_id') or existing_slot.get('branch_id')
            )
        
        # Tentukan effective_date
        today = date.today()
        is_current_operation = effective_date is None or effective_date <= today
        
        # Jika current operation, end current history record
        if is_current_operation:
            # End current history record (set end_date = effective_date - 1 day)
            if effective_date:
                end_date = effective_date - timedelta(days=1)
            else:
                end_date = today - timedelta(days=1)
            end_date_str = end_date.isoformat()
            
            update_history_res = supabase.table("master_slots_history")\
                .update({"end_date": end_date_str})\
                .eq("slot_id", slot_id)\
                .is_("end_date", "null")\
                .execute()
            
            if not update_history_res.data:
                logger.warning(f"No current history record found for slot {slot_id} to end")
        
        # Prepare history data dengan values dari update_data atau existing
        history_data = {
            'slot_id': slot_id,
            'depo_id': existing_slot.get('depo_id'),  # Immutable, ambil dari existing
            'div_sls': update_data.get('div_sls') or existing_slot.get('div_sls'),
            'is_active': update_data.get('is_active') if 'is_active' in update_data else existing_slot.get('is_active', True),
            'job_title': update_data.get('job_title') or existing_slot.get('job_title'),
            'effective_date': (effective_date.isoformat() if effective_date else today.isoformat()),
            'end_date': None,  # Current atau future
            'created_by': created_by,
            'notes': notes or f"Update slot {slot_id}"
        }
        
        # Insert new history record
        history_res = supabase.table("master_slots_history").insert(history_data).execute()
        if not history_res.data:
            raise HTTPException(500, "Gagal membuat history record")
        
        # Update master_slots snapshot (hanya transactional fields, tanpa effective_date)
        # Note: effective_date hanya ada di master_slots_history, tidak di master_slots
        master_slots_update = {
            'div_sls': history_data['div_sls'],
            'is_active': history_data['is_active'],
            'job_title': history_data['job_title'],
            'updated_at': datetime.now().isoformat()
        }
        
        slot_update_res = supabase.table("master_slots")\
            .update(master_slots_update)\
            .eq("slot_id", slot_id)\
            .execute()
        
        if not slot_update_res.data:
            raise HTTPException(500, "Gagal mengupdate master_slots")
        
        logger.info(f"Slot {slot_id} updated with history record by {created_by}, effective_date: {effective_date}")
        return slot_update_res.data[0]
    
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"update_slot_with_history failed: {e}", exc_info=True)
        raise HTTPException(500, f"Failed to update slot: {str(e)}")


def sync_master_slots_from_history(slot_id: str) -> Dict[str, Any]:
    """
    Sync master_slots dengan current state dari history.
    
    Query history record dengan end_date IS NULL dan effective_date <= CURRENT_DATE,
    kemudian update master_slots snapshot.
    
    Args:
        slot_id: Slot ID yang akan di-sync
        
    Returns:
        Dict slot data yang sudah di-sync
        
    Raises:
        HTTPException: Jika slot tidak ditemukan atau database error
    """
    try:
        # Check if slot exists
        existing_res = supabase.table("master_slots").select("*").eq("slot_id", slot_id).execute()
        if not existing_res.data:
            raise HTTPException(404, f"Slot dengan ID '{slot_id}' tidak ditemukan")
        
        # Query current history record
        today = date.today().isoformat()
        history_res = supabase.table("master_slots_history")\
            .select("*")\
            .eq("slot_id", slot_id)\
            .is_("end_date", "null")\
            .lte("effective_date", today)\
            .order("effective_date", desc=True)\
            .limit(1)\
            .execute()
        
        if not history_res.data:
            logger.warning(f"No current history record found for slot {slot_id}. Master slot data may be inconsistent.")
            return existing_res.data[0]
        
        current_history = history_res.data[0]
        
        # Update master_slots dengan current state dari history
        master_slots_update = {
            'div_sls': current_history.get('div_sls'),
            'is_active': current_history.get('is_active', True),
            'job_title': current_history.get('job_title'),
            'effective_date': None,  # Current operations
            'updated_at': datetime.now().isoformat()
        }
        
        slot_update_res = supabase.table("master_slots")\
            .update(master_slots_update)\
            .eq("slot_id", slot_id)\
            .execute()
        
        if not slot_update_res.data:
            raise HTTPException(500, "Gagal sync master_slots dari history")
        
        logger.info(f"Slot {slot_id} synced from history")
        return slot_update_res.data[0]
    
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"sync_master_slots_from_history failed: {e}", exc_info=True)
        raise HTTPException(500, f"Failed to sync slot from history: {str(e)}")

