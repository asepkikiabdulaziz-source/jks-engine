# Strategi ROAD (Jalan Raya)

Strategi **ROAD** menggunakan **jarak jalan raya** (OSRM/OpenStreetMap) untuk assignment dan urutan kunjungan, sehingga rute lebih sesuai dengan kondisi jalan sebenarnya.

## Perbandingan dengan Strategi Lain

| Aspek | NATURAL / SECTOR / TRAFFIC | ROAD |
|-------|---------------------------|------|
| Assignment (bagi sales/hari) | Jarak haversine (garis lurus) | Driving distance dari depo |
| Urutan kunjungan (TSP) | Nearest-neighbor haversine | Nearest-neighbor jarak jalan |
| Tampilan di peta | Garis lurus (atau OSRM jika "Ikuti Jalan Raya" aktif) | Sama |

## Alur ROAD

1. **Driving distance dari depo**: OSRM Table API memanggil jarak jalan dari depo ke setiap toko.
2. **Urut toko**: Toko diurutkan berdasarkan jarak jalan (terdekat dulu).
3. **Pembagian hari**: Sama seperti TRAFFIC – KMeans geografis untuk hari, lalu slice per sales.
4. **Visit order**: `solve_tsp_road` – TSP nearest-neighbor menggunakan **matriks jarak jalan** (OSRM Table) untuk tiap grup (sales, hari).

## Fallback

Jika OSRM gagal (timeout, rate limit, jaringan):

- Assignment: fallback ke **TRAFFIC** (haversine).
- TSP: fallback ke **haversine** nearest-neighbor.

## Konfigurasi

- `OSRM_ROUTING_URL` di `.env` – kosong = public OSRM (`router.project-osrm.org`).
- Untuk produksi dengan volume tinggi: self-host OSRM dan set URL instance Anda.

## Batasan

- **Public OSRM**: ~1 request/detik, max 100 koordinat per Table request.
- **Waktu**: Pembuatan plan dengan ROAD lebih lama karena banyak panggilan OSRM (depo→stores + TSP per grup).
- **Coverage**: Data OSM di Indonesia cukup baik di perkotaan; area terpencil mungkin kurang akurat.

## Opsi FLEET + ROAD

Gunakan **FLEET (ROAD)** untuk menggabungkan pembagian armada (split latitude) dengan strategi ROAD di dalam setiap armada.

## Lokasi Kode

- Engine: `app/engine.py` – `_process_road_day_first`, `solve_tsp_road`
- OSRM client: `app/services/osrm_client.py`
- Enum: `app/models/enums.py` – `RoutingStrategy.ROAD`
