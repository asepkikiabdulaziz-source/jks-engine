"""
Application Constants
Centralized definition of constants to avoid magic numbers and improve maintainability.
"""

# ========================================
# GEOGRAPHIC CONSTANTS
# ========================================
KM_PER_DEGREE = 111.0       # Average km per degree (lat/long)
EARTH_RADIUS_KM = 6371.0    # Earth radius in kilometers
METERS_PER_KM = 1000        # Meter conversion factor
BEARING_NORMALIZE = 360     # Bearing normalization (degrees)

# ========================================
# CLUSTERING & ROUTING
# ========================================
KMEANS_RANDOM_STATE = 42

# Sales Cluster Balance Ratios
SALES_CLUSTER_MIN_RATIO = 0.7   # Min 70% of average per sales
SALES_CLUSTER_MAX_RATIO = 1.3   # Max 130% of average per sales

# Day Cluster Balance Ratios (Bi-weekly)
DAY_CLUSTER_MIN_RATIO = 0.4     # Min 40% for bi-weekly split
DAY_CLUSTER_MAX_RATIO = 0.6     # Max 60% for bi-weekly split

# Balance Ratio Defaults (Team Config)
DEFAULT_BALANCE_RATIO = 0.8
MIN_BALANCE_RATIO = 0.0  # Allow 0% (Unconstrained/Natural)
MAX_BALANCE_RATIO = 1.0
SYMMETRIC_RATIO_BASE = 2.0      # Used to calculate max_ratio: (2.0 - min_ratio)

# Traffic Strategy Constraints
TRAFFIC_MAX_CAPACITY_MULTIPLIER = 1.1  # Max 10% deviation allowed (1.1x average load)

# Blocking Strategy Weights
BLOCKING_DOMINANT_WEIGHT = 1000.0  # Weight for dominant dimension
BLOCKING_SECONDARY_WEIGHT = 1.0    # Weight for secondary dimension

# ========================================
# DEFAULTS
# ========================================
DEFAULT_SALES_NAME = "SALES"
AdminLockStrategy = "TOKO"  # Default if not specified

# ========================================
# UI & DISPLAY
# ========================================
DAY_NAMES = {
    0: 'Senin', 1: 'Selasa', 2: 'Rabu', 
    3: 'Kamis', 4: 'Jumat', 5: 'Sabtu', 6: 'Minggu'
}
