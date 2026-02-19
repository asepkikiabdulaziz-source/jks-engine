# Fallback di Engine Routing

Dokumen ini menjelaskan **semua fallback** di engine: kapan dipakai, apa yang terjadi, dan apakah **bounds** (BUFFER HARIAN / Toleransi Target Sales) tetap dihormati. Ini menjawab kekhawatiran: *“Apa yang terjadi kalau KMeans gagal atau melanggar batas?”*

---

## Ringkasan

| Lokasi | Pemicu | Perilaku fallback | Bounds dihormati? |
|--------|--------|-------------------|-------------------|
| **Bagi hari (geo)** | KMeans gagal atau hasil melanggar size_min/size_max | Urut sudut dari centroid → potong dengan `_compute_chunk_sizes` | ✅ Ya (dari BUFFER HARIAN) |
| **TRAFFIC: bagi sales per hari** | KMeans gagal atau `_validate_counts` gagal | Urut jarak dari depo → potong dengan bounds | ✅ Ya (balance_ratio) |
| **TRAFFIC: M2 per (hari,sales)** | KMeansConstrained(2) gagal | **Ganjil-only** (semua toko ganjil, genap kosong) | ❌ Tidak seimbang |
| **NATURAL: M2** | KMeansConstrained(2) gagal | Ganjil-only, atau split index 50–50 | 50–50: ✅; ganjil-only: ❌ |
| **Lock KEL/KEC: centroid** | KMeans gagal atau hasil melanggar bounds | Urut sudut dari centroid global → potong dengan bounds | ✅ Ya (smin/smax) |
| **NATURAL: bagi sales** | KMeans gagal atau hasil melanggar bounds | Urut sudut dari centroid → potong dengan `_compute_chunk_sizes` | ✅ Ya (bounds dari balance_ratio) |

---

## Kapan strategi dikatakan gagal sehingga fallback dipanggil?

Strategi (path KMeans) **gagal** dan engine memanggil fallback hanya dalam dua kondisi berikut.

### 1. KMeansConstrained melempar exception

- **Artinya:** Library `k_means_constrained` gagal (tidak menemukan partisi feasible, error numerik, atau bug).
- **Di mana:** Semua level yang memakai KMeans (bagi hari, bagi sales, M2, centroid kelompok). Begitu `fit_predict(...)` melempar exception, blok `except` menangkap dan jalankan fallback.
- **Contoh:** Jumlah toko sangat tidak seimbang vs `n_clusters` sehingga constraint `size_min`/`size_max` tidak feasible; atau data NaN/Inf.

### 2. Hasil KMeans tidak lulus validasi bounds

- **Artinya:** `fit_predict` berhasil mengembalikan labels, tapi ada cluster yang **jumlah anggotanya di luar** `[size_min, size_max]` (dicek dengan `_validate_counts`).
- **Di mana:**  
  - Bagi hari (geo), NATURAL bagi sales, lock KEL/KEC centroid: setelah dapat `lbl`, kita cek `_validate_counts(...)`; jika `False` → fallback.  
  - TRAFFIC bagi sales per hari: jika validasi gagal kita `raise RuntimeError("sales labels violated bounds")`, lalu exception itu ditangkap oleh `except` yang sama → fallback.
- **Penyebab bisa:** Bug/edge case di library, atau bound yang terlalu ketat sehingga solusi KMeans “nyaris” feasible tapi keluar sedikit.

**Ringkas:** Fallback dipanggil **hanya** jika (1) **exception** dari KMeans, atau (2) **validasi bounds gagal** pada hasil KMeans. Tidak ada kondisi lain (mis. “strategi gagal karena urutan toko jelek”) — selama tidak exception dan tidak melanggar bounds, hasil KMeans **tidak** diganti fallback.

---

## 1. Bagi hari (geografis) — NATURAL / TRAFFIC

**Lokasi:** `_assign_days_geographic(sub, work_days, target_buffer_percent)`.

**Pemicu fallback:**
- `KMeansConstrained(...).fit_predict(coords)` melempar exception, atau
- Hasil labels **melanggar** `size_min`/`size_max` (dicek dengan `_validate_counts`).

**Perilaku fallback:**
1. Hitung centroid toko.
2. Urutkan toko berdasarkan **bearing (sudut)** dari centroid.
3. Hitung ukuran per hari: `_compute_chunk_sizes(n_sub, work_days, size_min, size_max)` → selalu memenuhi `[size_min, size_max]` bila feasible.
4. Beri label hari dengan `_labels_from_sorted_order` sesuai urutan dan sizes.

**Jaminan:** Fallback **selalu memakai** `size_min`/`size_max` dari BUFFER HARIAN. Jumlah toko per hari tetap dalam batas yang diinginkan.

---

## 2. TRAFFIC: Bagi N sales per hari

**Lokasi:** `_process_traffic_day_first()` — per `day_sub` (toko satu hari).

**Pemicu fallback:**
- `KMeansConstrained(n_sales, size_min, size_max).fit_predict(coords)` melempar exception, atau
- Hasil labels **tidak lulus** `_validate_counts(labels, n_sales, bounds_day[0], bounds_day[1])`.

**Perilaku fallback:**
1. Urutkan toko berdasarkan **jarak dari depo** (`haversine`).
2. `sizes = _compute_chunk_sizes(n_day, n_sales, bounds_day[0], bounds_day[1])`.
3. `sales_chunks = _chunks_from_sorted_indices(block_sorted.index, sizes)`.

**Jaminan:** Fallback memakai **bounds dari balance_ratio** (`bounds_day`). Jumlah toko per sales per hari tetap dalam batas.

---

## 3. TRAFFIC / NATURAL: M2 (bagi ganjil/genap)

**Lokasi:**  
- TRAFFIC: per (hari, sales) di `_process_traffic_day_first()`.  
- NATURAL: per (sales, hari) di `process_sales_team_routes()` (blok M2 bi-weekly).

**Pemicu fallback:**
- `KMeansConstrained(n_clusters=2, size_min=..., size_max=...).fit_predict(coords)` melempar exception.

**Perilaku fallback (dua varian):**

| Varian | Kapan | Perilaku | Bounds |
|--------|--------|----------|--------|
| **Ganjil-only** | KMeans gagal dan tidak ada alternatif | Semua toko `visit_ganjil=True`, `visit_genap=False` | ❌ Pekan genap dapat 0 toko |
| **Split index** | Ada path yang pakai split 50–50 (mis. NATURAL M2 dengan `mid = n_day // 2`) | Separuh pertama index = ganjil, separuh kedua = genap | ✅ Jumlah merata |

**Risiko:** Fallback **ganjil-only** adalah last-resort ekstrem: satu pekan dapat semua toko, pekan lain kosong. Hanya dipakai jika KMeans(2) benar-benar gagal. Disarankan pantau log: `[engine] TRAFFIC M2 per (hari,sales) failed` / `M2 bi-weekly split failed`.

---

## 4. Lock KELURAHAN/KECAMATAN: pembagian kelompok ke N sales

**Lokasi:** `_traffic_groups_assign_kmeans(groups, n_clusters, size_min, size_max)`.

Ini mengelompokkan **centroid kelompok** (bukan toko individual) ke `n_clusters` sales. Dipakai saat lock KELURAHAN/KECAMATAN di TRAFFIC.

**Pemicu fallback:**
- `KMeansConstrained(...).fit_predict(centroids)` melempar exception.

**Perilaku fallback (sebelum perbaikan):**
- `spatial_sort_fallback(centroids, n_clusters)`: urut berdasarkan **latitude**, bagi jadi `n_clusters` chunk **ukuran merata** (tanpa memakai `size_min`/`size_max`).

**Perilaku fallback (setelah perbaikan):** Urut centroid berdasarkan **sudut dari centroid global**, lalu `_compute_chunk_sizes(n_g, n_clusters, smin, smax)` dan `_labels_from_sorted_order`. Bounds dihormati.

---

## 5. NATURAL: Bagi sales (level pertama)

**Lokasi:** `run_strategy_natural(df, n_sales, bounds, team)`.

**Saat ini (setelah diperkuat):**  
- Validasi hasil KMeans dengan `_validate_counts`.  
- Jika KMeans gagal (exception) atau hasil melanggar bounds: fallback **strict** — urut toko berdasarkan **sudut dari centroid**, lalu `_compute_chunk_sizes(n, n_sales, min_sz, max_sz)` dan `_labels_from_sorted_order`. Chunks dibangun dari labels. Tetap **satu toko satu sales** dan jumlah toko per sales dalam bounds.  
- Jika library `k_means_constrained` tidak ada, tetap RuntimeError (dependency wajib untuk NATURAL).

---

## 6. `_compute_chunk_sizes` — edge feasibility

**Lokasi:** `_compute_chunk_sizes(n_total, n_clusters, size_min, size_max)`.

Digunakan oleh **semua** fallback strict (hari, TRAFFIC sales, dan nanti NATURAL sales).

**Aturan:**
- Jika **feasible** (`size_min * k <= n_total <= size_max * k`): mengisi chunk dalam `[size_min, size_max]`, `sum(sizes) = n_total`.
- Jika **tidak feasible** (terlalu sedikit/ banyak toko untuk constraint): fallback internal = **equal split** (base + remainder). Dalam kasus ini ukuran chunk bisa **keluar** dari `[size_min, size_max]` (mis. satu cluster 34, constraint 40–60).

Ini sengaja: agar selalu ada solusi (tidak hang). Yang memanggil (BUFFER HARIAN / balance_ratio) diharapkan memilih parameter yang feasible untuk data normal.

---

## Rekomendasi

1. **Pantau log** untuk semua pesan `[engine] ... fallback ...` agar tahu kapan fallback jalan.
2. **BUFFER HARIAN** dan **Toleransi Target Sales** tetap dipakai di semua fallback strict (hari, TRAFFIC sales); fallback **tidak** mengabaikan bounds.
3. **M2 ganjil-only** adalah last-resort; bila sering muncul, pertimbangkan perbaikan data atau constraint (mis. jumlah toko minimum per blok).
4. Setelah pengetatan kode: **NATURAL sales** dan **centroid lock** fallback juga menghormati bounds, sehingga kekhawatiran “fallback itu sendiri” bisa dikurangi: fallback = “cara lain yang tetap aman (respect bounds)” bukan “tanpa aturan”.
