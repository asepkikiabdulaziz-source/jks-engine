-- ============================================================================
-- VALIDASI STRUKTUR TABEL: master_slots dan master_slots_history
-- ============================================================================
-- Script ini untuk check struktur tabel saat ini
-- ============================================================================

-- Check struktur master_slots
SELECT 
    'master_slots' as table_name,
    column_name,
    data_type,
    is_nullable,
    column_default
FROM information_schema.columns 
WHERE table_schema = 'public' 
  AND table_name = 'master_slots'
ORDER BY ordinal_position;

-- Check struktur master_slots_history
SELECT 
    'master_slots_history' as table_name,
    column_name,
    data_type,
    is_nullable,
    column_default
FROM information_schema.columns 
WHERE table_schema = 'public' 
  AND table_name = 'master_slots_history'
ORDER BY ordinal_position;

-- Check indexes pada master_slots
SELECT 
    indexname,
    indexdef
FROM pg_indexes 
WHERE schemaname = 'public' 
  AND tablename = 'master_slots'
ORDER BY indexname;

-- Check indexes pada master_slots_history
SELECT 
    indexname,
    indexdef
FROM pg_indexes 
WHERE schemaname = 'public' 
  AND tablename = 'master_slots_history'
ORDER BY indexname;

-- Check foreign keys
SELECT
    tc.table_name,
    kcu.column_name,
    ccu.table_name AS foreign_table_name,
    ccu.column_name AS foreign_column_name
FROM information_schema.table_constraints AS tc
JOIN information_schema.key_column_usage AS kcu
    ON tc.constraint_name = kcu.constraint_name
    AND tc.table_schema = kcu.table_schema
JOIN information_schema.constraint_column_usage AS ccu
    ON ccu.constraint_name = tc.constraint_name
    AND ccu.table_schema = tc.table_schema
WHERE tc.constraint_type = 'FOREIGN KEY'
  AND tc.table_schema = 'public'
  AND (tc.table_name = 'master_slots' OR tc.table_name = 'master_slots_history')
ORDER BY tc.table_name, kcu.column_name;

