# 🔄 REVISI: FITUR TAMBAH TOKO - TIDAK HARUS KOORDINAT VALID

## 💡 INSIGHT PENTING

**User Feedback:**
> "Jika demikian artinya untuk menambahkan itu tidak boleh ada syarat koordinat valid, karena justru untuk mengakomodir yang tidak valid bukan?"

**✅ BENAR SEKALI!**

Fitur "Tambah Toko" harus bisa mengakomodir toko dengan koordinat **invalid** karena:
1. Tujuan fitur ini adalah untuk menambahkan toko yang **tidak ter-assign** saat generate
2. Salah satu alasan toko tidak ter-assign adalah **koordinat invalid**
3. Jika kita mensyaratkan koordinat valid, maka toko dengan koordinat invalid **tidak bisa ditambahkan** → kontradiksi dengan tujuan fitur

---

## 🔧 PERUBAHAN YANG DIPERLUKAN

### **1. Validasi Koordinat: HAPUS Requirement**

**SEBELUM (SALAH):**
```python
# ❌ SALAH - Mensyaratkan koordinat valid
if not lat or not lon or lat == 0 or lon == 0:
    raise HTTPException(400, "Koordinat toko tidak valid")
```

**SESUDAH (BENAR):**
```python
# ✅ BENAR - Allow koordinat invalid, hanya warning
lat = store.get("latitude")
lon = store.get("longitude")
if not lat or not lon or lat == 0 or lon == 0:
    logger.warning(f"Store {customer_code} has invalid coordinates - will not appear on map")
    # Tetap bisa ditambahkan, tapi tidak muncul di peta
```

### **2. Frontend: Warning Message**

**UI/UX:**
```javascript
// Setelah toko berhasil ditambahkan
if (response.warning) {
    Swal.fire({
        title: '✅ Toko Ditambahkan',
        html: `
            <p>Toko berhasil ditambahkan ke plan.</p>
            <p class="text-yellow-600 mt-2">
                <i class="fas fa-exclamation-triangle"></i> 
                <strong>Warning:</strong> ${response.warning}
            </p>
        `,
        icon: 'success',
        confirmButtonText: 'OK'
    });
}
```

### **3. Backend: Allow Invalid Coordinates**

**Implementasi:**
```python
def add_store_to_plan_service(supabase: Client, payload: AddStoreRequest) -> Dict[str, Any]:
    """
    Add store to plan.
    IMPORTANT: Does NOT require valid coordinates - allows invalid coordinates
    to accommodate stores that were not assigned during generation.
    """
    try:
        # 1. Validate plan exists and not submitted
        _validate_plan_exists(supabase, payload.plan_id)
        
        # 2. Get store_id from customer_code
        store_id = _get_store_id_from_customer_code(supabase, payload.customer_code)
        
        # 3. Check if store already in plan
        existing = supabase.table("generated_routes").select("id").eq(
            "plan_id", payload.plan_id
        ).eq("store_id", store_id).execute()
        
        if existing.data:
            raise HTTPException(400, f"Toko {payload.customer_code} sudah ada di plan")
        
        # 4. Get store details (tidak validasi koordinat!)
        store_res = supabase.table("master_stores").select(
            "id, customer_code, latitude, longitude"
        ).eq("id", store_id).limit(1).execute()
        
        if not store_res.data:
            raise HTTPException(404, f"Toko {payload.customer_code} tidak ditemukan di master_stores")
        
        store = store_res.data[0]
        lat = store.get("latitude")
        lon = store.get("longitude")
        
        # 5. Check coordinates (untuk warning, bukan error)
        has_invalid_coords = (
            not lat or not lon or 
            lat == 0 or lon == 0 or
            pd.isna(lat) or pd.isna(lon)
        )
        
        # 6. Convert pekan to flags
        visit_ganjil, visit_genap = _convert_pekan_to_visit_flags(payload.target_pekan)
        
        # 7. Insert to generated_routes (tetap bisa meski koordinat invalid)
        new_record = {
            "plan_id": payload.plan_id,
            "store_id": store_id,
            "sales_person_name": payload.target_sales_name,
            "day_of_week": payload.target_day,
            "visit_ganjil": visit_ganjil,
            "visit_genap": visit_genap,
            "visit_order": 0,  # Reset order
            "visit_cycle": "M1"  # Default cycle
        }
        
        insert_res = supabase.table("generated_routes").insert(new_record).execute()
        
        if not insert_res.data:
            raise HTTPException(500, "Gagal menambahkan toko ke plan")
        
        # 8. Update store_count
        update_plan_store_count(supabase, payload.plan_id)
        
        # 9. Return result with warning if needed
        result = {
            "status": "success",
            "message": f"Toko {payload.customer_code} berhasil ditambahkan ke plan",
            "store_code": payload.customer_code
        }
        
        if has_invalid_coords:
            result["warning"] = "Koordinat toko invalid (null atau 0,0). Perbaiki koordinat di master_stores agar toko muncul di peta."
            logger.warning(f"Store {payload.customer_code} added with invalid coordinates")
        
        return result
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"add_store_to_plan_service failed: {e}", exc_info=True)
        raise safe_error("Gagal menambahkan toko ke plan", details=str(e))
```

### **4. Frontend: Handle Invalid Coordinates**

**Map Rendering:**
```javascript
// Di renderMap(), skip toko dengan koordinat invalid
filteredPts.forEach((r, index) => {
    // Skip if coordinates are invalid
    if (!r.latitude || !r.longitude || r.latitude === 0 || r.longitude === 0) {
        console.warn(`Skipping store ${r.customer_code} - invalid coordinates`);
        // Bisa tampilkan di list tapi tidak di peta
        return;
    }
    
    // Render marker...
});
```

**List View:**
```javascript
// Di sidebar/list, tampilkan toko dengan koordinat invalid dengan badge warning
if (!r.latitude || !r.longitude || r.latitude === 0 || r.longitude === 0) {
    html += `
        <div class="store-card" data-store-index="${index}">
            <div class="flex items-center gap-2">
                <span class="text-yellow-600">
                    <i class="fas fa-exclamation-triangle"></i>
                </span>
                <span>${r.customer_code} - ${r.customer_name}</span>
                <span class="text-xs text-yellow-600">(Koordinat invalid)</span>
            </div>
        </div>
    `;
}
```

---

## 📋 REVISI REQUIREMENTS

### **Toko yang Bisa Ditambahkan:**

**✅ REQUIREMENTS:**
1. ✅ Ada di `master_stores` table
2. ✅ `depo_id` sama dengan plan
3. ✅ Memiliki `customer_code` yang valid
4. ✅ Belum ada di plan (belum di `generated_routes`)

**⚠️ TIDAK REQUIRE:**
- ❌ Koordinat valid (bisa null/0,0)
- ❌ Div SLS match dengan team flags
- ❌ Data lengkap lainnya

### **Dampak Koordinat Invalid:**

**✅ Bisa Ditambahkan:**
- Toko tetap masuk ke `generated_routes`
- Toko muncul di list/matrix view
- Toko bisa di-adjust (pindah sales/day/pekan)

**❌ Tidak Muncul di Peta:**
- Marker tidak bisa dirender (tidak ada koordinat)
- Route line tidak bisa digambar
- User perlu perbaiki koordinat di `master_stores` dulu

**💡 Solusi:**
- Warning message saat tambah: "Koordinat invalid, perbaiki di master_stores agar muncul di peta"
- Badge warning di list view untuk toko dengan koordinat invalid
- Link ke edit master_stores (jika ada fitur edit)

---

## 🎯 KESIMPULAN

**✅ BENAR:** Fitur "Tambah Toko" **TIDAK BOLEH** mensyaratkan koordinat valid karena:
1. Tujuan fitur adalah mengakomodir toko yang tidak ter-assign
2. Salah satu alasan tidak ter-assign adalah koordinat invalid
3. Jika mensyaratkan koordinat valid → kontradiksi dengan tujuan

**✅ SOLUSI:**
- Allow koordinat invalid saat tambah
- Warning message untuk user
- Toko tetap masuk plan, tapi tidak muncul di peta
- User bisa perbaiki koordinat nanti di master_stores

---

**Status:** Dokumentasi sudah direvisi. Implementasi akan mengikuti prinsip ini.

