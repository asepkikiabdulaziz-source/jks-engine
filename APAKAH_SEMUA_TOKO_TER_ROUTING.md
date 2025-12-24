# ❓ APAKAH SEMUA TOKO TER-ROUTING SAAT GENERATE?

## 🔍 ANALISIS LOGIKA GENERATE ROUTE

### **Proses Generate Route:**

1. **Load Master Stores** (`fetch_master_stores_df`)
   - ✅ Mengambil **SEMUA** toko dari `master_stores` untuk depo_id tertentu
   - Contoh: 1000 toko di master_stores

2. **Filter by Team Flags** (`generate_routes_for_team`)
   - ⚠️ Filter toko berdasarkan `div_sls` yang **match** dengan team flags
   - Toko dengan `div_sls` yang **tidak match** → **TIDAK masuk df_pool**
   - Contoh: Team flags = ["A", "B"], hanya toko dengan div_sls A atau B yang diproses

3. **Filter Koordinat Valid** (`compute_pool_features`)
   - ⚠️ Filter toko dengan koordinat **valid** (bukan 0,0 atau null)
   - Toko dengan koordinat **invalid** → **TIDAK masuk df_pool**

4. **Engine Routing** (`process_sales_team_routes`)
   - ✅ **SEMUA toko di df_pool** akan ter-assign
   - Menggunakan K-Means clustering dengan constraint
   - Setiap toko dapat label (cluster) dan ter-assign ke sales

---

## ❌ TOKO YANG TIDAK TER-ROUTING

### **Skenario 1: Div SLS Tidak Match**
```
Master Stores: 1000 toko
- div_sls = "A": 400 toko
- div_sls = "B": 300 toko  
- div_sls = "C": 200 toko
- div_sls = "D": 100 toko

Team Config:
- Team 1: flags = ["A", "B"] → hanya 700 toko ter-assign
- Team 2: flags = ["C"] → hanya 200 toko ter-assign

Total ter-assign: 900 toko
Tidak ter-assign: 100 toko (div_sls = "D")
```

### **Skenario 2: Koordinat Invalid**
```
Master Stores: 1000 toko
- Koordinat valid: 950 toko → ter-assign
- Koordinat invalid (0,0 atau null): 50 toko → TIDAK ter-assign
```

### **Skenario 3: Tidak Ada Team Config**
```
Master Stores: 1000 toko
- div_sls = "A": 400 toko
- div_sls = "B": 300 toko

Team Config:
- Team 1: flags = ["A"] → 400 toko ter-assign
- (Tidak ada team untuk div_sls "B")

Total ter-assign: 400 toko
Tidak ter-assign: 300 toko (div_sls = "B", tidak ada team)
```

### **Skenario 4: Kapasitas Sales Tidak Cukup**
```
Master Stores: 1000 toko
Team Config:
- Team 1: flags = ["A"], personnel = 5, work_days = 6
- Kapasitas: 5 sales × 6 hari = 30 slot
- Target buffer: 10% → max ~33 toko per sales
- Total kapasitas: 5 × 33 = 165 toko

Toko dengan div_sls = "A": 200 toko
- Ter-assign: 165 toko (sesuai kapasitas)
- Tidak ter-assign: 35 toko (kapasitas tidak cukup)
```

**CATATAN**: Engine routing menggunakan K-Means dengan constraint `size_min` dan `size_max`, jadi biasanya **semua toko di df_pool ter-assign**. Tapi jika kapasitas benar-benar tidak cukup, beberapa toko mungkin tidak ter-assign.

---

## ✅ KESIMPULAN

### **TIDAK, tidak semua toko pasti ter-routing!**

**Toko yang TIDAK ter-routing:**
1. ❌ **Div SLS tidak match** dengan team flags
2. ❌ **Koordinat invalid** (0,0 atau null)
3. ❌ **Tidak ada team config** untuk div_sls tersebut
4. ⚠️ **Kapasitas sales tidak cukup** (jarang terjadi karena engine menggunakan constraint)

**Toko yang PASTI ter-routing:**
1. ✅ Div SLS **match** dengan team flags
2. ✅ Koordinat **valid**
3. ✅ Ada team config untuk div_sls tersebut
4. ✅ Masuk ke df_pool dan di-assign oleh engine

---

## 💡 IMPLIKASI UNTUK FITUR "TAMBAH TOKO"

### **Fitur "Tambah Toko" masih RELEVAN karena:**

1. **Toko yang tidak ter-assign saat generate**
   - Div SLS tidak match
   - Koordinat invalid (setelah diperbaiki)
   - Tidak ada team config saat generate

2. **Toko baru yang ditambahkan setelah generate**
   - Toko baru di master_stores
   - Perlu ditambahkan ke plan yang sudah ada

3. **Koreksi manual**
   - User ingin menambahkan toko yang sengaja tidak di-assign saat generate
   - Atau toko yang terlewat

---

## 📊 CONTOH REAL-WORLD

**Skenario:**
```
Master Stores: 1000 toko
- div_sls = "A": 400 toko (semua koordinat valid)
- div_sls = "B": 300 toko (semua koordinat valid)
- div_sls = "C": 200 toko (50 toko koordinat invalid)
- div_sls = "D": 100 toko (semua koordinat valid)

Team Config:
- Team 1: flags = ["A"], personnel = 10, work_days = 6
- Team 2: flags = ["B"], personnel = 8, work_days = 6
- (Tidak ada team untuk "C" dan "D")

Hasil Generate:
- Team 1: 400 toko ter-assign ✅
- Team 2: 300 toko ter-assign ✅
- div_sls "C": 0 toko ter-assign ❌ (tidak ada team)
- div_sls "D": 0 toko ter-assign ❌ (tidak ada team)

Total ter-assign: 700 toko
Tidak ter-assign: 300 toko (150 dari "C" yang valid + 100 dari "D")
```

**Solusi dengan Fitur "Tambah Toko":**
- User bisa tambahkan 150 toko dari div_sls "C" (yang koordinat valid)
- User bisa tambahkan 100 toko dari div_sls "D"
- Total: 250 toko bisa ditambahkan manual

---

## 🎯 REKOMENDASI

**Fitur "Tambah Toko" PENTING untuk:**
1. ✅ Menambahkan toko yang tidak ter-assign saat generate
2. ✅ Menambahkan toko baru yang ditambahkan ke master_stores setelah generate
3. ✅ Koreksi manual untuk toko yang terlewat

**Fitur "Hapus Toko" PENTING untuk:**
1. ✅ Menghapus toko yang salah ter-assign
2. ✅ Menghapus toko yang tidak perlu dikunjungi
3. ✅ Koreksi manual untuk toko yang tidak seharusnya ada di plan

---

**Kesimpulan**: Tidak semua toko pasti ter-routing. Fitur "Tambah Toko" dan "Hapus Toko" masih sangat relevan untuk manajemen plan yang fleksibel.

