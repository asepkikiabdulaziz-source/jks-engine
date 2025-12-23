-- ============================================================================
-- STRUKTUR TABEL FINAL: master_slots dan master_slots_history
-- ============================================================================
-- Script ini mendefinisikan struktur tabel yang benar sesuai konsep history tracking
-- ============================================================================

-- ============================================================================
-- 1. MASTER_SLOTS (Master Data - Current State Snapshot)
-- ============================================================================

/*
Struktur master_slots:

IMMUTABLE FIELDS (tidak boleh berubah):
- slot_id VARCHAR(255) PRIMARY KEY
- depo_id VARCHAR(50) NULLABLE (IMMUTABLE jika ada)
- region_id VARCHAR(50) NULLABLE (IMMUTABLE jika ada)  
- branch_id VARCHAR(50) NULLABLE (IMMUTABLE jika ada)
- parent_slot_id VARCHAR(255) NULLABLE (IMMUTABLE jika ada)
- sales_code VARCHAR(50) NULLABLE (IMMUTABLE jika ada)

TRANSACTIONAL FIELDS (snapshot dari history):
- div_sls VARCHAR(50) NULLABLE
- is_active BOOLEAN DEFAULT TRUE
- job_title VARCHAR(50) NULLABLE
-- effective_date TIDAK ADA di master_slots (hanya di master_slots_history)

METADATA:
- created_at TIMESTAMP DEFAULT NOW()
- updated_at TIMESTAMP DEFAULT NOW()

KARAKTERISTIK:
- 1 slot_id = 1 record (UNIQUE)
- Current state adalah snapshot dari master_slots_history (end_date IS NULL)
- effective_date digunakan untuk filtering current vs future slots
*/

-- ============================================================================
-- 2. MASTER_SLOTS_HISTORY (Transaction History)
-- ============================================================================

/*
Struktur master_slots_history:

IMMUTABLE FIELDS (sama dengan master_slots):
- slot_id VARCHAR(255) NOT NULL (FK ke master_slots.slot_id)
- depo_id VARCHAR(50) NULLABLE (sama dengan master_slots, IMMUTABLE)

TRANSACTIONAL FIELDS (yang di-track perubahan):
- div_sls VARCHAR(50) NULLABLE
- is_active BOOLEAN DEFAULT TRUE
- job_title VARCHAR(50) NULLABLE

TIME-BASED:
- effective_date DATE NOT NULL (tanggal mulai berlaku)
- end_date DATE NULLABLE (tanggal akhir, NULL = current)

AUDIT TRAIL:
- created_at TIMESTAMP DEFAULT NOW()
- created_by VARCHAR(255) NULLABLE (user yang membuat perubahan)
- notes TEXT NULLABLE (catatan perubahan)

KARAKTERISTIK:
- 1 slot_id bisa punya banyak record (history)
- Record dengan end_date IS NULL dan effective_date <= CURRENT_DATE = current state
- Record dengan end_date IS NULL dan effective_date > CURRENT_DATE = future plan
*/

-- ============================================================================
-- VALIDASI: Check apakah struktur sudah sesuai
-- ============================================================================

-- Expected columns untuk master_slots:
-- slot_id, depo_id, region_id, branch_id, div_sls, is_active, job_title, 
-- effective_date, parent_slot_id, sales_code, created_at, updated_at

-- Expected columns untuk master_slots_history:
-- id, slot_id, depo_id, div_sls, is_active, job_title, effective_date, 
-- end_date, created_at, created_by, notes

-- Jalankan VALIDASI_STRUKTUR_MASTER_SLOTS.sql untuk check struktur saat ini

