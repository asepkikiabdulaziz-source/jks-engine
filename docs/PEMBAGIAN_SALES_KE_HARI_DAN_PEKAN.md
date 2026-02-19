# Pembagian dari Sales ke Hari dan Pekan Ganjil/Genap

Dokumen ini menjelaskan **bagaimana toko yang sudah di-assign ke satu sales** dibagi ke **hari kerja** (Senin–Jumat dsb.) dan ke **pekan ganjil/genap** (M1 vs M2).

---

## 1. Urutan Alur (Ringkas) — Yang Benar

**Urutan yang dipakai:** Setelah dapat **block sales**, (1) **bagi dulu ke N hari kerja (6 HK bila work_days=6)**, lalu (2) **setiap blok hari dibagi 2 (ganjil-genap)** bila M2.

1. **Partisi toko per sales** (strategi NATURAL/HILBERT/dll.) → setiap sales dapat satu **chunk** toko (block sales).
2. **Urutan kunjungan** dalam chunk (mis. dari centroid ke pinggir untuk NATURAL).
3. **Langkah 1 – Bagi chunk ke hari kerja dulu:** chunk dipotong menjadi `work_days` blok (mis. 6 HK). Toko masuk hari ke-0, ke-1, … ke-(work_days-1).
4. **Langkah 2 – Setiap blok hari dibagi 2 (ganjil-genap)** (hanya untuk M2): dalam **tiap blok hari**, toko dibagi jadi dua kelompok → satu `visit_ganjil`, satu `visit_genap`.

Hasil per toko: `day_of_week`, `visit_ganjil`, `visit_genap`, `visit_order`.

---

## 2. Pembagian Sales → Hari Kerja

### 2.1 Engine CURRENT (`app/engine.py`)

- **Input per sales:** `sub` = DataFrame toko untuk sales itu, sudah **diurutkan** (CENTROID / skor strategi).
- **Parameter:** `work_days` (mis. 5).
- **Cara bagi:**

```python
day_splits = np.array_split(sub.index, work_days)
```

- **Artinya:** Indeks toko (urutan kunjungan) **dipotong menjadi `work_days` bagian**.
  - Bagian 1 → hari ke-0 (Senin),
  - Bagian 2 → hari ke-1 (Selasa),
  - …
  - Bagian `work_days` → hari terakhir.
- **Pemetaan hari → nama:** `day_names.get(d_idx % 7, "Senin")` → d_idx 0=Senin, 1=Selasa, … (sampai 6=Minggu). Jadi **hari ke-0 = Senin**, hari ke-1 = Selasa, dsb. (asumsi work_days ≤ 7).

**Sifat:** Pembagian **berurutan**: toko ke-1…k masuk hari 1, toko ke-(k+1)…m masuk hari 2, dst. Karena urutan sudah geometris (centroid/strategi), toko yang berdekatan cenderung satu hari. **Tidak ada constraint balance** per hari di CURRENT; `np.array_split` bisa membuat ukuran hari agak tidak rata (mis. 7, 7, 6, 6, 6).

### 2.2 Engine NEXT (`app/engine_next/core.py`)

- **Fungsi:** `_day_labels(data_s, work_days, target_buffer_percent)`.
- **Cara:** Clustering **KMeansConstrained** dengan:
  - `n_clusters = work_days`,
  - `size_min` / `size_max` dari rata-rata toko per hari ± `target_buffer_percent` (balance per hari).
- Koordinat dinormalisasi ke km lalu di-cluster; setiap toko dapat **label hari** (0 … work_days-1).
- Label hari lalu di-map ke nama hari (Senin, Selasa, …) via `DAY_NAMES`; urutan hari mengikuti rata-rata sudut (`C_ANG`) per cluster agar konsisten (mis. utara → selatan).

**Sifat:** Pembagian **berdasarkan lokasi** dengan **keseimbangan jumlah** per hari (dibatasi buffer %). Hari tidak sekadar “potong urutan” tapi cluster geografis per hari.

---

## 3. Pembagian Pekan Ganjil / Genap (M1 vs M2)

### 3.1 Arti M1 dan M2

- **M1 (cycle mingguan):** Semua toko **dikunjungi setiap minggu**. Di data: `visit_ganjil = True`, `visit_genap = True`.
- **M2 (cycle dua mingguan):** Toko dibagi dua: sebagian hanya **pekan ganjil** (`visit_ganjil = True`, `visit_genap = False`), sebagian hanya **pekan genap** (`visit_ganjil = False`, `visit_genap = True`). Jadi beban per minggu berkurang, tapi tiap toko tidak tiap minggu dikunjungi.

Parameter: `team.cycle` (string), dicek dengan `"M2" in cycle` → pakai aturan M2; selain itu dianggap M1.

### 3.2 Engine CURRENT – Aturan ganjil/genap

Setelah toko dibagi per **hari** (`day_sub` = toko untuk satu sales pada satu hari):

- **Jika M1:**  
  Semua toko hari itu: `visit_ganjil = True`, `visit_genap = True`. Tidak ada split.

- **Jika M2 dan jumlah toko di hari itu ≥ 2:**
  - **Opsi A (utama):** KMeansConstrained **2 cluster** pada koordinat toko hari itu.
    - Constraint ukuran: `size_min = max(1, int(n_day * DAY_CLUSTER_MIN_RATIO))`, `size_max = ...` (pakai `DAY_CLUSTER_MAX_RATIO`). Di constants: min 40%, max 60% dari `n_day`.
    - Cluster 0 → `visit_ganjil = True`, `visit_genap = False`.
    - Cluster 1 → `visit_ganjil = False`, `visit_genap = True`.
  - **Opsi B (fallback jika KMeans gagal):** Split by index: setengah pertama ganjil, setengah kedua genap.

- **Jika M2 dan toko di hari itu cuma 1:**  
  Satu toko itu: `visit_ganjil = True`, `visit_genap = False` (hanya ganjil).

- **Jika M2 dan toko 0:**  
  `visit_genap = True` hanya bila `not is_m2`; untuk M2 tetap False (edge case).

Konstanta (di `app/core/constants.py`):  
`DAY_CLUSTER_MIN_RATIO = 0.4`, `DAY_CLUSTER_MAX_RATIO = 0.6` → dalam satu hari, kelompok ganjil dan genap masing-masing kira-kira 40–60% dari toko hari itu.

### 3.3 Engine NEXT – Aturan ganjil/genap

- **M1:** Semua toko: `Visit_Ganjil = True`, `Visit_Genap = True`.

- **M2:** Untuk **setiap sales** dan **setiap hari** (Senin, Selasa, …):
  - Ambil toko yang sudah di-assign ke sales itu dan ke hari itu.
  - Jika toko di hari itu **< 2**, skip (tidak di-split).
  - Jika ≥ 2: KMeansConstrained 2 cluster (atau spatial_sort_fallback) pada koordinat toko hari itu; constraint 40–60% (DAY_CLUSTER_MIN/MAX_RATIO).  
  - Satu cluster → `Visit_Ganjil=True`, `Visit_Genap=False`; cluster lain → `Visit_Ganjil=False`, `Visit_Genap=True`.

Jadi logika sama dengan CURRENT: **per sales, per hari**, toko di hari itu di-split jadi dua kelompok geografis (ganjil vs genap) dengan constraint 40–60%.

---

## 4. Ringkasan Alur per Engine

### Engine CURRENT

| Langkah | Cara |
|--------|------|
| 1. Partisi per sales | Strategi (NATURAL/dll.) → chunks toko per sales |
| 2. Urutan kunjungan | Per chunk: sort by CENTROID / skor strategi |
| 3. Bagi ke hari | `np.array_split(sub.index, work_days)` → hari 0, 1, …, work_days-1 (Senin, Selasa, …) |
| 4. Ganjil/genap (M2) | Per hari: KMeansConstrained 2 cluster (40–60%) → cluster 0 = ganjil, cluster 1 = genap; fallback: split index 50–50 |

### Engine NEXT

| Langkah | Cara |
|--------|------|
| 1. Partisi per sales | Label dari clustering/strategy (NATURAL/BLOCKING/dll.) |
| 2. Assign hari | `_day_labels(data_s, work_days, target_buffer_percent)` → KMeansConstrained `work_days` cluster (balance ± buffer %) |
| 3. Map hari ke nama | Label hari → DAY_NAMES (urutan by C_ANG) |
| 4. Ganjil/genap (M2) | Per sales, per hari: toko hari itu → KMeansConstrained 2 cluster (40–60%) → ganjil / genap |

---

## 5. Parameter Penting

- **`work_days`**  
  Jumlah hari kerja (mis. 5). Sumber: payload/plan (engine CURRENT) atau `payload.work_days` (NEXT).

- **`team.cycle`**  
  String, mis. `"M1"` atau `"M2"`.  
  - Ada `"M2"` → pakai aturan dua mingguan (split ganjil/genap per hari).  
  - Tidak ada → M1 (semua toko visit_ganjil dan visit_genap True).

- **`DAY_CLUSTER_MIN_RATIO`, `DAY_CLUSTER_MAX_RATIO`**  
  Untuk M2, saat membagi toko dalam satu hari jadi 2 kelompok: min 40%, max 60% per kelompok (constants).

- **`target_buffer_percent`**  
  Di NEXT dipakai untuk balance jumlah toko per hari (`_day_labels`). Di CURRENT tidak dipakai untuk pembagian hari.

---

## 6. Output per Toko (Contoh)

Satu baris di `generated_routes` kira-kira:

- `sales_person_name`: sales yang bertanggung jawab  
- `day_of_week`: Senin / Selasa / … (hari kunjungan)  
- `visit_cycle`: M1 atau M2  
- `visit_ganjil`: apakah dikunjungi di pekan ganjil  
- `visit_genap`: apakah dikunjungi di pekan genap  
- `visit_order`: urutan kunjungan dalam kombinasi (sales + hari + fase ganjil/genap)

Untuk **M1**, setiap toko punya `visit_ganjil = visit_genap = True`. Untuk **M2**, setiap toko hanya salah satu True (kecuali edge case 1 toko per hari yang bisa ganjil-only).

Dengan ini, pembagian dari **sales → hari** dan **hari → pekan ganjil/genap** bisa dilacak dari kode di `app/engine.py` (CURRENT) dan `app/engine_next/core.py` (NEXT) seperti di atas.
