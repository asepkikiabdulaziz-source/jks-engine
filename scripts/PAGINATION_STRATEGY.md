# Strategi Mengakali Limit 1000 Rows dari Supabase

Supabase PostgREST memiliki **default limit 1000 rows** per query. Ini adalah batasan dari PostgREST API, bukan dari database PostgreSQL itu sendiri.

## Masalah yang Terjadi

Jika query tanpa pagination:
```python
# ❌ SALAH - Hanya ambil 1000 rows pertama
result = supabase.table("master_assignment").select("*").execute()
# Hanya dapat 1000 rows, sisanya terpotong!
```

## Solusi: Pagination dengan `.range()`

### 1. Offset-Based Pagination (Menggunakan `.range()`)

**Cara Kerja:**
- Query dalam batch 1000 rows per batch
- Gunakan `offset` dan `limit` untuk mengambil batch berikutnya
- Loop sampai tidak ada data lagi

**Contoh Implementasi:**
```python
def get_all_data_with_pagination(supabase_client, table_name: str):
    """Query semua data dengan pagination"""
    all_data = []
    offset = 0
    limit = 1000  # Supabase default limit
    
    while True:
        # Query batch dengan range
        result = supabase_client.table(table_name).select("*").range(offset, offset + limit - 1).execute()
        
        if not result.data:
            break
        
        all_data.extend(result.data)
        
        # Jika dapat kurang dari limit, berarti sudah habis
        if len(result.data) < limit:
            break
        
        # Increment offset untuk batch berikutnya
        offset += limit
    
    return all_data
```

### 2. Cursor-Based Pagination (Lebih Reliable)

**Cara Kerja:**
- Menggunakan nilai dari kolom tertentu sebagai cursor
- Query data setelah cursor value
- Lebih reliable untuk data yang sering berubah

**Contoh Implementasi:**
```python
def get_all_data_with_cursor(supabase_client, table_name: str, cursor_column: str):
    """Query semua data dengan cursor-based pagination"""
    all_data = []
    page_size = 1000
    last_cursor = None
    
    while True:
        query = supabase_client.table(table_name).select("*").order(cursor_column)
        
        # Query setelah cursor value
        if last_cursor:
            query = query.gt(cursor_column, last_cursor)
        
        result = query.limit(page_size).execute()
        
        if not result.data:
            break
        
        all_data.extend(result.data)
        
        # Update cursor untuk batch berikutnya
        last_cursor = result.data[-1].get(cursor_column)
        
        # Jika dapat kurang dari page_size, berarti sudah habis
        if len(result.data) < page_size:
            break
    
    return all_data
```

## Strategi yang Digunakan di Script Migration

### 1. Query `master_assignment` (Line 82-104)

**Problem:** Ada 2122 assignment, tapi hanya dapat 1000

**Solution:** Offset-based pagination
```python
all_assignments = []
offset = 0
limit = 1000

while True:
    assignments_res = supabase_client.table("master_assignment")
        .select("nik")
        .eq("is_active", True)
        .range(offset, offset + limit - 1)  # ← Pagination di sini
        .execute()
    
    if not assignments_res.data:
        break
    
    all_assignments.extend(assignments_res.data)
    
    if len(assignments_res.data) < limit:
        break
    
    offset += limit
```

### 2. Query `master_employee` (Line 119-145)

**Problem:** Ada 2000+ employee, tapi hanya dapat 1000

**Solution:** Offset-based pagination
```python
all_niks = []
offset = 0
limit = 1000

while True:
    employees_res = supabase_client.table("master_employee")
        .select("nik")
        .range(offset, offset + limit - 1)  # ← Pagination di sini
        .execute()
    
    if not employees_res.data:
        break
    
    all_niks.extend([e.get("nik") for e in employees_res.data])
    
    if len(employees_res.data) < limit:
        break
    
    offset += limit
```

### 3. Query Employee Data dengan IN Clause (Line 151-191)

**Problem:** `IN` clause juga punya limit (biasanya ~500-1000 items)

**Solution:** Batch processing
```python
BATCH_SIZE = 500  # Supabase limit untuk IN clause

for i in range(0, len(niks), BATCH_SIZE):
    batch_niks = niks[i:i + BATCH_SIZE]
    
    employees_res = supabase_client.table("master_employee")
        .select("nik, full_name, email, auth_migrated, auth_user_id")
        .in_("nik", batch_niks)  # ← Batch 500 per query
        .execute()
    
    all_employees.extend(employees_res.data)
```

### 4. Supabase Auth `list_users()` (Error Handling)

**Problem:** `admin.list_users()` juga punya limit ~1000

**Solution:** Pagination dengan `page` parameter
```python
page = 0
per_page = 1000

while True:
    users_list = admin_supabase.auth.admin.list_users(page=page, per_page=per_page)
    
    if not users_list.users:
        break
    
    # Process users...
    
    if len(users_list.users) < per_page:
        break
    
    page += 1
```

## Best Practices

### 1. Selalu Gunakan Pagination untuk Query Besar

```python
# ❌ SALAH
result = supabase.table("large_table").select("*").execute()

# ✅ BENAR
all_data = []
offset = 0
limit = 1000
while True:
    result = supabase.table("large_table").select("*").range(offset, offset + limit - 1).execute()
    if not result.data or len(result.data) < limit:
        break
    all_data.extend(result.data)
    offset += limit
```

### 2. Batch Processing untuk IN Clause

```python
# ❌ SALAH - Jika list_niks > 500, akan error
result = supabase.table("table").select("*").in_("id", list_niks).execute()

# ✅ BENAR
BATCH_SIZE = 500
all_results = []
for i in range(0, len(list_niks), BATCH_SIZE):
    batch = list_niks[i:i + BATCH_SIZE]
    result = supabase.table("table").select("*").in_("id", batch).execute()
    all_results.extend(result.data)
```

### 3. Safety Limits

Selalu tambahkan safety limit untuk prevent infinite loop:

```python
MAX_ITERATIONS = 1000  # Safety limit
iteration = 0

while True:
    iteration += 1
    if iteration > MAX_ITERATIONS:
        print("⚠️  Safety limit reached")
        break
    
    # ... pagination logic ...
```

### 4. Progress Logging

Log progress untuk monitoring:

```python
total_fetched = 0
while True:
    result = query.range(offset, offset + limit - 1).execute()
    
    if not result.data:
        break
    
    total_fetched += len(result.data)
    print(f"Progress: {total_fetched} rows fetched...")
    
    # ... rest of logic ...
```

## Ringkasan

| Teknik | Use Case | Limit |
|--------|----------|-------|
| `.range(offset, limit)` | Query table dengan filter | 1000 rows per query |
| Batch `IN` clause | Query dengan list IDs | 500 items per batch |
| Cursor-based | Data yang sering berubah | 1000 rows per query |
| `list_users()` pagination | Supabase Auth users | 1000 users per page |

## Testing

Untuk test pagination bekerja dengan benar:

1. **Dry run dulu:**
   ```bash
   python scripts/migrate_from_assignment.py --dry-run
   ```

2. **Cek jumlah data:**
   - Pastikan jumlah yang di-fetch sesuai dengan total di database
   - Jika ada 2122 assignment, harus dapat 2122 (bukan 1000)

3. **Monitor progress:**
   - Script akan print progress setiap batch
   - Pastikan semua batch ter-fetch

## Troubleshooting

### Masih hanya dapat 1000 rows?

1. **Cek apakah pagination sudah di-implement:**
   - Pastikan ada loop `while True`
   - Pastikan ada `.range(offset, offset + limit - 1)`
   - Pastikan `offset += limit` di setiap iterasi

2. **Cek kondisi break:**
   - Pastikan break jika `not result.data`
   - Pastikan break jika `len(result.data) < limit`

3. **Cek filter:**
   - Pastikan filter tidak membatasi hasil
   - Test tanpa filter dulu untuk verifikasi

### Query lambat?

- Normal untuk query besar dengan pagination
- Progress logging akan membantu monitor
- Pertimbangkan cursor-based pagination untuk performa lebih baik
