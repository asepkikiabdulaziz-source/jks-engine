# Review Komprehensif: `app/engine.py`

**Tanggal:** 2025-02-18  
**Scope:** JKS SFA Engine – modul partisi wilayah dan pembuatan rute (clean architecture).

---

## 1. Ringkasan Eksekutif

| Aspek | Nilai | Catatan |
|-------|--------|--------|
| **Struktur** | ✅ Baik | Bagian jelas: Math → Partitioning → Strategy → Pipeline → Fleet |
| **Kebenaran logika** | ✅ Solid | Haversine, TSP star-pattern, smart_slice gap-based, strategi konsisten |
| **Error handling** | ⚠️ Cukup | Ada fallback M2 & NATURAL; parameter tidak divalidasi ketat |
| **Kinerja** | ⚠️ Perlu perhatian | `iterrows()`/`apply()` pada DataFrame besar; list comp di `solve_tsp` |
| **Integrasi** | ⚠️ Risiko | `engine_next` mengimpor simbol yang tidak diekspor oleh `engine.py` |
| **Type hints** | ❌ Minimal | Hampir tidak ada; menyulitkan refactor dan IDE |

**Kesimpulan:** Engine ini layak dipakai untuk engine "CURRENT" dan menjadi basis routing. Perlu penambahan type hints, validasi input, dan perbaikan integrasi dengan `engine_next` (impor dari `constants` / modul bersama).

---

## 2. Arsitektur & Struktur File

### 2.1 Bagian-bagian (sesuai komentar)

1. **Math Core (baris ~24–92)**  
   - `haversine`, `bearing`, alias `haversine_distance` / `calculate_bearing`  
   - `solve_tsp` (star pattern dari depot)  
   - `_hilbert_curve`, `normalize` untuk strategi Hilbert  

2. **Partitioning (baris ~94–163)**  
   - `_calculate_bounds` (target ukuran cluster dengan buffer)  
   - `smart_slice` (potong urutan by “celah terbesar”)  

3. **Strategy (baris ~165–211)**  
   - NATURAL (KMeansConstrained), HILBERT, TRAFFIC, SECTOR, BLOCKING  

4. **Pipeline (baris ~213–337)**  
   - `process_sales_team_routes`: konfigurasi → eksekusi strategi → sequencing → hasil rute  

5. **Fleet (baris ~339–369)**  
   - `process_fleet_partition_strategy`: split by latitude lalu proses per sub-tim  

Pemisahan tanggung jawab jelas; cocok untuk penambahan strategi baru tanpa mengacaukan math core.

### 2.2 Dependency

- **Wajib:** `numpy`, `pandas`, `scipy.spatial.distance.cdist` (cdist tidak dipakai di kode yang ada; bisa dihapus dari import jika memang tidak dipakai).
- **Opsional:** `k_means_constrained` – jika tidak ada, strategi NATURAL dan M2 bi-weekly fallback ke alternatif (NATURAL raise, M2 pakai split index).

**Rekomendasi:** Hapus `from scipy.spatial.distance import cdist` jika tidak digunakan, atau gunakan untuk substitusi perhitungan jarak yang lebih vektor jika ingin optimasi.

---

## 3. Math Core – Kebenaran & Konsistensi

### 3.1 Haversine & Bearing

- **Haversine:** Implementasi standar, R = 6371 km. Mendukung skalar dan array (karena pakai `np.radians`/`np.sin`/…).
- **Bearing:** Formula standar atan2; hasil (0–360) dengan `(deg + 360) % 360`.

Keduanya dipakai konsisten di strategi dan sequencing; tidak ada inkonsistensi yang terlihat.

### 3.2 `solve_tsp`

- Input: subset toko + koordinat depot.
- Output: daftar `customer_code` terurut berdasarkan jarak ke depot (star pattern, bukan TSP lengkap).
- Edge case: `df_subset` None/kosong → `[]`; satu baris → list satu elemen.
- Kolom: mendukung `latitude`/`longitude` dan `C_LAT`/`C_LONG`.

**Catatan:** Nama “TSP” bisa menyesatkan (ini nearest-neighbor dari depot). Nama seperti `order_stores_by_depot_distance` atau docstring yang sangat eksplisit akan mengurangi salah paham.

### 3.3 Hilbert & normalize

- `_hilbert_curve`: order=16, koordinat dinormalisasi 0–1; konsisten dengan penggunaan di `run_strategy_hilbert`.
- `normalize`:  
  - Perbaikan aspect ratio dengan `cos(lat_mean)` untuk longitude.  
  - `np.nan_to_num(..., 0.0)` – NaN/Inf jadi 0; untuk data kotor bisa memindahkan titik ke (0,0). Bisa dipertimbangkan filter “invalid coords” sebelum normalize.

---

## 4. Partitioning Engine

### 4.1 `_calculate_bounds(n_total, n_sales, balance_ratio)`

- `n_sales <= 0` → return `(0, n_total)` (aman).
- Buffer 15% atau minimal 3 toko; untuk `balance_ratio >= 0.95` range dikerucutkan.
- Return `(mn, max(mx, mn+2))` memastikan range minimal 2.

**Potensi masalah:** Tidak ada pengecekan `balance_ratio` di luar [0, 1]. Nilai negatif atau > 1 bisa menghasilkan `mn`/`mx` aneh. Disarankan clamp atau validasi.

### 4.2 `smart_slice(df_sorted, n_sales, min_sz, max_sz)`

- Menggunakan kolom `C_LAT`, `C_LONG` (hardcoded). Jika `df_sorted` tidak punya kolom ini akan error.
- Logika: gap antar titik berurutan (Euclidean di ruang lat/long – bukan Haversine). Untuk jarak dekat dan hanya urutan relatif, biasanya masih masuk akal.
- Window search: `ideal ± 20%` target, dibatasi `min_sz`/`max_sz` dan sisa sales.
- Edge: `start >= end` → potong di `ideal`; aman.

**Saran:** Validasi kolom di awal; atau parameter `coord_cols` agar bisa dipakai untuk DataFrame dengan nama kolom lain.

---

## 5. Strategi (Strategy)

### 5.1 NATURAL (KMeansConstrained)

- Jika `KMeansConstrained` None → `RuntimeError` dengan pesan install. Jelas dan aman.
- `random_state=42` untuk reproducibility.

### 5.2 HILBERT / TRAFFIC / SECTOR / BLOCKING

- Semua mengisi kolom skor lalu memanggil `smart_slice`; konsisten.
- TRAFFIC/SECTOR membutuhkan `center` (depo); BLOCKING membutuhkan `direction`. Parameter di pipeline diambil dari `team` dan `(depo_lat, depo_lon)`.

### 5.3 Fallback strategi

- Baris 246: `else: ... run_strategy_natural` – string strategi tidak dikenal → NATURAL. Perilaku masuk akal.

---

## 6. Pipeline Utama: `process_sales_team_routes`

### 6.1 Alur

1. Copy pool, reset index, baca strategi & personnel & balance_ratio.
2. Pool kosong → return `[], df`.
3. Hitung bounds, pilih strategi, dapat `chunks` (list of index list) dan `sort_col`.
4. Untuk tiap chunk: nama sales, urutkan sub (CENTROID / sort_col / C_LAT), bagi ke `work_days` dengan `np.array_split`.
5. Per hari: (opsional) re-sort; assign visit_ganjil/visit_genap (M1 vs M2); bangun baris rute dengan visit_order.

### 6.2 Sumber kebenaran data

- `uuid_map = df_master.set_index('customer_code')['id'].to_dict()` – asumsi `df_master` punya `customer_code` dan `id`. Jika tidak, `.get(uid, uid)` fallback ke `customer_code` sebagai string.
- `day_names = constants.DAY_NAMES` (0–6 → Senin–Minggu). `d_idx` adalah indeks hari dalam minggu kerja (0 .. work_days-1); `d_idx % 7` untuk indeks nama hari. Untuk work_days ≤ 7 mapping masuk akal.

### 6.3 M2 (bi-weekly)

- Jika M2 dan n_day ≥ 2: pakai KMeansConstrained 2 cluster untuk ganjil/genap; constraint 40%–60% dari constants.
- Jika KMeansConstrained gagal atau tidak ada: fallback ganjil-only atau split index (separuh ganjil, separuh genap).
- M1: semua toko ganjil & genap.

### 6.4 Bug / inkonsistensi minor

- **Baris 319:** `day_sub["_genap"] = True if not is_m2 else (n_day == 0)`  
  Untuk M2 dengan tepat 1 toko (`n_day == 1`), `_genap` = False. Artinya satu toko hanya visit_ganjil. Perlu konfirmasi bisnis: apakah satu toko di M2 memang hanya minggu ganjil atau juga genap. Jika seharusnya keduanya, ubah menjadi `True` saat `n_day <= 1` untuk M2.

- **Parameter tidak dipakai:** `target_buffer_percent` tidak digunakan di dalam fungsi. Tetap ada di signature untuk kompatibilitas dengan pemanggil; perlu didokumentasikan (“reserved for future use” atau hapus dari signature jika tidak akan dipakai).

### 6.5 Kinerja

- `df.apply(lambda r: haversine(...), axis=1)` dan `day_sub.apply(..., axis=1)` – untuk ratusan/ribuan baris lebih lambat daripada vektorisasi penuh. Disarankan versi vektor (broadcast lat/lon) untuk haversine.
- `for _, row in day_sub.iterrows()` – iterrows lambat. Bisa diganti dengan iterasi over `.itertuples()` atau konstruksi bulk (list of dict dari array/Series).

---

## 7. Fleet: `process_fleet_partition_strategy`

- `n_fleets <= 1` → delegasi penuh ke `process_sales_team_routes`.
- `n_fleets > 1`:  
  - Sort by `C_LAT` descending, `np.array_split(df_pool, n_fleets)`.  
  - Setiap part dapat `per_fleet = max(1, int(team.personnel / n_fleets))` personil.  
  - SubTeam clone via `SubTeam(team)` dengan `__dict__.copy()`; strategy string di-strip "FLEET"/"PARTITION" lalu fallback "NATURAL".  
  - Return: `(all_res, df_pool)` dengan `df_pool` sudah di-sort.

**Catatan:**

- Return type: saat n_fleets > 1 yang dikembalikan adalah `(all_res, df_pool)` (bukan `(results, df)` dari proses terakhir). Konsisten dengan kontrak “hasil gabungan + pool”.
- Pembagian personil: `int(team.personnel / n_fleets)` bisa membuat total personil sedikit lebih kecil dari `team.personnel` (pembulatan ke bawah). Jika perlu total tetap, bisa dibagi dengan sisa ditempatkan di fleet pertama atau didistribusikan.

---

## 8. Integrasi dengan `engine_next`

`app/engine_next/core.py` mengimpor dari `app.engine`:

- `BLOCKING_DOMINANT_WEIGHT`, `BLOCKING_SECONDARY_WEIGHT`
- `DEFAULT_SALES_NAME`, `DAY_NAMES`, `DAY_CLUSTER_*`, `KMEANS_RANDOM_STATE`
- `normalize_coords_to_km`, `normalize_coords_weighted`, `spatial_sort_fallback`
- `solve_tsp`

Di **engine.py** saat ini:

- **Tidak ada** `BLOCKING_*`, `DEFAULT_SALES_NAME`, `DAY_NAMES`, `KMEANS_RANDOM_STATE` – semuanya ada di `app.core.constants`.
- **Tidak ada** `normalize_coords_to_km`, `normalize_coords_weighted`, `spatial_sort_fallback` – tidak didefinisikan di engine.py.

Akibat: saat engine version “NEXT” dipakai dan `engine_next` di-import, **ImportError** akan terjadi.

**Rekomendasi:**

- Di **engine_next**: impor konstanta dari `app.core.constants`; impor `normalize_coords_to_km`, `normalize_coords_weighted`, `spatial_sort_fallback` dari modul yang benar (atau implementasi di engine_next jika memang hanya dipakai di sana).
- Atau di **engine.py**: re-export dari constants + tambah/implement tiga fungsi tersebut di engine jika diinginkan satu pintu untuk “routing math”. Pilihan tergantung apakah engine.py ingin tetap “minimal” atau menjadi facade.

---

## 9. Rekomendasi Perbaikan (Prioritas)

### Tinggi

1. **Integrasi engine_next**  
   Perbaiki impor di `engine_next/core.py` (constants dari `app.core.constants`; tiga fungsi normalize/spatial dari modul yang mendefinisikannya atau tambah di engine).

2. **Validasi input**  
   - `process_sales_team_routes`: validasi `work_days`, `team.personnel`, dan kolom wajib di `df_pool`/`df_master` (minimal `C_LAT`, `C_LONG`, `customer_code`).  
   - `_calculate_bounds`: clamp atau tolak `balance_ratio` di luar [0, 1] (atau [MIN, MAX] dari constants).

3. **Type hints**  
   Tambah anotasi untuk parameter dan return (DataFrame, List[Dict], Tuple, Optional) agar refactor dan pemeliharaan lebih aman.

### Sedang

4. **Kinerja**  
   - Ganti `apply(axis=1)` haversine dengan versi vektor (broadcast).  
   - Ganti `iterrows()` dengan `itertuples()` atau konstruksi bulk.

5. **Dokumentasi**  
   - Docstring untuk fungsi publik (args, return, edge cases).  
   - Catat bahwa `target_buffer_percent` saat ini tidak digunakan.  
   - Jelaskan perbedaan M1 vs M2 (visit_ganjil/genap) di docstring pipeline.

6. **M2 satu toko**  
   Konfirmasi requirement: satu toko di M2 apakah hanya ganjil atau ganjil+genap; sesuaikan `_genap` untuk `n_day == 1`.

### Rendah

7. Hapus import `cdist` jika tidak dipakai; atau gunakan untuk substitusi perhitungan jarak.
8. `smart_slice`: validasi kolom `C_LAT`/`C_LONG` atau parameter kolom.
9. Nama `solve_tsp` vs perilaku (star pattern): ganti nama atau perjelas di docstring.

---

## 10. Checklist Cepat

| Item | Status |
|------|--------|
| Haversine/bearing konsisten | ✅ |
| Edge case df kosong/1 baris | ✅ |
| Strategi fallback (unknown → NATURAL) | ✅ |
| KMeansConstrained optional (NATURAL/M2) | ✅ |
| Return type fleet (all_res, df_pool) | ✅ |
| Type hints | ❌ |
| Validasi balance_ratio / personnel / work_days | ❌ |
| Penggunaan target_buffer_percent | ❌ (unused) |
| Ekspor untuk engine_next | ❌ (symbol hilang) |
| Optimasi apply/iterrows | ❌ |

---

**Penutup:** `engine.py` secara logika dan struktur siap dipakai sebagai engine “CURRENT”. Prioritas terbesar adalah memperbaiki ketergantungan `engine_next` pada simbol yang tidak ada di engine, lalu validasi input dan type hints untuk stabilitas jangka panjang.
