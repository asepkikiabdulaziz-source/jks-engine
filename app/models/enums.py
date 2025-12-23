"""
Enums for JKS Backend API

This module contains all enum definitions used across the application.
Using Enums provides:
- Type safety
- Better IDE autocomplete
- Clear documentation of valid values
- Easier refactoring
"""

from enum import Enum


class SplitDirection(str, Enum):
    """
    Direction for BLOCKING strategy route splitting.
    
    Determines which axis (latitude/longitude) is dominant for territorial division:
    - VERTICAL: Split vertically (latitude-dominant)
    - HORIZONTAL: Split horizontally (longitude-dominant)
    
    Usage in engine.py:
        if team.split_dir == SplitDirection.VERTICAL:
            # Vertical split
        elif team.split_dir == SplitDirection.HORIZONTAL:
            # Horizontal split
    """
    VERTICAL = "VERTICAL"    # Vertical split (latitude-dominant)
    HORIZONTAL = "HORIZONTAL"  # Horizontal split (longitude-dominant)
    
    # Legacy support (backward compatibility)
    NORTH_SOUTH = "VERTICAL"  # Alias for VERTICAL
    EAST_WEST = "HORIZONTAL"  # Alias for HORIZONTAL
    
    @classmethod
    def is_valid(cls, value: str) -> bool:
        """Check if a string value is a valid SplitDirection"""
        return value in [direction.value for direction in cls]
    
    @classmethod
    def get_all_values(cls) -> list:
        """Get list of all valid SplitDirection values"""
        return [direction.value for direction in cls]


class AdminLock(str, Enum):
    """
    Administrative lock for "super-dot" grouping.

    - TOKO: No admin lock (stores can be split across sales freely)
    - KELURAHAN: Lock by kelurahan (stores in same kelurahan must stay together)
    - KECAMATAN: Lock by kecamatan (stores in same kecamatan must stay together)
    """
    TOKO = "TOKO"
    KELURAHAN = "KELURAHAN"
    KECAMATAN = "KECAMATAN"
    
    # Legacy support (backward compatibility)
    NONE = "TOKO"  # Alias for TOKO


class UserRole(str, Enum):
    """
    User roles for authentication and authorization.
    
    Hierarchy (highest to lowest):
    - ADMIN (SUPERADMIN): Full access, can switch regions/depos
    - MANAGER (RBM): Regional manager, can switch depos within region
    - SPV: Supervisor, access based on position type
      - DEPO_FULL: Fixed to one depo
      - TEAM_HIERARCHY: Can access multiple assigned depos (read-only)
    - SALESMAN: Field sales, mobile app user
    """
    ADMIN = "ADMIN"
    MANAGER = "MANAGER"
    SPV = "SPV"
    SALESMAN = "SALESMAN"


class PositionType(str, Enum):
    """
    Position types (structural_role) in organizational hierarchy.
    
    Determines user's scope and permissions:
    - MANAGER: Regional manager (RBM)
    - SPV_DEPO_FULL: SPV with full control of one depo
    - SPV_TEAM_HIERARCHY: SPV with read-only access to multiple depos
    """
    MANAGER = "MANAGER"
    SPV_DEPO_FULL = "SPV DEPO_FULL"
    SPV_TEAM_HIERARCHY = "SPV TEAM_HIERARCHY"


class RoutingStrategy(str, Enum):
    """
    Route planning strategies.
    
    Each strategy uses different clustering algorithms:
    - NATURAL: Distance-only clustering (no directional bias)
    - BLOCKING: Directional clustering (Vertical or Horizontal split)
    - CROSSDOCK: Proximity-to-depot / logistics-style grouping (placeholder)
    - SECTOR: Sector-based slices from depot (bearing-based)
      - SECTOR SEQUENTIAL: Sequential slice assignment
      - SECTOR ALTERNATING: Alternating slice assignment
    """
    NATURAL = "NATURAL"
    BLOCKING = "BLOCKING"
    CROSSDOCK = "CROSSDOCK"
    SECTOR = "SECTOR"
    
    # Legacy support (backward compatibility)
    PIZZA = "SECTOR"  # Alias for SECTOR


class EngineVersion(str, Enum):
    """
    Routing engine versions.
    
    - CURRENT: Production engine (default, stable)
    - NEXT: Experimental/backup engine (for testing and research)
    """
    CURRENT = "CURRENT"
    NEXT = "NEXT"
    
    @classmethod
    def is_valid(cls, value: str) -> bool:
        """Check if a string value is a valid EngineVersion"""
        return value in [version.value for version in cls]
    
    @classmethod
    def get_all_values(cls) -> list:
        """Get list of all valid EngineVersion values"""
        return [version.value for version in cls]


# Export all enums for easy import
__all__ = [
    'SplitDirection',
    'AdminLock',
    'UserRole', 
    'PositionType',
    'RoutingStrategy',
    'EngineVersion'
]

