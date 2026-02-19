# Strategi NATURAL – Pembahasan Khusus

Dokumen ini membahas **strategi NATURAL** di JKS SFA Engine: cara kerja, parameter, perbedaan engine CURRENT vs NEXT, dan hal yang perlu diperhatikan.

---

## 1. Apa itu NATURAL?

**NATURAL** = strategi **clustering berbasis jarak murni** (gumpalan / blobs). Toko dikelompokkan menurut kedekatan geografis saja, **tanpa bias arah** (tidak tergantung arah depo atau sumbu grid).

- **Tujuan:** Setiap sales dapat wilayah yang “natural” – sekelompok toko yang berdekatan, mirip diagram Voronoi.
- **Sifat:** Partisi **tidak overlap**: satu toko hanya masuk satu sales.
- **Default:** Jika strategi tidak dikenali atau kosong, engine memakai NATURAL.

Definisi di model:

```text
NATURAL: Distance-only clustering (no directional bias)
```

---

## 2. Algoritma (Engine CURRENT – `app/engine.py`)

### 2.1 Dependency

- **Wajib:** library **`k-means-constrained`** (bukan sklearn).
- Jika tidak terpasang: `RuntimeError` dengan pesan agar user `pip install k-means-constrained`.

### 2.2 Alur Singkat

1. **Input:** DataFrame toko dengan kolom `C_LAT`, `C_LONG`; jumlah sales `n_sales`; dan **bounds** `(min_sz, max_sz)` = ukuran min/max toko per cluster.
2. **Clustering:**  
   `KMeansConstrained(n_clusters=n_sales, size_min=min_sz, size_max=max_sz, random_state=42)`  
   di-fit ke koordinat `[C_LAT, C_LONG]`.  
   Hasil: setiap toko dapat **label** cluster 0 .. n_sales-1.
3. **Output:** Satu chunk (list index toko) per sales; **sort_col** = `"CENTROID"` untuk urutan kunjungan.

### 2.3 Dari mana bounds (min_sz, max_sz)?

Bounds dihitung oleh **`_calculate_bounds(n_total, n_sales, balance_ratio)`**:

- `n_total` = jumlah toko di pool tim ini.  
- `n_sales` = `team.personnel`.  
- `balance_ratio` = dari `team.balance_ratio` (default 0.9).

Rumus singkat:

- Rata-rata: `avg = n_total / n_sales`.
- Buffer: `buf = max(3, int(avg * 0.15))` (15% atau minimal 3 toko).
- Jika `balance_ratio >= 0.95`: range sangat ketat, mis. `(int(avg)-1, int(avg)+2)`.
- Jika tidak:  
  `mn = max(1, int(avg * balance_ratio) - buf)`  
  `mx = min(n_total, int(avg * (2 - balance_ratio)) + buf)`  
  lalu `mx = max(mx, mn+2)` agar range minimal 2.

Semakin tinggi **balance_ratio**, semakin “rata” ukuran cluster (kurang fleksibel). Semakin rendah, semakin longgar.

### 2.4 Urutan kunjungan (visit order) – CENTROID

Setelah toko di-cluster, urutan kunjungan **per sales** diatur dengan **CENTROID**:

- Hitung centroid cluster: rata-rata `C_LAT`, `C_LONG` toko di cluster itu.
- Setiap toko diurutkan menurut **jarak ke centroid** (haversine): dari yang terdekat ke terjauh (dari tengah cluster ke pinggir).

Ini membuat rute per sales mengikuti pola “dari pusat wilayah ke luar”, tanpa memakai arah depo.

---

## 3. Engine NEXT – Perbedaan dengan CURRENT

Di **`app/engine_next/core.py`**, NATURAL juga memakai **KMeansConstrained**, tapi dengan beberapa perbedaan:

| Aspek | Engine CURRENT (`engine.py`) | Engine NEXT (`engine_next/core.py`) |
|-------|------------------------------|-------------------------------------|
| **Input koordinat** | Langsung `C_LAT`, `C_LONG` | Dinormalisasi dulu: **`normalize_coords_to_km(...)`** (skala km) |
| **Bounds** | `_calculate_bounds(n_total, n_sales, balance_ratio)` (buffer 15%, ratio 2-balance) | `_cluster_bounds(...)` pakai konstanta (MIN/MAX_BALANCE_RATIO, SYMMETRIC_RATIO_BASE); ratio &lt; 0.1 = unconstrained |
| **Fallback jika KMeans gagal** | Tidak ada (NATURAL wajib KMeans) | **spatial_sort_fallback** (urut spasial, lalu slice) |
| **Smoothing** | Tidak ada | Opsional **KNN majority smoothing** setelah clustering (dari `resolve_smoothing(team)`) |
| **Admin lock** | Tidak ada di engine | Bisa **admin_lock** (KELURAHAN/KECAMATAN) → grouping dulu, baru assign ke cluster |

Jadi NATURAL di NEXT: koordinat dinormalisasi, bounds dari konstanta, ada fallback dan smoothing, dan bisa dikombinasi dengan admin lock.

---

## 4. Parameter yang Mempengaruhi NATURAL

- **`team.strategy`**  
  Harus mengandung `"NATURAL"` (atau fallback default). Contoh: `"NATURAL"`, `"FLEET_PARTITION"` (setelah strip → NATURAL).

- **`team.personnel`**  
  = `n_sales` = jumlah cluster. Harus ≥ 1.

- **`team.balance_ratio`**  
  Mengontrol keseimbangan ukuran cluster (0–1). Default di constants 0.8; di engine 0.9.  
  - Lebih tinggi → cluster lebih rata, bounds lebih ketat.  
  - Lebih rendah → bounds lebih longgar, bisa ada cluster lebih besar/kecil.

- **`random_state=42`**  
  Supaya hasil clustering **reproducible** (sama untuk data dan parameter yang sama).

Tidak ada parameter arah (depo, bearing, split_dir); itu dipakai strategi TRAFFIC / SECTOR / BLOCKING.

---

## 5. Hal yang Perlu Diperhatikan

### 5.1 KMeansConstrained wajib

Tanpa library `k-means-constrained`, strategi NATURAL akan error. Pastikan di environment production/development:

```bash
pip install k-means-constrained
```

### 5.2 Validasi balance_ratio

Di engine CURRENT, `balance_ratio` tidak di-clamp. Nilai di luar 0–1 bisa menghasilkan bounds aneh. Disarankan validasi (atau clamp ke MIN/MAX_BALANCE_RATIO) di layer service/API.

### 5.3 Kolom wajib

NATURAL membutuhkan kolom **`C_LAT`** dan **`C_LONG`** di DataFrame pool. Kolom ini biasanya diisi oleh **`compute_pool_features`** dari `latitude` / `longitude` master. Tanpa koordinat valid, pool bisa kosong dan tidak ada rute (bukan error dari NATURAL itu sendiri).

### 5.4 Kinerja

- **CURRENT:** `run_strategy_natural` hanya satu kali `fit_predict`; cepat.  
  Yang lebih berat: tahap sequencing (apply haversine per baris untuk CENTROID).  
- **NEXT:** Ada normalisasi koordinat, KMeans, dan opsional smoothing. Tetap sebanding untuk ukuran toko ribuan.

### 5.5 Fleet / multi-fleet

Jika strategi tim adalah **FLEET_PARTITION** (atau serupa), engine memecah pool (mis. by latitude) lalu **setiap bagian** diproses dengan **inner strategy**. Inner default = **NATURAL**. Jadi NATURAL tetap dipakai “di dalam” fleet.

---

## 6. Ringkasan

| Item | Keterangan |
|------|------------|
| **Nama** | NATURAL (GUMPALAN / blobs) |
| **Algoritma** | KMeansConstrained pada koordinat (CURRENT: raw lat/long; NEXT: normalized to km) |
| **Tujuan** | Partisi toko by jarak saja, no overlap, ukuran cluster dibatasi bounds |
| **Parameter** | `personnel`, `balance_ratio`; bounds dari `_calculate_bounds` (CURRENT) atau `_cluster_bounds` (NEXT) |
| **Visit order** | CENTROID: dari centroid cluster ke pinggir (haversine) |
| **Dependency** | `k-means-constrained` (wajib di CURRENT; NEXT punya fallback spatial sort) |

Untuk pertanyaan atau penyesuaian (mis. bounds, smoothing, atau integrasi dengan admin lock), bisa merujuk ke `app/engine.py` (CURRENT) dan `app/engine_next/core.py` (NEXT) pada blok NATURAL dan `_cluster_bounds` / `_calculate_bounds`.
