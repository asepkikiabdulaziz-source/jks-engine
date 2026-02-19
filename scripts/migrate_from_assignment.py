#!/usr/bin/env python3
"""
Script Standalone untuk Migrate Employee dari master_assignment ke Supabase Auth
Bypass authentication - langsung query dari database

Usage:
    python scripts/migrate_from_assignment.py [--dry-run] [--force-reset] [--password PASSWORD] [--all-employees]

Options:
    --dry-run          : Hanya cek tanpa migrate (simulasi)
    --force-reset      : Force reset password meskipun sudah migrated
    --password PASSWORD: Default password untuk semua user (optional, akan generate random jika tidak ada)
    --all-employees    : Migrate semua employee dari master_employee (default: hanya yang ada di assignment aktif)
"""

import os
import sys
import argparse
import secrets
import string
import warnings
from typing import List, Dict, Any, Optional
from datetime import datetime
from pathlib import Path

# Add parent directory to path untuk import app modules
sys.path.insert(0, str(Path(__file__).parent.parent))

try:
    from supabase import create_client
    from passlib.context import CryptContext
except ImportError as e:
    print(f"❌ Error: Missing dependency. Install dengan: pip install supabase passlib")
    print(f"   Error detail: {e}")
    sys.exit(1)

# Load environment variables
from dotenv import load_dotenv
load_dotenv()

# ========================================
# CONFIGURATION
# ========================================

SUPABASE_URL = os.getenv("SUPABASE_URL")
SUPABASE_SERVICE_KEY = os.getenv("SUPABASE_SERVICE_ROLE_KEY") or os.getenv("SUPABASE_SERVICE_KEY")

if not SUPABASE_URL:
    print("❌ Error: SUPABASE_URL tidak ditemukan di .env")
    sys.exit(1)

if not SUPABASE_SERVICE_KEY:
    print("❌ Error: SUPABASE_SERVICE_ROLE_KEY tidak ditemukan di .env")
    sys.exit(1)

# Password hashing
# Suppress bcrypt version warning (known issue dengan passlib 1.7.4)
# Warning ini tidak critical dan tidak mempengaruhi fungsionalitas
warnings.filterwarnings("ignore", message=".*bcrypt.*")
warnings.filterwarnings("ignore", message=".*__about__.*")
warnings.filterwarnings("ignore", category=UserWarning, module="passlib")

# Suppress stderr untuk passlib internal errors (tidak critical)
import logging
logging.getLogger("passlib").setLevel(logging.ERROR)

try:
    # Primary initialization with standard configuration
    pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")
except Exception as e:
    # Fallback: Use minimal configuration without deprecated schemes
    print(f"⚠️  Warning: Error initializing CryptContext with standard config: {e}")
    print("   Trying minimal config...")
    try:
        pwd_context = CryptContext(schemes=["bcrypt"], deprecated=[])
    except Exception as fallback_error:
        print(f"❌ CRITICAL: Failed to initialize CryptContext: {fallback_error}")
        sys.exit(1)

def get_password_hash(password: str) -> str:
    """Hash password menggunakan bcrypt"""
    try:
        return pwd_context.hash(password)
    except Exception as e:
        print(f"❌ Error hashing password: {e}")
        raise

def generate_random_password(length: int = 12) -> str:
    """Generate random password"""
    alphabet = string.ascii_letters + string.digits
    return ''.join(secrets.choice(alphabet) for _ in range(length))

# ========================================
# MAIN MIGRATION LOGIC
# ========================================

def get_assigned_niks(supabase_client, from_assignment: bool = True) -> List[str]:
    """
    Query NIK dari master_assignment (aktif) atau semua NIK dari master_employee.
    
    Args:
        from_assignment: Jika True, ambil dari master_assignment (is_active=True)
                        Jika False, ambil semua dari master_employee
    
    Returns:
        List of unique NIKs
    """
    if from_assignment:
        print("\n📋 Step 1: Querying NIK dari master_assignment (aktif)...")
        
        try:
            # Query semua assignment yang aktif dengan pagination (Supabase limit ~1000 per query)
            all_assignments = []
            offset = 0
            limit = 1000
            
            while True:
                assignments_res = supabase_client.table("master_assignment").select("nik").eq("is_active", True).range(offset, offset + limit - 1).execute()
                
                if not assignments_res.data:
                    break
                
                all_assignments.extend(assignments_res.data)
                
                print(f"   Batch: {len(assignments_res.data)} assignments (total: {len(all_assignments)})...", end=" ", flush=True)
                
                if len(assignments_res.data) < limit:
                    break
                
                offset += limit
            
            if not all_assignments:
                print("\n⚠️  Tidak ada assignment aktif ditemukan")
                return []
            
            # Get unique NIKs
            niks = list(set([a.get("nik") for a in all_assignments if a.get("nik")]))
            print(f"\n✅ Ditemukan {len(niks)} unique NIK dari {len(all_assignments)} assignment aktif")
            
            return niks
        
        except Exception as e:
            print(f"❌ Error querying master_assignment: {e}")
            raise
    else:
        print("\n📋 Step 1: Querying semua NIK dari master_employee...")
        
        try:
            # Query semua employee dengan pagination (Supabase limit ~1000 per query)
            all_niks = []
            offset = 0
            limit = 1000
            
            while True:
                employees_res = supabase_client.table("master_employee").select("nik").range(offset, offset + limit - 1).execute()
                
                if not employees_res.data:
                    break
                
                batch_niks = [e.get("nik") for e in employees_res.data if e.get("nik")]
                all_niks.extend(batch_niks)
                
                print(f"   Batch: {len(batch_niks)} NIKs (total: {len(all_niks)})...", end=" ", flush=True)
                
                if len(employees_res.data) < limit:
                    break
                
                offset += limit
            
            print(f"\n✅ Ditemukan {len(all_niks)} total NIK dari master_employee")
            return all_niks
        
        except Exception as e:
            print(f"❌ Error querying master_employee: {e}")
            raise

def get_employees_data(supabase_client, niks: List[str]) -> List[Dict[str, Any]]:
    """
    Query employee data dari master_employee untuk NIK yang diberikan.
    Batch processing untuk handle large list.
    
    Args:
        supabase_client: Supabase client
        niks: List of NIKs
        
    Returns:
        List of employee data
    """
    print(f"\n📋 Step 2: Querying employee data untuk {len(niks)} NIK...")
    
    BATCH_SIZE = 500  # Supabase limit untuk IN clause
    all_employees = []
    
    for i in range(0, len(niks), BATCH_SIZE):
        batch_niks = niks[i:i + BATCH_SIZE]
        batch_num = i // BATCH_SIZE + 1
        total_batches = (len(niks) + BATCH_SIZE - 1) // BATCH_SIZE
        
        print(f"   Batch {batch_num}/{total_batches}: {len(batch_niks)} NIKs...", end=" ", flush=True)
        
        try:
            employees_res = supabase_client.table("master_employee").select(
                "nik, full_name, email, auth_migrated, auth_user_id"
            ).in_("nik", batch_niks).execute()
            
            if employees_res.data:
                all_employees.extend(employees_res.data)
                print(f"✅ {len(employees_res.data)} employees")
            else:
                print("⚠️  Tidak ada data")
        
        except Exception as e:
            print(f"❌ Error: {e}")
            # Continue dengan batch berikutnya
    
    print(f"\n✅ Total {len(all_employees)} employees ditemukan")
    return all_employees

def migrate_employee(
    supabase_client,
    admin_supabase,
    emp: Dict[str, Any],
    default_password: str,
    force_reset: bool,
    dry_run: bool
) -> Dict[str, Any]:
    """
    Migrate satu employee ke Supabase Auth.
    
    Returns:
        Dict dengan status migration
    """
    nik = emp.get('nik')
    email = emp.get('email')
    full_name = emp.get('full_name', 'Unknown')
    auth_user_id = emp.get('auth_user_id')
    auth_migrated = emp.get('auth_migrated', False)
    
    result = {
        'nik': nik,
        'email': email or '',
        'full_name': full_name,
        'status': 'error',
        'auth_user_id': None,
        'error_message': None
    }
    
    # Check email
    if not email:
        result['error_message'] = "Email tidak ditemukan"
        return result
    
    # Skip jika sudah migrated dan tidak force reset
    if auth_migrated and auth_user_id and not force_reset:
        result['status'] = 'already_migrated'
        result['auth_user_id'] = auth_user_id
        return result
    
    if dry_run:
        result['status'] = 'success'
        result['auth_user_id'] = auth_user_id
        return result
    
    try:
        # Step 1: Update password di master_employee
        hashed_password = get_password_hash(default_password)
        supabase_client.table("master_employee").update({
            "password_text": hashed_password
        }).eq("nik", nik).execute()
        
        # Step 2: Create/Update di Supabase Auth
        if auth_user_id:
            # Update existing user
            admin_supabase.auth.admin.update_user_by_id(
                auth_user_id,
                {"password": default_password}
            )
            result['status'] = 'success'
            result['auth_user_id'] = auth_user_id
        else:
            # Create new user
            auth_response = admin_supabase.auth.admin.create_user({
                "email": email,
                "password": default_password,
                "email_confirm": True,
                "user_metadata": {
                    "full_name": full_name,
                    "nik": nik
                }
            })
            
            if auth_response.user:
                new_auth_user_id = auth_response.user.id
                # Update master_employee dengan auth_user_id
                supabase_client.table("master_employee").update({
                    "auth_user_id": new_auth_user_id,
                    "auth_migrated": True
                }).eq("nik", nik).execute()
                
                result['status'] = 'success'
                result['auth_user_id'] = new_auth_user_id
            else:
                result['error_message'] = "Gagal membuat user di Supabase Auth (response tidak mengandung user)"
    
    except Exception as e:
        error_msg = str(e)
        result['error_message'] = error_msg
        
        # Handle "already exists" error
        # Note: list_users() juga punya limit, tapi ini hanya fallback untuk error handling
        # Jika user sudah ada, kita coba cari dengan pagination
        if "already registered" in error_msg.lower() or "already exists" in error_msg.lower():
            try:
                # Try to find user dengan pagination (Supabase Auth list_users limit ~1000)
                page = 0
                per_page = 1000
                found = False
                
                while not found:
                    users_list = admin_supabase.auth.admin.list_users(page=page, per_page=per_page)
                    
                    if not users_list.users:
                        break
                    
                    for user in users_list.users:
                        if user.email == email:
                            existing_auth_user_id = user.id
                            supabase_client.table("master_employee").update({
                                "auth_user_id": existing_auth_user_id,
                                "auth_migrated": True
                            }).eq("nik", nik).execute()
                            
                            result['status'] = 'success'
                            result['auth_user_id'] = existing_auth_user_id
                            result['error_message'] = None
                            found = True
                            break
                    
                    # If we got less than per_page, we've reached the end
                    if len(users_list.users) < per_page:
                        break
                    
                    page += 1
                    
                    # Safety limit
                    if page > 100:  # Max 100k users
                        break
            except Exception:
                pass
    
    return result

def main():
    """Main function"""
    parser = argparse.ArgumentParser(
        description="Migrate employees dari master_assignment ke Supabase Auth"
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Dry run mode - hanya cek tanpa migrate"
    )
    parser.add_argument(
        "--force-reset",
        action="store_true",
        help="Force reset password meskipun sudah migrated"
    )
    parser.add_argument(
        "--password",
        type=str,
        default=None,
        help="Default password untuk semua user (optional, akan generate random jika tidak ada)"
    )
    parser.add_argument(
        "--all-employees",
        action="store_true",
        help="Migrate semua employee dari master_employee (bukan hanya yang ada di assignment)"
    )
    
    args = parser.parse_args()
    
    print("=" * 70)
    print("🚀 MASS MIGRATION SCRIPT")
    print("=" * 70)
    print(f"Source: {'master_employee (SEMUA)' if args.all_employees else 'master_assignment (aktif)'}")
    print(f"Mode: {'DRY RUN (simulasi)' if args.dry_run else 'LIVE MIGRATION'}")
    print(f"Force Reset: {args.force_reset}")
    print(f"Timestamp: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print("=" * 70)
    
    # Initialize Supabase clients
    print("\n🔌 Connecting to Supabase...")
    try:
        supabase_client = create_client(SUPABASE_URL, SUPABASE_SERVICE_KEY)
        admin_supabase = create_client(SUPABASE_URL, SUPABASE_SERVICE_KEY)
        print("✅ Connected to Supabase")
    except Exception as e:
        print(f"❌ Error connecting to Supabase: {e}")
        sys.exit(1)
    
    # Step 1: Get all NIKs (from assignment or all employees)
    niks = get_assigned_niks(supabase_client, from_assignment=not args.all_employees)
    if not niks:
        print("\n⚠️  Tidak ada NIK untuk di-migrate. Exiting.")
        sys.exit(0)
    
    # Step 2: Get employee data
    employees = get_employees_data(supabase_client, niks)
    if not employees:
        print("\n⚠️  Tidak ada employee data ditemukan. Exiting.")
        sys.exit(0)
    
    # Step 3: Generate default password
    if args.password:
        default_password = args.password
        print(f"\n🔑 Using provided password (length: {len(default_password)})")
    else:
        default_password = generate_random_password(12)
        print(f"\n🔑 Generated random password: {default_password}")
        print("   ⚠️  SIMPAN PASSWORD INI! Password ini akan digunakan untuk semua user.")
    
    if not args.dry_run:
        confirm = input("\n⚠️  Lanjutkan migration? (yes/no): ")
        if confirm.lower() != "yes":
            print("❌ Migration dibatalkan.")
            sys.exit(0)
    
    # Step 4: Migrate all employees
    print(f"\n🔄 Starting migration untuk {len(employees)} employees...")
    print("-" * 70)
    
    results = []
    total = len(employees)
    
    for idx, emp in enumerate(employees, 1):
        # Progress logging
        if idx % 50 == 0 or idx % max(1, total // 10) == 0:
            progress_pct = (idx / total * 100) if total > 0 else 0
            print(f"Progress: {idx}/{total} ({progress_pct:.1f}%) - Processing {emp.get('nik')}...")
        
        result = migrate_employee(
            supabase_client,
            admin_supabase,
            emp,
            default_password,
            args.force_reset,
            args.dry_run
        )
        results.append(result)
    
    # Step 5: Summary
    print("\n" + "=" * 70)
    print("📊 MIGRATION SUMMARY")
    print("=" * 70)
    
    success_count = sum(1 for r in results if r['status'] == 'success')
    already_migrated_count = sum(1 for r in results if r['status'] == 'already_migrated')
    error_count = sum(1 for r in results if r['status'] == 'error')
    
    print(f"Total:        {len(results)}")
    print(f"Success:     {success_count} ✅")
    print(f"Already:     {already_migrated_count} ⏭️")
    print(f"Errors:      {error_count} ❌")
    
    if error_count > 0:
        print("\n❌ Errors:")
        for r in results:
            if r['status'] == 'error':
                print(f"   - {r['nik']} ({r['full_name']}): {r['error_message']}")
    
    if not args.dry_run:
        print(f"\n🔑 Default Password: {default_password}")
        print("   ⚠️  SIMPAN PASSWORD INI!")
    
    print("\n✅ Migration selesai!")
    print("=" * 70)

if __name__ == "__main__":
    main()
