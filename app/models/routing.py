"""
Routing Models
Pydantic models for routing/planning endpoints
"""
from typing import List, Optional, Any

from pydantic import BaseModel, Field, ConfigDict, field_validator
from pydantic.aliases import AliasChoices


class TeamConfig(BaseModel):
    """
    Team-level routing configuration (payload from dashboard).

    Backward compatible:
    - Accepts legacy fields: lock_level, split_dir
    - New fields: admin_lock, split_direction, balance_ratio
    """
    model_config = ConfigDict(populate_by_name=True, extra="ignore")
    flags: List[str]
    personnel: int
    strategy: str
    cycle: str

    # --- New (mix-and-match) parameters ---
    split_direction: str = Field(
        default="VERTICAL",
        validation_alias=AliasChoices("split_direction", "split_dir"),
        description="Split direction for BLOCKING strategy: VERTICAL or HORIZONTAL",
    )
    admin_lock: str = Field(
        default="TOKO",
        validation_alias=AliasChoices("admin_lock", "lock_level"),
        description="Administrative lock: TOKO, KELURAHAN, KECAMATAN. Used for fleet-level partitioning in FLEET strategy.",
    )
    sales_lock: Optional[str] = Field(
        default=None,
        description="Sales-level lock for FLEET strategy inner routing: TOKO, KELURAHAN, KECAMATAN. Defaults to TOKO if not set. Allows dual-level locking (e.g., Fleet locked by KECAMATAN, Sales locked by KELURAHAN).",
    )
    balance_ratio: float = Field(
        default=0.8,
        ge=0.5,
        le=1.0,
        description="Minimum ratio of target cluster size (0.5-1.0). Higher = more balanced.",
    )
    
    # --- FLEET PARTITION parameters ---
    n_fleets: Optional[int] = Field(
        default=None,
        ge=2,
        le=10,
        description="Number of fleets for FLEET_PARTITION strategy (2-10). Only used when strategy contains 'FLEET'.",
    )

    visit_order_mode: str = Field(
        default="SORT",
        description="Visit ordering mode: SORT (fast) or TSP (optimal).",
    )
    enable_smoothing: bool = Field(
        default=False,
        description="Enable anti-confetti smoothing (KNN majority) for NATURAL strategy.",
    )
    smoothing_neighbors: int = Field(
        default=15,
        ge=3,
        le=50,
        description="KNN neighbors count for smoothing (3-50).",
    )

    # --- Legacy output fields (kept so other parts of the app don't break) ---
    lock_level: Optional[str] = Field(default=None, description="Legacy alias of admin_lock")
    split_dir: Optional[str] = Field(default=None, description="Legacy alias of split_direction (human-readable)")

    @field_validator("split_direction", mode="before")
    @classmethod
    def _normalize_split_direction(cls, v: Any) -> str:
        if v is None:
            return "VERTICAL"
        raw: str = str(v).strip().upper().replace("-", "_").replace(" ", "_")
        # Support legacy values, normalize to new values
        if raw in ("UTARA_SELATAN", "UTARA-SELATAN", "NORTH_SOUTH", "VERTICAL"):
            return "VERTICAL"
        if raw in ("TIMUR_BARAT", "TIMUR-BARAT", "EAST_WEST", "HORIZONTAL"):
            return "HORIZONTAL"
        # fall back to default for safety
        return "VERTICAL"

    @field_validator("admin_lock", mode="before")
    @classmethod
    def _normalize_admin_lock(cls, v: Any) -> str:
        if v is None:
            return "TOKO"
        raw: str = str(v).strip().upper()
        # Support legacy NONE, normalize to TOKO
        if raw in ("NONE", "BEBAS", "LEPAS", "TOKO"):
            return "TOKO"
        if raw in ("KELURAHAN",):
            return "KELURAHAN"
        if raw in ("KECAMATAN",):
            return "KECAMATAN"
        return "TOKO"

    @field_validator("lock_level", mode="before")
    @classmethod
    def _legacy_lock_level_passthrough(cls, v: Any) -> Optional[str]:
        # Allow legacy payloads to populate lock_level without breaking validation.
        return None if v is None else str(v)

    @field_validator("split_dir", mode="before")
    @classmethod
    def _legacy_split_dir_passthrough(cls, v: Any) -> Optional[str]:
        # Allow legacy payloads to populate split_dir without breaking validation.
        return None if v is None else str(v)


class PlanRequest(BaseModel):
    depo_id: str = Field(..., min_length=1, max_length=20, description="Depot ID (7 digits or 'ALL')")
    effective_date: Optional[str] = Field(None, max_length=10, description="Effective date (YYYY-MM-DD)")
    sales_teams: List[TeamConfig] = Field(..., min_items=1, max_items=50, description="Sales team configurations")
    work_days: int = Field(6, ge=1, le=7, description="Working days per week (1-7)")
    target_buffer_percent: int = Field(15, ge=0, le=100, description="Target buffer percentage (0-100)")
    engine_version: str = Field(
        default="CURRENT",
        description="Routing engine (CURRENT only; ignored, kept for API compatibility).",
    )
    job_id: Optional[str] = Field(None, description="Progress tracking job ID (generated by frontend)")
    # Note: optimize_route removed - TSP is now only available via /api/reoptimize-plan endpoint


class AdjustRequest(BaseModel):
    plan_id: str = Field(..., min_length=1, description="Plan ID (UUID)")
    customer_code: str = Field(..., min_length=1, max_length=50, description="Customer/store code")
    target_sales_name: str = Field(..., min_length=1, max_length=100, description="Target salesperson name")
    target_day: str = Field(..., min_length=1, max_length=20, description="Target day of week")
    target_pekan: str = Field(..., description="Target pekan: 'ganjil', 'genap', atau 'weekly'")


class AddStoreRequest(BaseModel):
    plan_id: str = Field(..., min_length=1, description="Plan ID (UUID)")
    customer_code: str = Field(..., min_length=1, max_length=50, description="Customer/store code")
    target_sales_name: str = Field(..., min_length=1, max_length=100, description="Target salesperson name")
    target_day: str = Field(..., min_length=1, max_length=20, description="Target day of week")
    target_pekan: str = Field(..., description="Target pekan: 'ganjil', 'genap', atau 'weekly'")


class RemoveStoreRequest(BaseModel):
    plan_id: str = Field(..., min_length=1, description="Plan ID (UUID)")
    customer_code: str = Field(..., min_length=1, max_length=50, description="Customer/store code to remove")


class SwapStoresRequest(BaseModel):
    plan_id: str = Field(..., min_length=1, description="Plan ID (UUID)")
    customer_code_1: str = Field(..., min_length=1, max_length=50, description="First store customer code")
    customer_code_2: str = Field(..., min_length=1, max_length=50, description="Second store customer code")


class CloneStoreRequest(BaseModel):
    plan_id: str = Field(..., min_length=1, description="Plan ID (UUID)")
    customer_code: str = Field(..., min_length=1, max_length=50, description="Source store customer code to clone")
    target_sales_name: str = Field(..., min_length=1, max_length=100, description="Target salesperson name for cloned store")
    target_day: str = Field(..., min_length=1, max_length=20, description="Target day of week for cloned store")
    target_pekan: str = Field(..., description="Target pekan for cloned store: 'ganjil', 'genap', atau 'weekly'")


class BulkFilter(BaseModel):
    kelurahan: Optional[str] = Field(None, max_length=100, description="Filter by kelurahan")
    kecamatan: Optional[str] = Field(None, max_length=100, description="Filter by kecamatan")
    day: Optional[str] = Field(None, max_length=20, description="Filter by day")
    sales: Optional[str] = Field(None, max_length=100, description="Filter by salesperson")
    pekan: Optional[str] = Field(None, max_length=20, description="Filter by pekan")


class BulkTarget(BaseModel):
    sales: Optional[str] = Field(None, max_length=100, description="Target salesperson")
    day: Optional[str] = Field(None, max_length=20, description="Target day")
    pekan: Optional[str] = Field(None, max_length=20, description="Target pekan")


class BulkAdjustRequest(BaseModel):
    plan_id: str
    source: BulkFilter
    target: BulkTarget


class AdjustmentItem(BaseModel):
    customer_code: str = Field(..., min_length=1, max_length=50, description="Customer/store code")
    sales_name: str = Field(..., min_length=1, max_length=100, description="Salesperson name")
    day: str = Field(..., min_length=1, max_length=20, description="Day of week")
    visit_ganjil: bool = Field(..., description="Visit on ganjil week")
    visit_genap: bool = Field(..., description="Visit on genap week")


class BatchSaveRequest(BaseModel):
    plan_id: str = Field(..., min_length=1, description="Plan ID (UUID)")
    adjustments: List[AdjustmentItem] = Field(..., min_items=1, max_items=10000, description="List of adjustments")


# --- TERRITORY ASSIGNMENT MODELS ---

class SlotAssignment(BaseModel):
    """Assignment of slot to routing plan"""
    slot_code: str  # e.g., "DEPO-TX2-01" (kode acak dari generated_routes)
    slot_id: str  # e.g., "1000681-250001" (slot_id dari master_slots)
    nik: Optional[str] = None  # NIK dari master_assignment (bisa NULL jika slot kosong)
    salesman_name: Optional[str] = None  # Nama dari master_employee (bisa NULL jika slot kosong)


class AssignSalesmanRequest(BaseModel):
    """Request to assign salesman to slots"""
    plan_id: str
    assignments: List[SlotAssignment]  # List of slot assignments

