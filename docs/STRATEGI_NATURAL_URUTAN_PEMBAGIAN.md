# Strategi NATURAL – Urutan Pembagian (Sales → Hari → Pekan)

Dokumen ini menjelaskan **logic urutan pembagian** untuk strategi **NATURAL** di engine routing: mulai dari **bagi sales**, lalu **bagi hari**, lalu **bagi pekan** (M1/M2).

---

## Ringkasan Urutan

```
Semua toko (pool)
    │
    ▼ ① BAGI SALES (KMeansConstrained, n_clusters = n_sales)
    │     → Setiap sales dapat 1 cluster toko (wilayah sendiri, no overlap)
    │
    ▼ ② Di dalam tiap cluster sales: BAGI HARI (KMeansConstrained, n_clusters = work_days)
    │     → Setiap hari dapat 1 sub-zona (Senin zona A, Selasa zona B, ...)
    │
    ▼ ③ Di dalam tiap sub-zona hari: BAGI PEKAN (M1 atau M2)
    │     M1: semua toko ganjil+genap (visit tiap minggu)
    │     M2: KMeansConstrained 2 cluster → ganjil vs genap (visit minggu ganjil / minggu genap)
    │
    ▼ ④ Output: baris rute (store_id, sales_person_name, day_of_week, visit_ganjil, visit_genap, visit_order)
```

---

## ① BAGI SALES (Partisi per sales person)

**Lokasi kode:** `run_strategy_natural()` + pemanggil di `process_sales_team_routes()`.

**Input:**
- `df_pool`: semua toko yang div_sls-nya cocok dengan tim ini (sudah punya `C_LAT`, `C_LONG`).
- `n_sales`: jumlah sales (personnel).
- `bounds = (min_sz, max_sz)` dari `_calculate_bounds(len(df), n_sales, balance_ratio)`.

**Logic:**
- **KMeansConstrained** dengan `n_clusters = n_sales`, `size_min`/`size_max` dari bounds.
- Setiap toko dapat **label 0 .. n_sales-1** → satu toko hanya masuk **satu sales**.
- Hasil: **chunks** = list of list index (chunks[i] = indeks toko untuk sales ke-i).

**Bounds (balance):**
- `balance_ratio` (mis. 0.8) dipakai agar jumlah toko per sales tidak terlalu timpang.
- Rumus: `mn = max(1, avg*ratio - buffer)`, `mx = min(n_total, avg*(2-ratio) + buffer)`, buffer = max(3, 15% avg.
- Contoh: 300 toko, 5 sales, ratio 0.9 → avg=60 → bounds mengarah ~54–66 toko per sales.

**Urutan kunjungan per sales (NATURAL):**
- Setelah dapat chunk, toko diurutkan **dari centroid cluster ke pinggir** (jarak ke centroid), agar rute “spiral” dari tengah.

---

## ② BAGI HARI (Partisi per hari kerja)

**Lokasi kode:** `_assign_days_geographic(sub, work_days_actual)` dipanggil **per cluster sales** (per `sub`).

**Input:**
- `sub`: DataFrame toko **satu sales** saja (hasil chunk sales).
- `work_days_actual`: jumlah hari kerja (mis. 6).

**Logic:**
- **KMeansConstrained** dengan `n_clusters = work_days_actual`.
- Constraint ukuran: `size_min = avg * DAY_SPLIT_MIN_RATIO` (0.5), `size_max = avg * DAY_SPLIT_MAX_RATIO` (1.5).
- Setiap toko dapat **label 0 .. work_days-1** → **satu toko hanya masuk satu hari** (Senin/Selasa/...).
- Tujuan: **satu hari = satu zona geografis** agar rute Senin tidak melewati wilayah yang jadwal Selasa.

**Fallback** jika KMeans gagal:
- Urutkan toko berdasarkan **sudut (bearing)** dari centroid, lalu bagi berurutan ke N hari (satu hari ≈ satu sektor).

**Urutan di dalam hari:**
- Untuk NATURAL (sort_col = "CENTROID"): lagi-lagi diurutkan jarak ke **centroid hari itu**, sehingga urutan kunjungan rapi per hari.

---

## ③ BAGI PEKAN (M1 vs M2 – ganjil/genap)

**Lokasi kode:** blok `cycle` / `is_m2` dan KMeansConstrained 2 cluster per `day_sub` di `process_sales_team_routes()`.

**Input:**
- `day_sub`: toko **satu sales** dan **satu hari** (subset setelah bagi sales dan bagi hari).
- `cycle`: "M1" atau "M2" dari konfigurasi tim.

**Logic:**

| Mode | Makna | visit_ganjil | visit_genap |
|------|--------|----------------|-------------|
| **M1** | Mingguan (visit tiap minggu) | True | True |
| **M2** | Dwi-mingguan | True untuk satu cluster, False untuk lainnya | False/True sesuai cluster |

**M2 (bi-weekly):**
- Di **setiap** blok (sales, hari), toko di blok itu dibagi **2 cluster** dengan **KMeansConstrained** (n_clusters=2).
- Constraint: `size_min = n_day * 0.4`, `size_max = n_day * 0.6` (+1) agar mendekati 50-50.
- Cluster 0 → `visit_ganjil=True`, `visit_genap=False`.
- Cluster 1 → `visit_ganjil=False`, `visit_genap=True`.
- Fallback jika KMeans gagal: separuh pertama (urut index) = ganjil, separuh kedua = genap; atau jika hanya 1 toko: ganjil saja.

**Edge case M2:**
- Jika `n_day == 1`: toko itu `visit_ganjil=True`, `visit_genap=False` (satu toko hanya jadwal ganjil).

---

## ④ Output per toko

Untuk setiap toko (setelah melalui ①→②→③) dihasilkan satu baris rute dengan:

- `plan_id`, `store_id`, `sales_person_name`
- `day_of_week`: Senin/Selasa/... (dari label hari, `d_idx % 7`)
- `visit_cycle`: "M1" atau "M2"
- `visit_ganjil`, `visit_genap`: boolean (dari pembagian pekan)
- `visit_order`: urutan kunjungan dalam (sales, hari, ganjil/genap)

---

## Diagram Alur (NATURAL)

```
                    [Pool toko]
                         │
     ┌───────────────────┼───────────────────┐
     ▼                   ▼                   ▼
  Sales 1             Sales 2             Sales N
  (chunk 0)           (chunk 1)           (chunk N-1)
     │                   │                   │
     ▼                   ▼                   ▼
  Bagi 6 hari        Bagi 6 hari        Bagi 6 hari
  (geo cluster)      (geo cluster)      (geo cluster)
     │                   │                   │
  Senin..Sabtu       Senin..Sabtu       Senin..Sabtu
     │                   │                   │
     ▼                   ▼                   ▼
  Per hari:           Per hari:           Per hari:
  M1 → semua          M1 → semua          M1 → semua
  ganjil+genap        ganjil+genap        ganjil+genap
  M2 → cluster        M2 → cluster        M2 → cluster
  ganjil vs genap     ganjil vs genap     ganjil vs genap
     │                   │                   │
     ▼                   ▼                   ▼
  Baris rute          Baris rute          Baris rute
  (visit_order        (visit_order        (visit_order
   per hari)           per hari)           per hari)
```

---

## Referensi Kode

| Tahap | Fungsi / Lokasi |
|-------|------------------|
| Bounds sales | `_calculate_bounds()` (engine.py) |
| Bagi sales (NATURAL) | `run_strategy_natural()` → KMeansConstrained, return chunks + "CENTROID" |
| Urutan kunjungan sales | CENTROID → jarak ke centroid cluster, `sub.sort_values('_final_sort')` |
| Bagi hari | `_assign_days_geographic(sub, work_days)` → KMeansConstrained(work_days) |
| Bagi pekan (M2) | Per `day_sub`: KMeansConstrained(2), size 40%–60%, → _ganjil / _genap |
| Output | Loop `day_sub.iterrows()` → `visit_ganjil`, `visit_genap`, `visit_order` |

---

## Konstanta Penting

- **DAY_SPLIT_MIN_RATIO / MAX_RATIO** (engine.py): 0.5 dan 1.5 untuk constraint jumlah toko per hari.
- **DAY_CLUSTER_MIN_RATIO / MAX_RATIO** (constants): 0.4 dan 0.6 untuk split ganjil/genap di M2.
- **random_state=42** di semua KMeansConstrained agar hasil reproducible.
