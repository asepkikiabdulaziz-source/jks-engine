"""
Path Parameter Validators
Helper functions to validate path parameters with constraints
"""
import re
from typing import Optional
from fastapi import HTTPException, Path


def validate_plan_id(plan_id: str) -> str:
    """
    Validate plan_id format.
    Plan IDs are typically UUIDs or alphanumeric strings.
    """
    if not plan_id or not isinstance(plan_id, str) or not plan_id.strip():
        raise HTTPException(400, "plan_id cannot be empty")
    
    # Remove whitespace
    plan_id = plan_id.strip()
    
    # Basic validation: alphanumeric, hyphens, underscores, max 100 chars
    if not re.match(r'^[a-zA-Z0-9_-]{1,100}$', plan_id):
        raise HTTPException(
            400, 
            f"Invalid plan_id format. Must be alphanumeric with hyphens/underscores, max 100 characters. Got: {plan_id[:50]}"
        )
    
    return plan_id


def validate_slot_id(slot_id: str) -> str:
    """
    Validate slot_id format.
    Slot IDs are typically in format: {depo_id}-{sequence}
    """
    if not slot_id or not isinstance(slot_id, str) or not slot_id.strip():
        raise HTTPException(400, "slot_id cannot be empty")
    
    slot_id = slot_id.strip()
    
    # Basic validation: alphanumeric, hyphens, underscores, max 100 chars
    if not re.match(r'^[a-zA-Z0-9_-]{1,100}$', slot_id):
        raise HTTPException(
            400,
            f"Invalid slot_id format. Must be alphanumeric with hyphens/underscores, max 100 characters. Got: {slot_id[:50]}"
        )
    
    return slot_id


def validate_position_code(position_code: str) -> str:
    """
    Validate position_code format (same as slot_id).
    """
    return validate_slot_id(position_code)


def validate_nik(nik: str) -> str:
    """
    Validate NIK (Nomor Induk Karyawan) format.
    NIK is typically numeric, 8-16 digits.
    """
    if not nik or not isinstance(nik, str) or not nik.strip():
        raise HTTPException(400, "NIK cannot be empty")
    
    nik = nik.strip()
    
    # NIK validation: numeric, 8-16 digits
    if not re.match(r'^\d{8,16}$', nik):
        raise HTTPException(
            400,
            f"Invalid NIK format. Must be 8-16 digits. Got: {nik[:20]}"
        )
    
    return nik


def validate_position_id(position_id: str) -> str:
    """
    Validate position_id format (typically UUID or integer).
    """
    if not position_id or not isinstance(position_id, str) or not position_id.strip():
        raise HTTPException(400, "position_id cannot be empty")
    
    position_id = position_id.strip()
    
    # UUID format or integer
    uuid_pattern = r'^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$'
    int_pattern = r'^\d+$'
    
    if not (re.match(uuid_pattern, position_id, re.IGNORECASE) or re.match(int_pattern, position_id)):
        raise HTTPException(
            400,
            f"Invalid position_id format. Must be UUID or integer. Got: {position_id[:50]}"
        )
    
    return position_id


def validate_job_id(job_id: str) -> str:
    """
    Validate job_id format for progress tracking.
    Job IDs are typically: {prefix}-{identifier}
    """
    if not job_id or not isinstance(job_id, str) or not job_id.strip():
        raise HTTPException(400, "job_id cannot be empty")
    
    job_id = job_id.strip()
    
    # Basic validation: alphanumeric, hyphens, underscores, max 200 chars
    if not re.match(r'^[a-zA-Z0-9_-]{1,200}$', job_id):
        raise HTTPException(
            400,
            f"Invalid job_id format. Must be alphanumeric with hyphens/underscores, max 200 characters. Got: {job_id[:50]}"
        )
    
    return job_id


def validate_role_code(role_code: str) -> str:
    """
    Validate role_code format.
    """
    if not role_code or not isinstance(role_code, str) or not role_code.strip():
        raise HTTPException(400, "role_code cannot be empty")
    
    role_code = role_code.strip().upper()
    
    # Basic validation: alphanumeric, underscores, max 50 chars
    if not re.match(r'^[A-Z0-9_]{1,50}$', role_code):
        raise HTTPException(
            400,
            f"Invalid role_code format. Must be uppercase alphanumeric with underscores, max 50 characters. Got: {role_code[:50]}"
        )
    
    return role_code


def validate_depo_id(depo_id: str, allow_all: bool = False) -> str:
    """
    Validate depo_id format.
    If allow_all=True, accepts "ALL" as valid value.
    """
    if not depo_id or not depo_id.strip():
        raise HTTPException(400, "depo_id cannot be empty")
    
    depo_id = depo_id.strip()
    
    if allow_all and depo_id.upper() == "ALL":
        return depo_id.upper()
    
    # Basic validation: alphanumeric, hyphens, underscores, max 50 chars
    if not re.match(r'^[a-zA-Z0-9_-]{1,50}$', depo_id):
        raise HTTPException(
            400,
            f"Invalid depo_id format. Must be alphanumeric with hyphens/underscores, max 50 characters. Got: {depo_id[:50]}"
        )
    
    return depo_id

