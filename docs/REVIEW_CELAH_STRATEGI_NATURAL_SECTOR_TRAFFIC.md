# Review Celah Strategi: NATURAL, SECTOR, TRAFFIC

Dokumen ini merangkum **celah (gap) potensial** pada strategi routing selain FLEET. **FLEET sengaja tidak diubah** — hanya NATURAL, SECTOR, dan TRAFFIC yang direview.

---

## Ringkasan Celah

| # | Celah | Strategi | Severity | Rekomendasi |
|---|--------|----------|----------|-------------|
| 1 | Toko lebih sedikit dari jumlah sales | Semua | Sedang | Normalisasi eksplisit: 1 toko/sales untuk n toko pertama, sisanya 0 toko |
| 2 | SECTOR/TRAFFIC (smart_slice) tidak jamin bounds ketat | SECTOR, TRAFFIC | Rendah | Opsional: validasi ukuran chunk; fallback angle-slice jika melanggar |
| 3 | Fallback M2 ganjil-only | NATURAL, SECTOR, TRAFFIC | Sedang | Sudah terdokumentasi; pantau log |
| 4 | Lock KEL/KEC: lebih banyak sales daripada kelompok | NATURAL, SECTOR, TRAFFIC | Rendah | Beberapa sales dapat 0 toko; konsisten dengan "if not idxs: continue" |
| - | **Lock KEL/KEC: KMeans pada centroid** | Semua | - | Sudah diimplementasi: koordinat toko diganti centroid KEL/KEC, KMeans tetap dipakai. |
| 5 | NATURAL tanpa k_means_constrained | NATURAL | Tinggi (env) | Sudah di-handle: RuntimeError + pesan install |
| 6 | work_days ekstrem (0 atau sangat besar) | Semua | Rendah | Dijaga max(1, int(work_days)); edge 0→1 |
| 7 | Pool kosong | Semua | Rendah | Perlu dicek di pipeline (bukan di engine) |

---

## 1. Toko Lebih Sedikit dari Jumlah Sales (n_stores < n_sales)

**Lokasi:**  
- **NATURAL:** `run_strategy_natural()` — tidak ada penanganan eksplisit saat `len(df) < n_sales`.  
- **SECTOR (SEQUENTIAL):** `run_strategy_sector()` → `smart_slice()`.  
- **TRAFFIC:** `_process_traffic_day_first()` per hari sudah handle `n_day <= n_sales` (satu toko per sales untuk n_day pertama, sisanya kosong).

**Perilaku saat ini:**

- **NATURAL:**  
  - `_calculate_bounds(n, n_sales, ratio)` dengan `n < n_sales` → `avg < 1` → `size_min` bisa 1.  
  - KMeansConstrained(n_clusters=n_sales, size_min=1, …) dengan n titik → **infeasible** (butuh minimal n_sales titik).  
  - Exception → fallback angle-slice.  
  - Di fallback, `_compute_chunk_sizes(n, n_sales, min_sz, max_sz)` karena `mn * k > n` pakai equal split → ukuran [1,1,…,1,0,0,…].  
  - Hasil: beberapa sales dapat 1 toko, beberapa **0 toko**. Tidak error, tapi tidak ada penanganan eksplisit di awal.

- **SECTOR (SEQUENTIAL):**  
  - `smart_slice(df_sorted, n_sales, bounds[0], bounds[1])` dengan `n_pts < n_sales` → window search bisa menghasilkan potongan yang overlap/aneh → **beberapa chunk kosong**.  
  - Downstream: `if not idxs: continue` → sales dengan 0 toko tidak dapat baris rute. Konsisten, tapi beberapa “slot” sales kosong.

- **TRAFFIC:**  
  - Per hari sudah eksplisit: `n_day <= n_sales` → satu toko per sales untuk n_day pertama, sisanya list kosong. Tidak ada celah logika.

**Rekomendasi:**  
- Di **NATURAL** dan **SECTOR** (dan di FLEET jika nanti pool kecil per fleet): tambah guard di awal (atau di pipeline sebelum panggil strategi), mis.  
  - Jika `len(df) <= 0`: return/empty.  
  - Jika `len(df) < n_sales`: alokasi eksplisit 1 toko per sales untuk toko 1..n, sisanya 0 toko (sama seperti TRAFFIC).  
- Opsional: satu helper `_normalize_chunks_for_small_pool(df, n_sales, bounds)` yang dipakai NATURAL/SECTOR agar perilaku seragam.

---

## 2. SECTOR / TRAFFIC: smart_slice Tidak Menjamin Bounds Ketat

**Lokasi:** `smart_slice()` dipakai oleh `run_strategy_sector()` dan `run_strategy_traffic()` (termasuk inner TRAFFIC di FLEET).

**Perilaku:**  
- Potongan didasarkan **gap terbesar** dalam window (min_sz .. max_sz).  
- Ukuran chunk **tidak divalidasi** setelah potongan; dalam kondisi ekstrem (mis. banyak toko berhimpit di satu sisi), chunk bisa **keluar dari [min_sz, max_sz]**.

**Dampak:**  
- Kadang satu sales dapat sedikit di luar rentang toleransi (balance_ratio). Jarang ekstrem.

**Rekomendasi:**  
- **Rendah prioritas:** Setelah `smart_slice`, cek apakah ada chunk di luar `[min_sz, max_sz]`. Jika ya, bisa fallback ke potongan strict by angle (seperti NATURAL fallback) agar bounds dijamin.  
- Atau terima sebagai trade-off: SECTOR/TRAFFIC mengutamakan **kontinuitas geografis (gap)**, bounds hanya panduan.

---

## 3. Fallback M2 Ganjil-Only (Pekan Genap Kosong)

**Lokasi:**  
- TRAFFIC: `_process_traffic_day_first()` — blok M2 per (hari, sales).  
- NATURAL: `process_sales_team_routes()` — blok M2 per (sales, hari).  
- SECTOR ALTERNATING: `_process_sector_alternating()` — blok M2 per blok (sales, day).

**Perilaku:**  
- Jika KMeansConstrained(2) gagal (exception atau jarang sekali validasi), fallback **ganjil-only**: semua toko `visit_ganjil=True`, `visit_genap=False`.  
- Pekan genap = 0 kunjungan untuk blok itu.

**Sudah terdokumentasi:** `docs/FALLBACK_ENGINE.md` — risiko dan saran pantau log.

**Rekomendasi:**  
- Tidak ubah logika; pastikan log warning mudah dilacak (`TRAFFIC M2 failed`, `M2 bi-weekly split failed`, `SECTOR ALTERNATING M2 failed`).  
- Opsional: tambah metrik/alert jika fallback M2 ganjil-only dipakai (mis. counter per plan).

---

## 4. Lock KELURAHAN/KECAMATAN: Jumlah Kelompok < Jumlah Sales

**Lokasi:**  
- NATURAL/SECTOR: `_admin_lock_labels()`.  
- TRAFFIC: `_process_traffic_day_first()` — per hari, kelompok per lock_col; `_traffic_groups_assign_kmeans()` atau `np.minimum(np.arange(n_gd), n_sales - 1)`.

**Perilaku:**  
- Jika `n_groups < n_sales`: sebagian sales dapat **0 kelompok** (0 toko).  
- Downstream: `if not idxs: continue` → tidak ada baris rute untuk sales tersebut.  
- Di `_admin_lock_labels`, kelompok yang tidak kebagian cluster di-map ke cluster 0 (`fillna(0)`), sehingga tidak ada toko “hilang”.

**Kesimpulan:**  
- Bukan bug; by design. Beberapa sales bisa “kosong” saat wilayah lock besar (mis. 3 kecamatan, 5 sales).  
- Celah hanya dari sisi bisnis: apakah tim menerima sales tanpa toko; tidak ada celah teknis.

---

## 5. NATURAL Tanpa Library k_means_constrained

**Lokasi:** `run_strategy_natural()`.

**Perilaku:**  
- Jika `KMeansConstrained is None` → `raise RuntimeError("k_means_constrained is required for NATURAL strategy. Install: pip install k-means-constrained")`.  
- Pipeline harus handle exception (tidak silent fallback ke strategi lain tanpa konfigurasi).

**Rekomendasi:**  
- Pastikan dependency tercantum di `requirements.txt` dan env production terinstall.  
- Tidak perlu ubah engine; ini celah environment, bukan logika.

---

## 6. work_days Ekstrem

**Lokasi:** Semua path memakai `work_days_actual = max(1, int(work_days))`.

**Perilaku:**  
- work_days = 0 atau negatif → 1 hari.  
- work_days sangat besar (mis. 100) → 100 hari; bounds per hari dari BUFFER HARIAN tetap dipakai.  
- Edge case: jumlah toko < work_days → `_assign_days_geographic` sudah handle dengan `np.minimum(np.arange(n_sub), work_days_actual - 1)`.

**Kesimpulan:**  
- Tidak ada celah kritis; hanya pastikan UI/input tidak mengizinkan nilai tidak masuk akal jika diinginkan.

---

## 7. Pool Kosong (0 toko)

**Lokasi:**  
- Engine menerima `df` dari pipeline. Jika `df` kosong, berbagai fungsi bisa return list kosong / array kosong.  
- Contoh: `run_strategy_natural` dengan n=0 → bounds (min_sz, max_sz) tetap dihitung; KMeansConstrained bisa error atau return array kosong.

**Rekomendasi:**  
- Di **pipeline** (create/plan): sebelum panggil engine, cek `if df_pool.empty or len(df_pool) == 0` → return/skip dengan pesan jelas.  
- Di engine: opsional guard di awal `process_sales_team_routes` / `_process_traffic_day_first` / `_process_sector_alternating`: jika `len(df)==0` return early. Saat ini sebagian path sudah aman (mis. loop per hari/sales skip jika mask kosong), tapi guard eksplisit di awal lebih aman.

---

## 8. Konsistensi Bounds dan Fallback

- **BUFFER HARIAN** hanya dipakai di **level hari** (NATURAL, SECTOR, TRAFFIC). Sudah konsisten.  
- **balance_ratio** dipakai di: bagi sales, M2, lock cluster. Sudah konsisten.  
- **Fallback** (angle-slice, ganjil-only, 50–50 split) terdokumentasi di `FALLBACK_ENGINE.md` dan bounds dihormati kecuali fallback M2 ganjil-only.

Tidak ada celah tambahan yang ditemukan di konsistensi bounds/fallback.

---

## 9. SECTOR: SEQUENTIAL vs ALTERNATING vs Lock

- **SEQUENTIAL:** Sales dulu (run_strategy_sector → smart_slice), lalu hari (geografis), lalu M2. Lock KEL/KEC dipakai di level sales lewat `_admin_lock_labels` (hanya saat path NATURAL/SECTOR SEQUENTIAL dengan lock).  
- **ALTERNATING:** Blok = n_sales * work_days; round-robin (blok k → sales k % n_sales, day k // n_sales). Lock dihormati di `_sector_alternating_blocks` (kelompok utuh, urut bearing).  
- **Docs** `STRATEGI_SECTOR_URUTAN_PEMBAGIAN.md` sesuai implementasi (round-robin vs consecutive).

Tidak ada celah logika SEQUENTIAL vs ALTERNATING atau lock.

---

## 10. TRAFFIC: Lock di Level Sales per Hari

- Hari dibagi **per toko** (tanpa lock) dengan BUFFER HARIAN.  
- Per hari, toko dibagi ke n_sales **dengan lock** (satu KEL/KEC utuh per sales).  
- M2 per (hari, sales) bisa per toko (KMeans) atau per kelompok jika lock (centroid KMeans).

Sesuai `DAMPAK_LOCK_TOLERANSI_BUFFER.md`. Tidak ada celah.

---

## Prioritas Perbaikan (Opsional)

1. **Tinggi (konsistensi):** Normalisasi pool kecil di NATURAL dan SECTOR (n_stores < n_sales) agar sama seperti TRAFFIC: alokasi eksplisit 1 toko per sales untuk n pertama, sisanya 0.  
2. **Rendah:** Guard pool kosong di awal pipeline/engine.  
3. **Rendah:** Validasi chunk `smart_slice` vs bounds + fallback angle-slice (jika ingin jaminan bounds ketat untuk SECTOR/TRAFFIC).  
4. **Monitoring:** Log/alert saat fallback M2 ganjil-only dipakai.

FLEET sengaja tidak diubah; review ini hanya untuk NATURAL, SECTOR, dan TRAFFIC.
