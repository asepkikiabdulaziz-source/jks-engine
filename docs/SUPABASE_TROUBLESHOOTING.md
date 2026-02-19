# Supabase Troubleshooting Guide

## Status Koneksi Saat Ini

✅ **Semua test koneksi berhasil!**
- Basic connection: OK
- Simple query: OK  
- Auth table: OK
- Multiple tables: OK
- Service key vs Anon key: OK

## Script Diagnostic

Jalankan script berikut untuk test koneksi Supabase:

```bash
python scripts/test_supabase_connection.py
```

Atau test cepat:

```bash
python -c "from app.core.supabase_singleton import get_supabase; supabase = get_supabase(); result = supabase.table('master_regions').select('region_id').limit(1).execute(); print('✅ OK' if result.data else '❌ FAIL')"
```

## Masalah Umum dan Solusi

### 1. Error: "Database Connection Failed"

**Penyebab:**
- Supabase client gagal diinisialisasi
- Service key atau Anon key tidak valid
- Supabase URL salah

**Solusi:**
1. Check file `.env`:
   ```env
   SUPABASE_URL=https://your-project.supabase.co
   SUPABASE_ANON_KEY=your-anon-key
   SUPABASE_SERVICE_ROLE_KEY=your-service-role-key
   ```

2. Test koneksi:
   ```bash
   python scripts/test_supabase_connection.py
   ```

3. Check log: `logs/jks_api.log`

### 2. Error: "Permission denied" atau "Row Level Security (RLS) policy"

**Penyebab:**
- Menggunakan Anon key untuk operasi yang membutuhkan Service key
- RLS policy memblokir akses

**Solusi:**
- Pastikan menggunakan `SUPABASE_SERVICE_ROLE_KEY` untuk operasi admin
- Check RLS policies di Supabase Dashboard
- Service key bypass RLS, Anon key terikat RLS

### 3. Error: "Table does not exist"

**Penyebab:**
- Tabel belum dibuat di database
- Nama tabel salah (case sensitive)

**Solusi:**
- Check apakah tabel ada di Supabase Dashboard
- Pastikan nama tabel sesuai dengan schema

### 4. Error: "Connection timeout" atau "Network error"

**Penyebab:**
- Koneksi internet bermasalah
- Supabase project paused atau quota exceeded
- Firewall memblokir koneksi

**Solusi:**
- Check status Supabase project di dashboard
- Check quota/usage di Supabase Dashboard
- Test koneksi internet
- Check firewall settings

### 5. Error: "Rate limit exceeded"

**Penyebab:**
- Terlalu banyak request dalam waktu singkat
- Quota Supabase project habis

**Solusi:**
- Implement caching untuk mengurangi query
- Upgrade plan Supabase jika perlu
- Optimize query (gunakan pagination, limit, dll)

## Error Handling di Codebase

### Singleton Pattern

Aplikasi menggunakan singleton pattern untuk Supabase client:

```python
from app.core.supabase_singleton import get_supabase

supabase = get_supabase()
result = supabase.table("table_name").select("*").execute()
```

**Fail-closed behavior:**
- Jika inisialisasi gagal sekali, semua request berikutnya akan return 500
- Restart aplikasi untuk reset state

### Error Handling Best Practices

1. **Selalu handle exception:**
   ```python
   try:
       result = supabase.table("table").select("*").execute()
   except Exception as e:
       logger.error(f"Query failed: {e}", exc_info=True)
       raise HTTPException(500, "Database error")
   ```

2. **Check result.data:**
   ```python
   result = supabase.table("table").select("*").execute()
   if not result.data:
       # Handle empty result
       return []
   ```

3. **Handle constraint violations:**
   ```python
   try:
       supabase.table("table").insert(data).execute()
   except Exception as e:
       error_msg = str(e).lower()
       if "unique" in error_msg:
           raise HTTPException(400, "Duplicate entry")
   ```

## Monitoring dan Logging

### Check Logs

```bash
# Windows PowerShell
Get-Content logs/jks_api.log -Tail 50

# Linux/Mac
tail -n 50 logs/jks_api.log
```

### Filter Error Logs

```bash
# Windows PowerShell
Select-String -Path "logs/jks_api.log" -Pattern "error|failed|exception" -Context 2,2

# Linux/Mac
grep -i "error\|failed\|exception" logs/jks_api.log
```

## Test Koneksi Manual

### Test dengan Python REPL

```python
from app.core.supabase_singleton import get_supabase

# Get client
supabase = get_supabase()

# Test query
result = supabase.table("master_regions").select("region_id").limit(1).execute()
print(result.data)
```

### Test dengan curl (jika ada REST API)

```bash
curl -X GET "https://your-project.supabase.co/rest/v1/master_regions?select=region_id&limit=1" \
  -H "apikey: YOUR_ANON_KEY" \
  -H "Authorization: Bearer YOUR_ANON_KEY"
```

## Checklist Troubleshooting

Jika mengalami masalah dengan Supabase:

- [ ] Check `.env` file ada dan berisi credentials yang benar
- [ ] Test koneksi dengan `python scripts/test_supabase_connection.py`
- [ ] Check log file `logs/jks_api.log` untuk error details
- [ ] Check Supabase Dashboard untuk:
  - [ ] Project status (tidak paused)
  - [ ] Quota/usage (tidak exceeded)
  - [ ] Table exists
  - [ ] RLS policies (jika menggunakan Anon key)
- [ ] Restart aplikasi jika singleton state bermasalah
- [ ] Check network connectivity
- [ ] Verify credentials di Supabase Dashboard

## Dukungan

Jika masalah masih terjadi setelah mengikuti troubleshooting di atas:

1. **Collect informasi:**
   - Output dari `test_supabase_connection.py`
   - Error message dari log
   - Steps to reproduce

2. **Check Supabase Status:**
   - https://status.supabase.com/

3. **Supabase Documentation:**
   - https://supabase.com/docs
