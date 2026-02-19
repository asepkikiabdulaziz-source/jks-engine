# Script Migrate dari Assignment

Script standalone untuk migrate employee dari `master_assignment` ke Supabase Auth.

## Fitur

- ✅ **Dua mode source data:**
  - Default: Query dari `master_assignment` yang aktif (`is_active = True`)
  - `--all-employees`: Query **semua** employee dari `master_employee` (termasuk yang tidak ada assignment)
- ✅ **Tidak ada batasan jumlah user** - bisa handle unlimited users (1000, 2000, 5000, dll)
- ✅ Batch processing otomatis (500 NIK per batch untuk query database)
- ✅ Progress logging setiap 50 user atau 10%
- ✅ Dry run mode untuk simulasi
- ✅ Force reset option
- ✅ Error handling yang robust
- ✅ Summary report setelah migration

## Prerequisites

1. Python 3.8+
2. Dependencies:
   ```bash
   pip install supabase passlib python-dotenv
   ```
3. File `.env` di root project dengan:
   - `SUPABASE_URL`
   - `SUPABASE_SERVICE_ROLE_KEY` (atau `SUPABASE_SERVICE_KEY`)

## Cara Penggunaan

### 1. Dry Run (Simulasi)

Test dulu tanpa migrate:

```bash
python scripts/migrate_from_assignment.py --dry-run
```

### 2. Live Migration

Migrate semua employee dari assignment:

```bash
python scripts/migrate_from_assignment.py
```

Script akan:
1. Query semua NIK dari `master_assignment` yang aktif
2. Generate random password (atau gunakan password yang diberikan)
3. Minta konfirmasi sebelum migrate
4. Migrate semua employee
5. Tampilkan summary

### 3. Dengan Password Custom

```bash
python scripts/migrate_from_assignment.py --password "MySecurePassword123"
```

### 4. Force Reset (Reset password meskipun sudah migrated)

```bash
python scripts/migrate_from_assignment.py --force-reset
```

### 5. Migrate Semua Employee (Bukan Hanya yang Ada di Assignment)

Jika Anda ingin migrate **semua employee** dari `master_employee`, bukan hanya yang ada di assignment:

```bash
python scripts/migrate_from_assignment.py --all-employees
```

Ini akan migrate **semua user** di database, termasuk yang tidak punya assignment aktif.

### 6. Kombinasi Options

```bash
python scripts/migrate_from_assignment.py --dry-run --force-reset --password "Test123" --all-employees
```

## Output

Script akan menampilkan:

1. **Progress Logging**: Setiap 50 user atau 10% progress
2. **Summary Report**:
   - Total employees
   - Success count
   - Already migrated count
   - Error count
   - List errors (jika ada)
   - Default password yang digunakan

## Contoh Output

```
======================================================================
🚀 MASS MIGRATION SCRIPT - From master_assignment
======================================================================
Mode: LIVE MIGRATION
Force Reset: False
Timestamp: 2024-01-15 10:30:00
======================================================================

🔌 Connecting to Supabase...
✅ Connected to Supabase

📋 Step 1: Querying NIK dari master_assignment...
✅ Ditemukan 2000 unique NIK dari 2000 assignment aktif

📋 Step 2: Querying employee data untuk 2000 NIK...
   Batch 1/4: 500 NIKs... ✅ 500 employees
   Batch 2/4: 500 NIKs... ✅ 500 employees
   Batch 3/4: 500 NIKs... ✅ 500 employees
   Batch 4/4: 500 NIKs... ✅ 500 employees

✅ Total 2000 employees ditemukan

🔑 Generated random password: aB3xY9mK2pQ7
   ⚠️  SIMPAN PASSWORD INI! Password ini akan digunakan untuk semua user.

⚠️  Lanjutkan migration? (yes/no): yes

🔄 Starting migration untuk 2000 employees...
----------------------------------------------------------------------
Progress: 50/2000 (2.5%) - Processing NIK001...
Progress: 100/2000 (5.0%) - Processing NIK002...
...
Progress: 2000/2000 (100.0%) - Processing NIK2000...

======================================================================
📊 MIGRATION SUMMARY
======================================================================
Total:        2000
Success:      1950 ✅
Already:      30 ⏭️
Errors:       20 ❌

❌ Errors:
   - NIK123 (John Doe): Email tidak ditemukan
   - NIK456 (Jane Smith): User sudah ada tapi tidak bisa diambil ID-nya

🔑 Default Password: aB3xY9mK2pQ7
   ⚠️  SIMPAN PASSWORD INI!

✅ Migration selesai!
======================================================================
```

## Catatan Penting

1. **Password**: Script akan generate random password jika tidak diberikan. **SIMPAN PASSWORD INI!** Password ini digunakan untuk semua user yang di-migrate.

2. **Dry Run**: Selalu test dengan `--dry-run` dulu sebelum live migration.

3. **Force Reset**: Hati-hati dengan `--force-reset`, ini akan reset password untuk user yang sudah migrated.

4. **Error Handling**: Script akan continue meskipun ada error individual. Check summary untuk melihat error details.

5. **Large Batch**: Script **tidak ada batasan jumlah user**. Untuk 1000+ users, migration bisa memakan waktu:
   - 1000 users: ~5-10 menit
   - 2000 users: ~10-20 menit
   - 5000 users: ~25-50 menit
   
   Waktu tergantung network dan Supabase rate limit. Progress akan ditampilkan setiap 50 user atau 10%.

## Troubleshooting

### Error: "SUPABASE_URL tidak ditemukan"
- Pastikan file `.env` ada di root project
- Pastikan `SUPABASE_URL` sudah di-set di `.env`

### Error: "SUPABASE_SERVICE_ROLE_KEY tidak ditemukan"
- Pastikan `SUPABASE_SERVICE_ROLE_KEY` atau `SUPABASE_SERVICE_KEY` sudah di-set di `.env`
- Service role key diperlukan untuk create/update user di Supabase Auth

### Error: "Missing dependency"
- Install dependencies: `pip install supabase passlib python-dotenv`

### Migration lambat
- Normal untuk 1000+ users (tidak ada batasan, bisa handle unlimited)
- Progress akan ditampilkan setiap 50 user atau 10%
- Pastikan network connection stabil
- Batch processing otomatis (500 NIK per batch)

## Security Notes

- Script ini **bypass authentication** - hanya untuk admin/internal use
- Jangan commit file `.env` ke git
- Simpan password dengan aman setelah migration
- Gunakan `--dry-run` untuk test sebelum live migration
