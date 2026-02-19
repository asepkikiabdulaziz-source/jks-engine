# Checklist Deploy JKS Engine

Pemeriksaan menyeluruh sebelum deployment ke production.

---

## 1. PREREQUISITE

| Item | Status | Catatan |
|------|--------|---------|
| Python 3.10+ | ⬜ | `python --version` |
| Node.js 18+ | ⬜ | Untuk build frontend |
| Docker | ⬜ | Untuk build image |
| GCP account (jika Cloud Run) | ⬜ | Project ID, billing |
| Supabase project | ⬜ | URL, anon key, service role key |

---

## 2. KONFIGURASI (.env)

Pastikan file `.env` lengkap (jangan commit ke git):

```env
# WAJIB
SUPABASE_URL=https://xxx.supabase.co
SUPABASE_ANON_KEY=eyJ...
SUPABASE_SERVICE_ROLE_KEY=eyJ...
SECRET_KEY=<min-32-karakter-random>

# PRODUCTION
ENVIRONMENT=production
ALLOWED_ORIGINS=https://your-domain.com,https://jks-engine-xxx.run.app
LOG_LEVEL=INFO

# OPSIONAL
DEFAULT_MAX_DISTANCE_KM=100
OSRM_ROUTING_URL=   # kosong = public OSRM
```

**Generate SECRET_KEY:**
```bash
python -c "import secrets; print(secrets.token_urlsafe(64))"
```

---

## 3. PRE-DEPLOY VERIFICATION

```bash
# Jalankan dari root project (setelah .env ada)
python scripts/pre_deploy_check.py
```

---

## 4. BUILD LOKAL

```bash
# 1. Install dependencies
pip install -r requirements.txt
npm ci

# 2. Build frontend (WAJIB - dist/ tidak di-commit)
npm run build

# 3. Verifikasi dist/
ls dist/          # Harus ada dashboard.html, login.html, portal.html, dll.
ls dist/assets/   # Harus ada JS/CSS bundle
```

---

## 5. DOCKER BUILD

```bash
docker build -t jks-engine:test .
```

**Verifikasi:**
- Image berhasil build tanpa error
- Ukuran image wajar (~1–2 GB)

```bash
# Test run lokal
docker run -p 8000:8080 --env-file .env jks-engine:test
# Akses http://localhost:8000/api/health
```

---

## 6. KONEKSI DATABASE

Sebelum deploy, pastikan koneksi Supabase valid:

```bash
python -c "
from app.core.supabase_singleton import get_supabase
s = get_supabase()
r = s.table('master_regions').select('region_id').limit(1).execute()
print('OK' if r.data else 'FAIL')
"
```

**Catatan:** Jika `SyncClientOptions` error, cek versi `supabase` di requirements.txt. Beberapa versi memakai API berbeda.

---

## 7. CLOUD RUN – SECRETS

App **wajib** punya env vars:
- `SUPABASE_URL`
- `SUPABASE_ANON_KEY`
- `SUPABASE_SERVICE_ROLE_KEY`
- `SECRET_KEY`

**Setup Secret Manager:**
```bash
./setup-secrets.sh
```

**Saat deploy,** secrets harus di-inject via `--set-secrets` (lihat deploy.sh / cloudbuild).

---

## 8. CLOUD RUN – CORS

Set `ALLOWED_ORIGINS` ke URL production:
- `https://jks-engine-xxx.asia-southeast2.run.app` (atau domain Anda)
- Tambahkan domain custom jika ada

Default `localhost` hanya untuk development.

---

## 9. HEALTH CHECK

Endpoint: `GET /api/health`

Response:
```json
{
  "status": "healthy",
  "version": "2.5",
  "project": "jks_engine",
  "timestamp": "...",
  "environment": "production"
}
```

---

## 10. FILE STATIC

| Route | File | Catatan |
|-------|------|---------|
| `/` | dist/dashboard.html | Root redirect ke dashboard |
| `/login.html` | dist/login.html | |
| `/dashboard.html` | dist/dashboard.html | |
| `/portal.html` | dist/portal.html | |
| `/hr-dashboard.html` | dist/hr-dashboard.html | |
| `/permission-management.html` | dist/permission-management.html | |
| `/auth.js` | auth.js (root) | ES module, tidak di-bundle |
| `/assets/*` | dist/assets/* | Vite bundle |

---

## 11. FITUR PRODUCTION

| Fitur | Status | Catatan |
|-------|--------|---------|
| Auth (login/JWT) | ✅ | |
| Rate limiting | ✅ | 100/min global, 5/min login |
| Error handling | ✅ | 422/500 JSON format |
| CORS | ✅ | Konfigurasi via ALLOWED_ORIGINS |
| Logging | ✅ | Console + file (Cloud Run: file ephemeral) |
| Strategi ROAD | ⚠️ | OSRM public: throttle, batas 100 koordinat |

---

## 12. DEPLOY COMMANDS

**Google Cloud Run (dengan secrets):**
```bash
# 1. Setup secrets (sekali)
./setup-secrets.sh

# 2. Deploy (gunakan deploy.sh yang sudah diperbaiki)
./deploy.sh
```

**Manual gcloud:**
```bash
gcloud run deploy jks-engine-api \
  --image REGION-docker.pkg.dev/PROJECT/jks-engine/jks-engine-api:latest \
  --region asia-southeast2 \
  --platform managed \
  --allow-unauthenticated \
  --port 8080 \
  --set-env-vars "ENVIRONMENT=production,ALLOWED_ORIGINS=https://YOUR-URL" \
  --set-secrets "SUPABASE_URL=supabase-url:latest,SUPABASE_ANON_KEY=supabase-anon-key:latest,SUPABASE_SERVICE_ROLE_KEY=supabase-service-key:latest,SECRET_KEY=secret-key:latest"
```

---

## 13. POST-DEPLOY

1. Buka service URL, cek `/api/health`
2. Login via `/login.html`
3. Pilih depo, buat plan routing
4. Cek log: `gcloud run services logs read jks-engine-api --region=asia-southeast2`

---

## 14. TROUBLESHOOTING

| Error | Solusi |
|-------|--------|
| `SECRET_KEY is required` | Set via Secret Manager / env |
| `SUPABASE_URL is required` | Set via Secret Manager / env |
| `dist/dashboard.html not found` | Jalankan `npm run build` sebelum Docker build |
| `401 Unauthorized` | Cek token, expiry, SECRET_KEY sama |
| CORS error | Tambahkan origin ke ALLOWED_ORIGINS |
| `SyncClientOptions` ImportError | Cek kompatibilitas `supabase` package |

Lihat juga: `docs/SUPABASE_TROUBLESHOOTING.md`, `PANDUAN_E2E_PROSES.md` section 9.
