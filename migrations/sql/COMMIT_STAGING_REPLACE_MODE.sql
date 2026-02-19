-- Migration: Update commit_staging_to_master untuk REPLACE mode
-- Menghapus semua toko depo lama SEBELUM insert dari staging (bukan upsert)
-- Jalankan di Supabase SQL Editor: https://supabase.com/dashboard/project/_/sql
--
-- PENTING: Aplikasi pakai flow upload-preview + commit-staging (bukan legacy upload-stores).
-- Tanpa migration ini, TX4 / divisi orphan akan tetap muncul di Division Summary.
--
-- Sebelum: UPSERT -> data lama tetap ada jika tidak ada di Excel baru
-- Sesudah: DELETE + INSERT -> data master_stores sesuai dengan Excel (full replace)

CREATE OR REPLACE FUNCTION commit_staging_to_master(p_depo_id text)
RETURNS TABLE (inserted_count bigint)
LANGUAGE plpgsql
SECURITY DEFINER
AS $$
DECLARE
  v_inserted bigint;
BEGIN
  -- REPLACE mode: hapus semua toko depo lama sebelum insert
  DELETE FROM master_stores WHERE depo_id = p_depo_id;
  
  -- Insert dari staging_stores (hanya yang VALID) ke master_stores
  INSERT INTO master_stores (depo_id, customer_code, customer_name, latitude, longitude, div_sls, type, kecamatan, kelurahan, kota)
  SELECT 
    depo_id, 
    customer_code, 
    customer_name, 
    latitude, 
    longitude, 
    COALESCE(div_sls, ''),
    type, 
    COALESCE(kecamatan, ''),
    COALESCE(kelurahan, ''),
    COALESCE(kota, '')
  FROM staging_stores
  WHERE depo_id = p_depo_id AND staging_status = 'VALID';
  
  GET DIAGNOSTICS v_inserted = ROW_COUNT;
  
  RETURN QUERY SELECT v_inserted;
END;
$$;
