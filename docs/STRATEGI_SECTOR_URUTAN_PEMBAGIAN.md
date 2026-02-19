# Strategi SECTOR – Urutan Pembagian (Sales → Hari → Pekan)

Strategi **SECTOR** (alias **PIZZA**, “RADAR”) membagi toko berdasarkan **arah (bearing)** dari depo: seperti jarum jam, wilayah dipotong menjadi **N sektor**. Urutan pembagian sama dengan NATURAL: **Sales dulu**, lalu **Hari**, lalu **Pekan** (M1/M2).

---

## Ringkasan Urutan

```
Semua toko (pool)
    │
    ▼ ① BAGI SALES: urut berdasarkan SUDUT (bearing) dari depo → potong dengan smart_slice (gap)
    │     → Setiap sales dapat 1 “slice” sektor (berurutan sudut)
    │
    ▼ ② Di dalam tiap cluster sales: BAGI HARI (KMeans geografis + BUFFER HARIAN)
    │
    ▼ ③ Di dalam tiap sub-zona hari: BAGI PEKAN (M1 atau M2, sama seperti NATURAL)
    │
    ▼ ④ Output: baris rute
```

**Ide:** Satu sales = satu **sektor radial** (pie slice) dari depo. Rute per sales mengikuti arah putaran (radar/sweep).

---

## ① BAGI SALES (Sektor radial dari depo)

**Lokasi kode:** `run_strategy_sector(df, n_sales, bounds, center)` → `smart_slice(df_sorted, n_sales, bounds[0], bounds[1])`.

**Input:**
- `df`: pool toko (dengan `C_LAT`, `C_LONG`).
- `center`: `(depo_lat, depo_lon)`.
- `bounds = (min_sz, max_sz)` dari `_calculate_bounds(len(df), n_sales, balance_ratio)`.

**Logic:**
1. Hitung **bearing (sudut 0–360°)** dari depo ke setiap toko: `bearing(depo_lat, depo_lon, toko_lat, toko_lon)`.
2. Simpan di `df['_score']`, lalu **urutkan** toko berdasarkan `_score` (sudut terkecil → terbesar = putaran jarum jam).
3. **Potong** urutan menjadi N chunk dengan **smart_slice**:
   - Di sekitar target ukuran per sales, cari **celah (gap)** terbesar antar titik berurutan (dalam window yang dibatasi `min_sz`/`max_sz`).
   - Potong di celah terbesar agar batas wilayah sales alami (jarak antar toko terdekat dalam urutan sudut).
4. Chunk ke‑i = toko untuk sales ke‑i (sektor berurutan: sales 0 = sudut paling kecil, sales 1 = sektor berikutnya, …).

**Bounds:** `smart_slice` memakai `min_sz`/`max_sz` sebagai batas window saat memilih titik potong; ukuran chunk diupayakan dalam rentang itu, tapi tidak ada jaminan ketat seperti KMeansConstrained.

**Urutan kunjungan per sales:** Toko di dalam tiap sektor diurutkan lagi menurut **`_score`** (sudut) saat output rute → kunjungan mengikuti putaran dari satu ujung sektor ke ujung lain.

---

## ② BAGI HARI (Partisi per hari kerja)

Sama seperti NATURAL:

- **Lokasi:** `_assign_days_geographic(sub, work_days_actual, target_buffer_percent)` per cluster sales.
- **Logic:** KMeans geografis dengan batas dari **BUFFER HARIAN**; satu hari = satu zona. Fallback: urut sudut dari centroid → potong sesuai bounds (lihat `docs/FALLBACK_ENGINE.md`).

---

## ③ BAGI PEKAN (M1 vs M2)

Sama seperti NATURAL:

- **M1:** Semua toko `visit_ganjil=True`, `visit_genap=True`.
- **M2:** Per blok (sales, hari), KMeansConstrained(2) → visit_ganjil / visit_genap. Fallback jika gagal: ganjil-only atau split index 50–50.

---

## Perbedaan SEQUENTIAL vs ALTERNATING

Contoh: **6 sales**, masing-masing **6 hari kerja** → wilayah dibagi menjadi **36 blok** (setiap blok = satu “slice” wilayah, mis. menurut sudut dari depo).

| Mode | Alokasi blok → sales |
|------|---------------------------|
| **ALTERNATING** (PIZZA BELANG) | **Round-robin:** Blok 1 → Sales 1, Blok 2 → Sales 2, Blok 3 → Sales 3, … Blok 6 → Sales 6, lalu **ulang**: Blok 7 → Sales 1, Blok 8 → Sales 2, … Jadi Sales 1 dapat blok 1, 7, 13, 19, 25, 31 (tersebar di seluruh putaran). Setiap sales dapat 6 blok yang **tidak berurutan** geografis. |
| **SEQUENTIAL** (PIZZA WIPER) | **Consecutive:** Blok 1–6 → Sales 1, Blok 7–12 → Sales 2, Blok 13–18 → Sales 3, … Blok 31–36 → Sales 6. Setiap sales dapat **6 blok berurutan** (satu “potongan” wilayah yang kontigu). |

Ringkas:
- **Alternating:** blok ke‑k → Sales `((k−1) mod 6) + 1` → wilayah setiap sales **tersebar** (setiap sales dapat satu blok per “putaran”).
- **Sequential:** blok ke‑k → Sales `⌈k/6⌉` → wilayah setiap sales **satu daerah kontigu** (blok 1–6, 7–12, …).

**Tujuan ALTERNATING:** Mendistribusikan arah (utara, timur, selatan, barat, …) ke setiap sales agar beban jarak/arah lebih merata. **SEQUENTIAL:** Satu sales dapat satu zona penuh (satu “irisan” pie) untuk semua hari.

---

## Status implementasi di engine

- **UI** mengirim `"SECTOR SEQUENTIAL"` atau `"SECTOR ALTERNATING"` (alias PIZZA WIPER / PIZZA BELANG).
- **SEQUENTIAL:** Bagi wilayah jadi N chunk (smart_slice), lalu per sales bagi hari (KMeans + BUFFER HARIAN). Chunk 1–6 → Sales 1, chunk 7–12 → Sales 2, …
- **ALTERNATING (sudah diimplementasi):** Wilayah dibagi menjadi **n_sales × work_days** blok (urut bearing dari depo). Blok ke‑b dialokasikan ke **(sales = b % n_sales, hari = b // n_sales)**. Pipeline: `_sector_alternating_blocks()` → `_process_sector_alternating()`; M2 (ganjil/genap) diterapkan per blok (sales, hari).

---

## Lock KELURAHAN/KECAMATAN (SECTOR)

- **SEQUENTIAL:** `_admin_lock_labels(..., strategy=strat)` dengan `"SECTOR" in strat` → kelompok diurutkan dengan **`(lat, lon)`**, lalu dialokasikan ke sales secara berurutan. Level hari tetap per toko (KMeans + BUFFER HARIAN).
- **ALTERNATING:** Lock **dihormati** di level blok. Kelompok (kelurahan/kecamatan) **tidak dipecah**. Urutan: kelompok diurut menurut **bearing centroid dari depo**, lalu kelompok dialokasikan ke **36 blok** secara berurutan (blok 0 dapat kelompok sampai ukuran ~sizes[0], blok 1 berikutnya, dst.); blok b → (sales = b % n_sales, hari = b // n_sales). Jadi satu kelurahan/kecamatan utuh masuk satu blok (satu pasangan sales+hari).

---

## Perbandingan Singkat

| Aspek | NATURAL | SECTOR | TRAFFIC |
|--------|---------|--------|---------|
| **Urutan** | Sales → Hari → Pekan | Sales → Hari → Pekan | Hari → Sales → Pekan |
| **Bagi sales** | KMeans (blob) | **Bearing (sudut) → smart_slice** | Per hari: KMeans |
| **Acuan** | Posisi geografis blob | **Depo (sudut)** | Depo (jarak + KMeans) |
| **Bentuk wilayah sales** | Blob tidak overlap | **Sektor radial (pie)** | Per hari: zona KMeans |

---

## Kapan Pakai SECTOR

- Operasi **berpusat di depo** dan ingin **satu sales = satu arah (sektor)**: misal sales 1 = utara–timur, sales 2 = timur–selatan, dsb.
- Cocok untuk **rute mirip radar/sweep**: kunjungan per sales mengikuti putaran sudut.
- Berbeda dengan TRAFFIC: TRAFFIC bagi **per hari dulu** (satu hari = satu zona), lalu per hari dibagi N sales; SECTOR bagi **per sales dulu** (satu sales = satu sektor penuh), lalu per sales dibagi hari.

---

## Referensi Kode

| Tahap | Fungsi / Lokasi |
|-------|------------------|
| Bearing | `bearing(lat1, lon1, lat2, lon2)` (engine.py) |
| Bagi sales (SECTOR SEQUENTIAL) | `run_strategy_sector(...)` → sort by `_score` (bearing), `smart_slice()` |
| **SECTOR ALTERNATING** | `_sector_alternating_blocks(df, n_sales, work_days, depo_*, ratio, lock_col)` → blok round-robin; `_process_sector_alternating(...)` → hasil rute. Lock: kelompok utuh, urut centroid by bearing. |
| Potong gap (SEQUENTIAL) | `smart_slice(df_sorted, n_sales, min_sz, max_sz)` — window + gap terbesar |
| Urutan kunjungan | `sort_col = "_score"` (sudut dari depo) |
| Bagi hari (SEQUENTIAL) | `_assign_days_geographic(sub, work_days, target_buffer_percent)` |
| Bagi pekan (M2) | Per `day_sub` / per blok: KMeansConstrained(2) atau fallback |

---

## Fallback

- **Bagi sales (SECTOR):** Tidak memakai KMeans; hanya sort + smart_slice. Tidak ada fallback “strategi gagal” di level sales (kecuali data kosong).
- **Bagi hari:** Sama seperti dokumen `FALLBACK_ENGINE.md` (KMeans gagal atau melanggar bounds → strict angle slicing).
- **M2:** Sama seperti NATURAL (fallback ganjil-only atau split index).
