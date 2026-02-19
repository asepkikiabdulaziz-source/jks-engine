#!/usr/bin/env python3
"""
Pre-deploy verification script.
Jalankan dari root project: python scripts/pre_deploy_check.py
"""
import os
import sys

# Load .env if exists (pydantic-settings loads it when importing app, but we check env first)
if os.path.isfile(".env"):
    try:
        from dotenv import load_dotenv
        load_dotenv()
    except ImportError:
        pass

def check(name, condition, msg_ok="OK", msg_fail="FAIL"):
    status = msg_ok if condition else msg_fail
    symbol = "✓" if condition else "✗"
    print(f"  {symbol} {name}: {status}")
    return condition

def main():
    print("=== Pre-Deploy Check ===\n")
    all_ok = True

    # 1. Env vars
    print("1. Environment variables:")
    required = ["SUPABASE_URL", "SUPABASE_ANON_KEY", "SUPABASE_SERVICE_ROLE_KEY", "SECRET_KEY"]
    for var in required:
        val = os.environ.get(var)
        all_ok &= check(var, bool(val and len(str(val).strip()) > 5))

    # 2. dist/
    print("\n2. Frontend build:")
    dist_exists = os.path.isdir("dist")
    dist_assets = os.path.isdir("dist/assets") if dist_exists else False
    dashboard = os.path.isfile("dist/dashboard.html") if dist_exists else False
    all_ok &= check("dist/", dist_exists)
    all_ok &= check("dist/assets/", dist_assets)
    all_ok &= check("dist/dashboard.html", dashboard)

    # 3. Config load
    print("\n3. Config:")
    try:
        from app.core.config import settings
        all_ok &= check("Settings load", True)
        all_ok &= check("CORS origins", len(settings.cors_origins_list) > 0)
    except Exception as e:
        all_ok &= check("Settings load", False, msg_fail=str(e)[:50])

    # 4. Supabase (optional, needs network)
    print("\n4. Supabase connection (optional):")
    try:
        from app.core.supabase_singleton import get_supabase
        s = get_supabase()
        r = s.table("master_regions").select("region_id").limit(1).execute() if s else None
        all_ok &= check("Supabase query", bool(r and r.data), msg_fail="Skip if DB empty")
    except Exception as e:
        check("Supabase", False, msg_fail=str(e)[:60])

    print("\n" + ("=== All critical checks passed ===" if all_ok else "=== Some checks failed ==="))
    return 0 if all_ok else 1

if __name__ == "__main__":
    sys.exit(main())
