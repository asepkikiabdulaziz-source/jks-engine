"""
Engine NEXT (Backup Engine)

Purpose:
- Provide a comprehensive, modular routing engine without touching `app/engine.py`.
- Input signature and output shape MUST match the current production engine:
  `process_sales_team_routes(df_pool, df_master, depo_id, depo_lat, depo_lon, plan_id, team, work_days, target_buffer_percent)`
  -> (route_rows, df_debug)

Design rules:
- SECURITY FIRST: no secrets
- ROBUSTNESS: heavy ops wrapped in try/except, log errors to app logger
- MODULAR: keep functions small (<50 lines)
- TYPE HINTING: provide type hints
"""

from .core import process_sales_team_routes_next

__all__ = ["process_sales_team_routes_next"]


