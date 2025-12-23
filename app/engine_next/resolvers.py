from __future__ import annotations

from typing import Any, Literal, Tuple

from app.models.enums import SplitDirection


VisitOrderMode = Literal["SORT", "TSP"]


def clamp_float(value: Any, default: float, lo: float, hi: float) -> float:
    try:
        raw: float = float(value)
    except Exception:
        raw = default
    return max(lo, min(hi, raw))


def resolve_balance_ratio(team: Any) -> float:
    return clamp_float(getattr(team, "balance_ratio", 0.8), 0.8, 0.5, 1.0)


def resolve_admin_lock(team: Any) -> str:
    raw: Any = getattr(team, "admin_lock", None)
    if raw is None:
        raw = getattr(team, "lock_level", None)
    s: str = str(raw or "TOKO").strip().upper()
    # Support legacy NONE, map to TOKO
    if s == "NONE":
        s = "TOKO"
    return s if s in ("TOKO", "KELURAHAN", "KECAMATAN") else "TOKO"


def resolve_split_dir_value(team: Any) -> str:
    """
    Map split direction to legacy values used in current engine:
    - NORTH_SOUTH -> "Utara-Selatan"
    - EAST_WEST -> "Timur-Barat"
    """
    raw: Any = getattr(team, "split_direction", None)
    if raw is None:
        raw = getattr(team, "split_dir", None)

    s: str = str(raw or "VERTICAL").strip().upper().replace("-", "_").replace(" ", "_")
    if s in ("EAST_WEST", "TIMUR_BARAT", "TIMUR-BARAT", "HORIZONTAL"):
        return SplitDirection.HORIZONTAL.value
    if s in ("UTARA_SELATAN", "UTARA-SELATAN", "NORTH_SOUTH", "VERTICAL"):
        return SplitDirection.VERTICAL.value
    return SplitDirection.VERTICAL.value


def resolve_visit_order_mode(team: Any) -> VisitOrderMode:
    raw: Any = getattr(team, "visit_order_mode", None)
    s: str = str(raw or "SORT").strip().upper()
    return "TSP" if s == "TSP" else "SORT"


def resolve_smoothing(team: Any) -> Tuple[bool, int]:
    enabled_raw: Any = getattr(team, "enable_smoothing", False)
    enabled: bool = bool(enabled_raw)
    try:
        k: int = int(getattr(team, "smoothing_neighbors", 15) or 15)
    except Exception:
        k = 15
    k = max(3, min(50, k))
    return enabled, k


