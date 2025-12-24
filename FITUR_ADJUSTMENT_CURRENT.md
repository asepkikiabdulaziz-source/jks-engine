# 📋 FITUR ADJUSTMENT - STATUS SAAT INI

## ✅ YANG BISA DILAKUKAN SAAT INI

### 1. **Single Store Adjustment (Pindahkan Toko)**
- **Lokasi**: Popup marker di peta → tombol "Pindahkan"
- **Fungsi**: Memindahkan 1 toko ke sales/day/pekan lain
- **Yang bisa diubah**:
  - Sales person
  - Hari kunjungan (Senin-Sabtu)
  - Pekan (Ganjil/Genap/Weekly)

### 2. **Bulk Adjustment (Pindahkan Multiple Toko)**
- **Lokasi**: Tombol "BULK ADJUSTMENT" di detail panel halaman peta
- **Fungsi**: Memindahkan multiple toko sekaligus berdasarkan filter
- **Filter Sumber**:
  - Kelurahan
  - Kecamatan
  - Hari
  - Pekan
  - Sales
- **Target**:
  - Sales baru
  - Hari baru
  - Pekan baru

---

## ❌ YANG BELUM BISA DILAKUKAN

### 1. **Hapus Toko dari Plan**
- Tidak ada fitur untuk menghapus toko dari plan
- Saat ini hanya bisa "pindah", tidak bisa "hapus"

### 2. **Tambah Toko ke Plan**
- Tidak ada fitur untuk menambah toko baru ke plan
- Toko harus sudah ada di plan (hasil generate)

### 3. **Copy/Duplicate Toko**
- Tidak bisa copy toko ke sales/day/pekan lain (harus pindah)

### 4. **Edit Data Toko**
- Tidak bisa edit data toko (nama, alamat, dll)
- Hanya bisa edit assignment (sales/day/pekan)

---

## 💡 REKOMENDASI FITUR TAMBAHAN

### Prioritas Tinggi
1. **Hapus Toko dari Plan**
   - Tombol "Hapus" di popup marker
   - Konfirmasi sebelum hapus
   - Update plan store count

2. **Tambah Toko ke Plan**
   - Modal untuk search dan pilih toko dari master_stores
   - Assign ke sales/day/pekan
   - Validasi toko belum ada di plan

### Prioritas Sedang
3. **Bulk Delete**
   - Hapus multiple toko berdasarkan filter
   - Preview sebelum hapus

4. **Copy Toko**
   - Copy toko ke sales/day/pekan lain tanpa menghapus yang lama

### Prioritas Rendah
5. **Edit Data Toko**
   - Edit nama, alamat, koordinat (update master_stores)

---

## 🔧 IMPLEMENTASI YANG DIPERLUKAN

### Untuk Fitur "Hapus Toko":
1. **Backend**: Endpoint `DELETE /api/remove-store-from-plan`
2. **Frontend**: 
   - Tombol "Hapus" di popup marker
   - Konfirmasi modal
   - Refresh map setelah hapus

### Untuk Fitur "Tambah Toko":
1. **Backend**: Endpoint `POST /api/add-store-to-plan`
2. **Frontend**:
   - Modal search toko
   - Form assign sales/day/pekan
   - Validasi toko belum ada

---

## 📊 STATISTIK FITUR SAAT INI

| Fitur | Status | Lokasi |
|-------|--------|--------|
| Pindah 1 toko | ✅ | Popup marker |
| Pindah multiple toko | ✅ | Modal Bulk Adjustment |
| Hapus toko | ❌ | - |
| Tambah toko | ❌ | - |
| Copy toko | ❌ | - |
| Edit data toko | ❌ | - |

---

**Kesimpulan**: Saat ini hanya bisa **PINDAH** toko. Fitur lain (hapus, tambah, copy) belum tersedia.

