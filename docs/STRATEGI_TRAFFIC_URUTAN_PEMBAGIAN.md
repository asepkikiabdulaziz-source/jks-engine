# Strategi TRAFFIC – Urutan Pembagian (Hari → Sales → Pekan)

Strategi **TRAFFIC** memakai **KMeans di semua level**. Untuk memastikan pembagian realistis:
- **BUFFER HARIAN** dipakai untuk mengatur batas pembagian **level hari** (agar tidak ada 1 hari yang “kebablasan”).  
- **Toleransi Target Sales (balance_ratio)** dipakai untuk batas pembagian **level sales** (dan split M2).
**Lock KELURAHAN/KECAMATAN hanya di level sales**; level hari tetap dipecah per toko.

**Mekanisme:**

1. **Level hari** — **KMeans geografis per TOKO** dengan batas dari **BUFFER HARIAN**. Hari boleh dipecah; tidak ada lock di level hari.
2. **Level sales** — Per hari, toko di hari itu dibagi **KMeans(n_sales)** dengan batas dari **balance_ratio**. **Jika lock:** pembagian sales dilakukan per **kelompok** kelurahan/kecamatan → satu sales dapat beberapa kelompok utuh (lock hanya di sini).
3. **Level pekan (M2)** — Per (hari, sales), dibagi **KMeans(2)** dengan batas dari **balance_ratio** (ganjil/genap).

**Catatan:** BUFFER HARIAN hanya untuk level hari. balance_ratio untuk level sales dan M2. Lock = hanya level sales; hari tetap dipecah per toko.

---

## Ringkasan Urutan

```
Semua toko (pool)
    │
    ▼ ① BAGI HARI (work_days): KMeans per toko + BUFFER HARIAN
    │
    ▼ ② BAGI N SALES: per hari, KMeans(n_sales) + toleransi (lock hanya di sini jika KELURAHAN/KECAMATAN)
    │
    ▼ ③ BAGI PEKAN (jika M2): per (hari, sales) KMeans 2 + toleransi
    │
    ▼ ④ Output: baris rute
```

**Ide:** Toleransi di semua level → beban merata, tidak ada 1 hari ratusan toko. Lock hanya di sales.

---

## ① BAGI HARI (work_days) — KMeans + BUFFER HARIAN

**KMeans per toko**: `_assign_days_geographic(df, work_days, target_buffer_percent)`. **Tidak ada lock di level hari** — hari tetap dipecah agar merata. Satu hari = satu zona (rute Senin tidak melewati wilayah Selasa).

## ② BAGI N SALES per hari

**Lokasi kode:** `_process_traffic_day_first()` — per hari, **day_sub** saja.

KMeans(n_sales) dengan toleransi (ratio). **Jika lock KELURAHAN/KECAMATAN:** KMeans pada **centroid kelompok** di hari itu → satu kelurahan/kecamatan utuh per sales. Satu hari = n warna (n sales) di peta.  
Urutan kunjungan: **sort_values("_score")** (dekat→jauh dari depo).

## ③ BAGI PEKAN (jika M2) per (hari, sales)

**KMeansConstrained(2)** dengan toleransi (ratio) → visit_ganjil / visit_genap.

### Bentuk wilayah

- **Hari** = zona KMeans per toko (dengan toleransi).
- **Sales** = per hari, n cluster KMeans (dengan toleransi); jika lock, kelompok utuh per sales.
- **Pekan** = jadwal ganjil/genap di dalam blok (hari, sales).

**Urutan kunjungan:** Di dalam tiap (hari, sales): **sort_values("_score")** (radial: dekat→jauh).

### Lock level (TOKO / KELURAHAN / KECAMATAN)

- **TOKO:** Bebas — KMeans memecah toko per sales.
- **KELURAHAN / KECAMATAN:** Lock **hanya di level sales**. Satu kelurahan/kecamatan utuh per sales. **Level hari tetap dipecah per toko** (dengan toleransi) agar tidak ada satu hari ratusan toko.

---

## ④ Output

Sama: baris rute per toko dengan `sales_person_name`, `day_of_week`, `visit_ganjil`, `visit_genap`, `visit_order`.

---

## Perbandingan Singkat

| Aspek | NATURAL | SECTOR | TRAFFIC |
|-------|---------|--------|---------|
| **Urutan** | Sales → Hari → Pekan | Sales → Hari → Pekan | **Hari → Sales → Pekan** (per hari) |
| **Bagi hari** | KMeans per cluster sales | KMeans per cluster sales | **KMeans geografis** (satu hari = satu zona) |
| **Bagi sales** | KMeans cluster (blob) | Bearing → smart_slice | Per hari: **KMeans geografis** (batas jelas, n warna per hari) |

---

## Kapan Pakai TRAFFIC

- Operasi **berpusat di depo**: distribusi “dari gudang ke luar” per hari (logistik/lalu lintas).
- Ingin **beban jarak merata** antar sales (tidak ada yang selalu dapat zona jauh saja).
- Cocok bila pola kunjungan mengikuti **jarak dari depo** dengan rotasi fair per hari.

---

## Referensi Kode

| Item | Lokasi |
|------|--------|
| Pipeline TRAFFIC | `_process_traffic_day_first()` (engine.py) |
| Bagi hari | **KMeans**: `_assign_days_geographic(df, work_days)` atau KMeans kelompok (jika lock) |
| Bagi N sales | Per hari (day_sub): **KMeansConstrained**(n_sales) pada koordinat → batas jelas; visit order radial (`_score`) |
| Bagi pekan (M2) | Per (hari, sales): **KMeansConstrained(2)** → visit_ganjil/visit_genap (jadwal saja) |
