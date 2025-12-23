# Script untuk membersihkan file tidak relevan sebelum upload ke GitHub
# Usage: .\cleanup_for_github.ps1

Write-Host "Membersihkan file tidak relevan untuk GitHub..." -ForegroundColor Cyan

# Folder untuk file yang dipindah
$internalDocs = "docs\internal"
$migrationSQL = "migrations\sql"

# Pastikan folder ada
if (-not (Test-Path $internalDocs)) { New-Item -ItemType Directory -Path $internalDocs -Force | Out-Null }
if (-not (Test-Path $migrationSQL)) { New-Item -ItemType Directory -Path $migrationSQL -Force | Out-Null }

Write-Host ""
Write-Host "Memindahkan file SQL migration ke migrations/sql/..." -ForegroundColor Yellow

# File SQL migration
$sqlFiles = @(
    "CHECK_STRUKTUR_MASTER_SLOTS_SAAT_INI.sql",
    "CREATE_TABLE_MASTER_SLOTS_FINAL.sql",
    "CREATE_TABLE_MASTER_SLOTS_HISTORY_FINAL.sql",
    "CREATE_TABLE_MASTER_SLOTS_SIMPLE.sql",
    "CREATE_VIEW_AUTH_SESSION_FINAL.sql",
    "DROP_MASTER_ASSIGNMENT_HISTORY.sql",
    "DROP_MASTER_SLOTS_HISTORY.sql",
    "FIX_NULL_DEPO_ID.sql",
    "MIGRATION_ADD_EFFECTIVE_DATE_TO_MASTER_SLOTS_FOR_FUTURE_CHANGES.sql",
    "MIGRATION_ADD_EFFECTIVE_DATE_TO_MASTER_SLOTS.sql",
    "MIGRATION_ADD_REGION_BRANCH_TO_MASTER_SLOTS.sql",
    "MIGRATION_ADD_UPDATED_AT_TO_MASTER_SLOTS.sql",
    "MIGRATION_CREATE_ASSIGNMENT_HISTORY_TABLE.sql",
    "MIGRATION_CREATE_SLOT_HISTORY_TABLE.sql",
    "MIGRATION_MASTER_SLOTS_TO_BE_STRUCTURE.sql",
    "MIGRATION_UPDATE_VIEW_AUTH_SESSION.sql",
    "RECREATE_VIEW_AUTH_SESSION.sql",
    "STEP3_LANGKAH_DEMI_LANGKAH.sql",
    "STEP4_LANGKAH_DEMI_LANGKAH.sql",
    "STEP4_RUN_DIRECT.sql",
    "STEP5_GET_VIEW_DEFINITION.sql",
    "STEP5_RUN_DIRECT.sql",
    "STEP5_VIEW_AUTH_SESSION_FINAL.sql",
    "STRUKTUR_TABEL_MASTER_SLOTS_FINAL.sql",
    "UPDATE_NULL_DEPO_ID_COLUMN.sql",
    "UPDATE_REGION_BRANCH_AUTO.sql",
    "UPDATE_REGION_BRANCH_FROM_DEPO_COMPLETE.sql",
    "UPDATE_REGION_BRANCH_FROM_DEPO.sql",
    "UPDATE_REGION_BRANCH_SAFE.sql",
    "UPDATE_REGION_BRANCH_VIA_BRANCHES.sql",
    "UPDATE_VIEW_AUTH_SESSION_WITH_EFFECTIVE_DATE.sql",
    "UPDATE_VIEW_AUTH_SESSION_WITH_END_DATE.sql",
    "URUTAN_MIGRATION.sql",
    "VALIDASI_STRUKTUR_MASTER_SLOTS.sql",
    "VALIDATE_SLOT_DEPO_CONSISTENCY.sql",
    "VIEW_AUTH_SESSION_FINAL_CORRECT.sql",
    "VIEW_AUTH_SESSION_SIMPLE_FOR_LOGIN.sql",
    "VIEW_AUTH_SESSION_WITHOUT_SLOT_EFFECTIVE_DATE_FILTER.sql"
)

$movedCount = 0
foreach ($file in $sqlFiles) {
    if (Test-Path $file) {
        Move-Item -Path $file -Destination $migrationSQL -Force -ErrorAction SilentlyContinue
        Write-Host "  Moved: $file" -ForegroundColor Green
        $movedCount++
    }
}
Write-Host "Total SQL files moved: $movedCount" -ForegroundColor Cyan

Write-Host ""
Write-Host "Memindahkan dokumentasi internal ke docs/internal/..." -ForegroundColor Yellow

# File dokumentasi internal
$internalDocsFiles = @(
    "ALASAN_REGION_BRANCH_TETAP_ADA.md",
    "ANALISIS_CELAH_PERBAIKAN_SALESMAN_MANAGEMENT.md",
    "ANALISIS_DAMPAK_END_DATE_KE_LOGIN.md",
    "ANALISIS_MASTER_SLOTS_VS_TRANSACTIONAL.md",
    "ANALISIS_PENGGABUNGAN_HISTORY_ASSIGNMENT.md",
    "DAMPAK_EDIT_SALESMAN.md",
    "DISKUSI_KOLOM_VIEW_AUTH_SESSION.md",
    "DISKUSI_SLOTS_HISTORY.md",
    "EFFECTIVE_DATE_STORAGE.md",
    "IMPLEMENTASI_FINAL_FILTER_TANGGAL.md",
    "KESEPAKATAN_FINAL_MASTER_SLOTS.md",
    "KESEPAKATAN_IMMUTABLE_FIELDS.md",
    "KLAFIFIKASI_MASTER_ASSIGNMENT_VS_HISTORY.md",
    "KONFLIK_HR_DASHBOARD_VS_SALESMAN.md",
    "KONSEP_MASTER_SLOTS_HISTORY.md",
    "PANDUAN_CREATE_VIEW_AUTH_SESSION.md",
    "PANDUAN_IMPLEMENTASI_END_DATE.md",
    "PANDUAN_MIGRATION_HISTORY.md",
    "PANDUAN_SETUP_TABEL_MASTER_SLOTS.md",
    "PANDUAN_STEP3_SIMPEL.md",
    "PANDUAN_STEP4_SIMPEL.md",
    "PANDUAN_STEP5_FINAL.md",
    "PANDUAN_STEP5_SIMPEL.md",
    "PANDUAN_UPDATE_REGION_BRANCH.md",
    "PENJELASAN_EFFECTIVE_DATE.md",
    "PENJELASAN_FILTER_EFFECTIVE_DATE_END_DATE.md",
    "PENJELASAN_STATUS_AKTUAL_EFFECTIVE_DATE.md",
    "PERBANDINGAN_SLOT_MANAGEMENT_ROUTING_ENGINE_VS_HR.md",
    "REFERENSI_DIV_SLS.md",
    "RENCANA_REFACTOR_MASTER_SLOTS.md",
    "REQUIREMENT_VIEW_AUTH_SESSION.md",
    "RESET_KE_STRUKTUR_SIMPLE.md",
    "RINGKASAN_IMPLEMENTASI_FILTER_TANGGAL.md",
    "RINGKASAN_KONSEP_MASTER_SLOTS_HISTORY.md",
    "RINGKASAN_PERBAIKAN_SALESMAN_MANAGEMENT.md",
    "SOLUSI_DILEMA_INACTIVE_SLOT.md",
    "TESTING_MANUAL_LOGIN.md",
    "URUTAN_MIGRATION_LENGKAP.md",
    "VALIDASI_DEPO_ID_BERDASARKAN_JOB_TITLE.md"
)

$movedCount = 0
foreach ($file in $internalDocsFiles) {
    if (Test-Path $file) {
        Move-Item -Path $file -Destination $internalDocs -Force -ErrorAction SilentlyContinue
        Write-Host "  Moved: $file" -ForegroundColor Green
        $movedCount++
    }
}
Write-Host "Total internal docs moved: $movedCount" -ForegroundColor Cyan

Write-Host ""
Write-Host "Pembersihan selesai!" -ForegroundColor Green
Write-Host ""
Write-Host "File yang tetap di root (penting untuk GitHub):" -ForegroundColor Cyan
Write-Host "  - README.md"
Write-Host "  - PANDUAN_E2E_TESTING.md"
Write-Host "  - PANDUAN_TEST_E2E_PRAKTIS.md"
Write-Host "  - QUICK_START_TESTING.md"
Write-Host "  - TEST_LOGIN_STEP_BY_STEP.md"
Write-Host "  - requirements.txt"
Write-Host "  - Dockerfile"
Write-Host "  - cloudbuild.yaml"
Write-Host "  - deploy.sh"
Write-Host "  - start.sh"
Write-Host ""
Write-Host "File yang dipindah:" -ForegroundColor Cyan
Write-Host "  - SQL migrations -> migrations/sql/"
Write-Host "  - Internal docs -> docs/internal/"
Write-Host ""
Write-Host "File yang di-ignore oleh .gitignore:" -ForegroundColor Cyan
Write-Host "  - test_e2e_helper.py"
Write-Host "  - quick_test.bat / quick_test.sh"
Write-Host "  - .env"
Write-Host "  - logs folder"
