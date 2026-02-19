# Dokumentasi Sub-Strategi FLEET

## Ringkasan
Strategi **FLEET_PARTITION** membagi wilayah menjadi beberapa **fleet** (armada), kemudian menjalankan **sub-strategi** di dalam setiap fleet untuk distribusi sales.

## Arsitektur Dual-Level Locking

### 1. **Outer Lock (Kunci Armada)**
- **Parameter:** `admin_lock` (alias: `lock_level`)
- **Fungsi:** Menentukan batas geografis untuk **membagi fleet**
- **Opsi:**
  - `TOKO`: Bebas (linear slicing berdasarkan koordinat)
  - `KELURAHAN`: Setiap fleet mendapat beberapa kelurahan penuh
  - `KECAMATAN`: Setiap fleet mendapat beberapa kecamatan penuh

### 2. **Inner Lock (Kunci Sales)**
- **Parameter:** `sales_lock` (default: `TOKO`)
- **Fungsi:** Menentukan batas geografis untuk **distribusi sales di dalam fleet**
- **Opsi:**
  - `TOKO`: Bebas (default)
  - `KELURAHAN`: Setiap sales mendapat beberapa kelurahan penuh
  - `KECAMATAN`: Setiap sales mendapat beberapa kecamatan penuh

### 3. **Inner Strategy (Sub-Strategi)**
- **Parameter:** `strategy` (dari nama strategy)
- **Fungsi:** Menentukan algoritma clustering untuk sales di dalam fleet
- **Opsi:** Lihat tabel di bawah

---

## Sub-Strategi yang Tersedia

| Nama Strategy | Inner Strategy | Deskripsi | Status UI |
|--------------|----------------|-----------|-----------|
| `FLEET_PARTITION` | **NATURAL** | Clustering berbasis jarak (default) | ✅ Tersedia |
| `FLEET_HILBERT` | **HILBERT** | Clustering menggunakan space-filling curve | ✅ Tersedia |
| `FLEET_TRAFFIC` | **TRAFFIC** | Clustering berbasis traffic pattern | ✅ Tersedia |
| `FLEET_BLOCKING` | **BLOCKING** | Clustering dengan directional split (VERTICAL/HORIZONTAL) | ✅ Tersedia |
| `FLEET_SECTOR_SEQUENTIAL` | **SECTOR SEQUENTIAL** | Sector-based dengan assignment sequential | ✅ Tersedia (Baru) |
| `FLEET_SECTOR_ALTERNATING` | **SECTOR ALTERNATING** | Sector-based dengan assignment alternating | ✅ Tersedia (Baru) |

---

## Cara Kerja Engine

### Deteksi Sub-Strategi (di `app/engine.py`)

```python
base_strat_name = str(getattr(team, "strategy", "")).upper()
inner_strat = "NATURAL"  # Default

if "HILBERT" in base_strat_name:
    inner_strat = "HILBERT"
elif "TRAFFIC" in base_strat_name:
    inner_strat = "TRAFFIC"
elif "BLOCKING" in base_strat_name:
    inner_strat = "BLOCKING"
elif "SECTOR" in base_strat_name or "PIZZA" in base_strat_name:
    inner_strat = base_strat_name  # Pass full string (e.g., "SECTOR SEQUENTIAL")
```

### Alur Eksekusi

1. **Partitioning (Logistics Layer)**
   - Jika `outer_lock` = `KECAMATAN`/`KELURAHAN` → `_partition_by_admin_bucket()`
   - Jika `outer_lock` = `TOKO` → Linear slicing (VERTICAL/HORIZONTAL)

2. **Recursive Execution (Sales Layer)**
   - Untuk setiap fleet:
     - Buat `FleetTeam` wrapper dengan:
       - `personnel` = jumlah sales untuk fleet ini
       - `strategy` = `inner_strat` (NATURAL, HILBERT, TRAFFIC, BLOCKING, atau SECTOR variant)
       - `admin_lock` = `inner_lock` (TOKO, KELURAHAN, KECAMATAN)
     - Panggil `process_sales_team_routes()` secara rekursif

---

## Contoh Konfigurasi

### Contoh 1: Fleet by Kecamatan, Sales by Kelurahan, Inner = HILBERT
```json
{
  "strategy": "FLEET_HILBERT",
  "n_fleets": 3,
  "admin_lock": "KECAMATAN",      // Outer: Fleet dibagi by kecamatan
  "sales_lock": "KELURAHAN",       // Inner: Sales di dalam fleet dibagi by kelurahan
  "personnel": 10
}
```
**Hasil:**
- 3 fleet, masing-masing mendapat beberapa kecamatan penuh
- Di dalam setiap fleet, 10 sales dibagi menjadi beberapa cluster menggunakan HILBERT
- Setiap sales mendapat beberapa kelurahan penuh (tidak split kelurahan antar sales)

### Contoh 2: Fleet by Linear, Sales Free, Inner = BLOCKING
```json
{
  "strategy": "FLEET_BLOCKING",
  "n_fleets": 2,
  "admin_lock": "TOKO",            // Outer: Fleet dibagi secara linear (geometris)
  "sales_lock": "TOKO",             // Inner: Sales bebas (default)
  "split_direction": "VERTICAL",   // Untuk linear slicing fleet
  "personnel": 8
}
```
**Hasil:**
- 2 fleet, dibagi secara vertikal (Utara-Selatan)
- Di dalam setiap fleet, 8 sales dibagi menjadi beberapa cluster menggunakan BLOCKING
- Sales bebas (tidak ada constraint geografis)

### Contoh 3: Fleet by Kecamatan, Sales Free, Inner = SECTOR SEQUENTIAL
```json
{
  "strategy": "FLEET_SECTOR_SEQUENTIAL",
  "n_fleets": 4,
  "admin_lock": "KECAMATAN",       // Outer: Fleet dibagi by kecamatan
  "sales_lock": "TOKO",             // Inner: Sales bebas
  "personnel": 12
}
```
**Hasil:**
- 4 fleet, masing-masing mendapat beberapa kecamatan penuh
- Di dalam setiap fleet, 12 sales dibagi menjadi sector slices (sequential assignment)
- Sales bebas (tidak ada constraint geografis)

---

## Parameter Tambahan

### `n_fleets` (2-10)
- Jumlah fleet yang akan dibuat
- Jika `n_fleets > total_personnel`, akan di-clamp ke `total_personnel`
- Personnel akan dibagi secara merata ke setiap fleet (menggunakan `np.array_split`)

### `split_direction` (untuk Linear Slicing)
- Hanya berlaku jika `outer_lock = TOKO`
- `VERTICAL`: Potong Utara-Selatan
- `HORIZONTAL`: Potong Timur-Barat

---

## Catatan Penting

1. **Naming Continuity**: Sales cluster naming menggunakan `sales_index_offset` untuk memastikan kontinuitas nomor cluster antar fleet.

2. **Personnel Splitting**: 
   - Contoh: 10 sales / 3 fleets → [4, 3, 3]
   - Menggunakan `np.array_split` untuk distribusi yang adil

3. **Recursive Isolation**: Setiap fleet diproses secara terpisah, memastikan tidak ada cross-fleet contamination.

4. **Default Values**:
   - `sales_lock` default = `TOKO` (jika tidak di-set)
   - `inner_strat` default = `NATURAL` (jika tidak ada keyword yang terdeteksi)

---

## File Terkait

- **Engine Logic:** `app/engine.py` → `process_fleet_partition_strategy()`
- **UI Rendering:** `main.js` → `renderTeamConfigList()`
- **Model Definition:** `app/models/routing.py` → `TeamConfig`
