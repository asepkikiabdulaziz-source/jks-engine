# Rute Mengikuti Jalan Raya

Dokumen ini menjelaskan fitur **rute mengikuti alur jalan raya** di dashboard routing.

## Ringkasan

Sebelumnya, garis rute di peta digambar sebagai **garis lurus** (polyline) antar waypoint. Sekarang rute dapat ditampilkan **mengikuti geometry jalan raya** yang sebenarnya, menggunakan data OpenStreetMap via OSRM (Open Source Routing Machine).

## Cara Kerja

1. **Tampilan awal**: Saat "Tampilkan Garis Jalur" aktif, garis lurus langsung ditampilkan (feedback instan).
2. **Background fetch**: Jika "Ikuti Jalan Raya" aktif, aplikasi memanggil OSRM Route API untuk tiap grup rute.
3. **Update peta**: Setelah geometry jalan diterima, garis diganti dengan polyline yang mengikuti jalan.

## Konfigurasi

### Environment (.env)

```env
# Opsional - kosongkan untuk gunakan public OSRM (router.project-osrm.org)
OSRM_ROUTING_URL=
```

- **Tidak di-set**: Menggunakan public OSRM `https://router.project-osrm.org`
- **Self-hosted**: Contoh `http://localhost:5000` jika Anda menjalankan OSRM sendiri
- **Provider lain**: Beberapa provider menyediakan endpoint OSRM-kompatibel

### Toggle di Dashboard

- **📍 Tampilkan Garis Jalur**: Menampilkan/menyembunyikan garis rute.
- **🛣️ Ikuti Jalan Raya**: Bila aktif, garis rute akan mengikuti jalan raya (via OSRM). Bila nonaktif, gunakan garis lurus saja.

## API Backend

Endpoint proxy untuk menghindari CORS dan memungkinkan konfigurasi OSRM:

```
GET /api/routing/road-route?coords=lon1,lat1;lon2,lat2;...
```

- **Auth**: Diperlukan login (Bearer token).
- **Response**: `{ "coordinates": [[lat,lon], ...] }` atau `{ "coordinates": null, "error": "..." }`.

## Pembatasan

1. **Public OSRM**: Batas ~1 request/detik. Untuk banyak grup rute, ada throttle ~600ms antar request.
2. **Coverage**: Data OpenStreetMap di Indonesia cukup baik di perkotaan; area pedesaan mungkin ada gap.
3. **Offline**: Jika OSRM tidak dapat diakses, sistem otomatis fallback ke garis lurus.

## Self-Hosting OSRM (Opsional)

Untuk penggunaan produksi dengan volume tinggi, disarankan self-host OSRM:

1. Download data OSM Indonesia (Geofabrik, dll.).
2. Jalankan OSRM backend (extract, partition, customize, routable).
3. Set `OSRM_ROUTING_URL` ke URL instance Anda.

Lihat dokumentasi [OSRM Backend](https://github.com/Project-OSRM/osrm-backend) untuk detail.

## Lokasi Kode

- **Frontend**: `js/services/routing.js`, `js/views/map-view.js`
- **Backend**: `app/routers/routing.py`
- **Config**: `app/core/config.py` (`osrm_routing_url`)
