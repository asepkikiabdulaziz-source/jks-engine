# 📘 PANDUAN END-TO-END PROSES JKS ENGINE V2.5

**Panduan Lengkap dari Setup hingga Deployment**

---

## 📋 DAFTAR ISI

1. [Prerequisites & Persiapan](#1-prerequisites--persiapan)
2. [Setup Environment](#2-setup-environment)
3. [Setup Database](#3-setup-database)
4. [Installation & Dependencies](#4-installation--dependencies)
5. [Menjalankan Aplikasi (Development)](#5-menjalankan-aplikasi-development)
6. [Menjalankan Aplikasi (Production)](#6-menjalankan-aplikasi-production)
7. [Testing Aplikasi](#7-testing-aplikasi)
8. [Deployment ke Cloud](#8-deployment-ke-cloud)
9. [Troubleshooting](#9-troubleshooting)
10. [Checklist Final](#10-checklist-final)

---

## 1. PREREQUISITES & PERSIAPAN

### 1.1 Software yang Diperlukan

#### ✅ **Wajib:**
- **Python 3.9+** (disarankan 3.10 atau 3.11)
- **pip** (Python package manager)
- **Git** (untuk clone repository)
- **Supabase Account** (untuk database)

#### ✅ **Opsional (untuk frontend development):**
- **Node.js 18+** (untuk build frontend)
- **npm** atau **yarn** (package manager)

### 1.2 Verifikasi Prerequisites

```bash
# Cek versi Python
python --version
# Output harus: Python 3.9.x atau lebih tinggi

# Cek pip
pip --version

# Cek Git
git --version

# Cek Node.js (opsional)
node --version
npm --version
```

### 1.3 Clone Repository

```bash
# Clone repository
git clone <repository-url>
cd nabaticuan

# Atau jika sudah ada, update ke versi terbaru
git pull origin main
```

---

## 2. SETUP ENVIRONMENT

### 2.1 Buat Virtual Environment (Disarankan)

```bash
# Buat virtual environment
python -m venv venv

# Aktifkan virtual environment
# Windows:
venv\Scripts\activate
# Linux/Mac:
source venv/bin/activate

# Verifikasi (prompt akan menampilkan (venv))
which python  # Linux/Mac
where python  # Windows
```

### 2.2 Buat File .env

Buat file `.env` di root project dengan konten berikut:

```env
# ============================================
# SUPABASE CONFIGURATION
# ============================================
SUPABASE_URL=https://your-project.supabase.co
SUPABASE_ANON_KEY=your-anon-key-here
SUPABASE_SERVICE_ROLE_KEY=your-service-role-key-here

# ============================================
# SECURITY
# ============================================
# Generate dengan: python -c "import secrets; print(secrets.token_urlsafe(32))"
SECRET_KEY=your-secret-key-minimal-32-characters-long

# ============================================
# JWT CONFIGURATION
# ============================================
ALGORITHM=HS256
ACCESS_TOKEN_EXPIRE_MINUTES=480

# ============================================
# CORS CONFIGURATION
# ============================================
# Comma-separated list of allowed origins
ALLOWED_ORIGINS=http://localhost:8000,http://127.0.0.1:8000

# ============================================
# RATE LIMITING
# ============================================
RATE_LIMIT_PER_MINUTE=100
RATE_LIMIT_LOGIN_PER_MINUTE=5

# ============================================
# LOGGING
# ============================================
LOG_LEVEL=INFO
LOG_FILE=logs/jks_api.log

# ============================================
# TSP SETTINGS
# ============================================
TSP_TIME_LIMIT_SECONDS=30

# ============================================
# DISTANCE VALIDATION
# ============================================
DEFAULT_MAX_DISTANCE_KM=100.0

# ============================================
# CONCURRENCY
# ============================================
MAX_CONCURRENT_HEAVY_JOBS=2

# ============================================
# ENVIRONMENT
# ============================================
ENVIRONMENT=development
```

### 2.3 Generate SECRET_KEY

Jika belum punya SECRET_KEY, generate dengan:

```bash
# Python
python -c "import secrets; print(secrets.token_urlsafe(32))"

# Atau menggunakan OpenSSL
openssl rand -base64 32
```

**⚠️ PENTING:** 
- SECRET_KEY harus minimal 32 karakter
- Jangan commit file `.env` ke repository
- Gunakan SECRET_KEY yang berbeda untuk development dan production

---

## 3. SETUP DATABASE

### 3.1 Setup Supabase Project

1. **Buat Supabase Project:**
   - Login ke [Supabase Dashboard](https://app.supabase.com)
   - Klik "New Project"
   - Isi nama project dan password database
   - Pilih region terdekat

2. **Dapatkan Credentials:**
   - Buka **Settings** → **API**
   - Copy **Project URL** → `SUPABASE_URL`
   - Copy **anon public** key → `SUPABASE_ANON_KEY`
   - Copy **service_role** key → `SUPABASE_SERVICE_ROLE_KEY` (⚠️ Jangan expose ke client!)

### 3.2 Run Database Migrations

```bash
# Masuk ke folder migrations
cd migrations/sql

# Jalankan SQL migrations sesuai urutan
# (Lihat file URUTAN_MIGRATION.md untuk urutan yang benar)

# Atau jalankan semua migration sekaligus via Supabase Dashboard:
# 1. Buka Supabase Dashboard → SQL Editor
# 2. Copy-paste isi file SQL migration
# 3. Run query
```

### 3.3 Verifikasi Database Setup

```bash
# Test koneksi database
python scripts/test_supabase_connection.py

# Atau test manual via Python
python -c "
from app.core.database import get_supabase_client
client = get_supabase_client()
if client:
    result = client.table('master_regions').select('*').limit(1).execute()
    print('✅ Database connection OK')
    print(f'Sample data: {result.data}')
else:
    print('❌ Database connection FAILED')
"
```

---

## 4. INSTALLATION & DEPENDENCIES

### 4.1 Install Python Dependencies

```bash
# Pastikan virtual environment aktif
# Install dependencies
pip install -r requirements.txt

# Verifikasi instalasi
pip list | grep fastapi
pip list | grep supabase
pip list | grep ortools
```

### 4.2 Install Frontend Dependencies (Opsional)

```bash
# Install Node.js dependencies
npm install

# Build frontend untuk production
npm run build

# Output akan ada di folder dist/
```

### 4.3 Verifikasi Installation

```bash
# Test import modules
python -c "
import fastapi
import supabase
import ortools
print('✅ All dependencies installed successfully')
"
```

---

## 5. MENJALANKAN APLIKASI (DEVELOPMENT)

### 5.1 Start Backend Server

```bash
# Pastikan virtual environment aktif
# Pastikan file .env sudah ada dan benar

# Start server dengan uvicorn (development mode)
python -m uvicorn app.main:app --reload --host 0.0.0.0 --port 8000

# Atau menggunakan script start.sh (Linux/Mac)
chmod +x start.sh
./start.sh

# Output yang diharapkan:
# INFO:     Uvicorn running on http://0.0.0.0:8000
# INFO:     Application startup complete.
```

### 5.2 Start Frontend Development Server (Opsional)

```bash
# Di terminal terpisah
npm run dev

# Frontend akan berjalan di http://localhost:4173
# API requests akan di-proxy ke http://localhost:8000
```

### 5.3 Akses Aplikasi

Setelah server berjalan, akses aplikasi di browser:

- **Login Page:** `http://localhost:8000/login.html`
- **Portal:** `http://localhost:8000/portal.html`
- **Routing Engine Dashboard:** `http://localhost:8000/dashboard.html`
- **HR Dashboard:** `http://localhost:8000/hr-dashboard.html`
- **Permission Management:** `http://localhost:8000/permission-management.html`
- **API Health Check:** `http://localhost:8000/api/health`
- **API Documentation:** `http://localhost:8000/docs` (Swagger UI)

### 5.4 Test Login

1. Buka `http://localhost:8000/login.html`
2. Login dengan credentials yang sudah ada di database
3. Jika belum ada user, buat user admin terlebih dahulu (lihat bagian Setup Database)

---

## 6. MENJALANKAN APLIKASI (PRODUCTION)

### 6.1 Build Frontend

```bash
# Build frontend untuk production
npm run build

# Output akan ada di folder dist/
# File yang dihasilkan:
# - dist/dashboard.html
# - dist/login.html
# - dist/portal.html
# - dist/hr-dashboard.html
# - dist/permission-management.html
# - dist/assets/ (JS, CSS, dll)
```

### 6.2 Setup Production Environment

```bash
# Update .env untuk production
ENVIRONMENT=production
LOG_LEVEL=INFO
ALLOWED_ORIGINS=https://your-domain.com,https://www.your-domain.com

# Pastikan SECRET_KEY sudah di-generate dengan aman
# Pastikan semua credentials Supabase sudah benar
```

### 6.3 Run dengan Gunicorn

```bash
# Install gunicorn (jika belum)
pip install gunicorn

# Run dengan gunicorn (production)
gunicorn app.main:app \
  --workers 4 \
  --worker-class uvicorn.workers.UvicornWorker \
  --bind 0.0.0.0:8000 \
  --timeout 300 \
  --keep-alive 5 \
  --max-requests 1000 \
  --log-level info

# Atau menggunakan script start.sh
chmod +x start.sh
./start.sh
```

### 6.4 Setup Systemd Service (Linux)

Buat file `/etc/systemd/system/jks-engine.service`:

```ini
[Unit]
Description=JKS Engine V2.5
After=network.target

[Service]
Type=simple
User=www-data
WorkingDirectory=/path/to/nabaticuan
Environment="PATH=/path/to/venv/bin"
ExecStart=/path/to/venv/bin/gunicorn app.main:app \
  --workers 4 \
  --worker-class uvicorn.workers.UvicornWorker \
  --bind 0.0.0.0:8000 \
  --timeout 300 \
  --keep-alive 5 \
  --max-requests 1000 \
  --log-level info

Restart=always
RestartSec=10

[Install]
WantedBy=multi-user.target
```

```bash
# Enable dan start service
sudo systemctl enable jks-engine
sudo systemctl start jks-engine
sudo systemctl status jks-engine
```

---

## 7. TESTING APLIKASI

### 7.1 Health Check

```bash
# Test health endpoint
curl http://localhost:8000/api/health

# Expected response:
# {"status":"ok","project":"JKS SFA Engine","version":"2.5"}
```

### 7.2 Test Database Connection

```bash
# Test koneksi database
python -c "
from app.core.database import get_supabase_client
client = get_supabase_client()
if client:
    print('✅ Database connection OK')
else:
    print('❌ Database connection FAILED')
"
```

### 7.3 Test Authentication

```bash
# Test login endpoint
curl -X POST http://localhost:8000/api/auth/login \
  -H "Content-Type: application/json" \
  -d '{
    "user_input": "admin@example.com",
    "password": "your-password"
  }'

# Expected response:
# {"access_token": "...", "token_type": "bearer", "user": {...}}
```

### 7.4 E2E Testing dengan Cypress

```bash
# Install Cypress (jika belum)
npm install cypress --save-dev

# Run Cypress tests
npx cypress run

# Atau buka Cypress UI
npx cypress open
```

### 7.5 Manual Testing Checklist

- [ ] Login berhasil dengan credentials yang valid
- [ ] Login gagal dengan credentials yang salah
- [ ] Dashboard dapat diakses setelah login
- [ ] API endpoints merespons dengan benar
- [ ] Database operations berfungsi
- [ ] Error handling bekerja dengan baik
- [ ] Logging berfungsi (cek file `logs/jks_api.log`)

---

## 8. DEPLOYMENT KE CLOUD

### 8.1 Deployment ke Google Cloud Run

#### 8.1.1 Setup Google Cloud

```bash
# Install Google Cloud SDK
# https://cloud.google.com/sdk/docs/install

# Login ke Google Cloud
gcloud auth login

# Set project
gcloud config set project YOUR_PROJECT_ID

# Enable APIs
gcloud services enable run.googleapis.com
gcloud services enable cloudbuild.googleapis.com
gcloud services enable secretmanager.googleapis.com
```

#### 8.1.2 Setup Secrets di Secret Manager

```bash
# Jalankan script setup-secrets.sh
chmod +x setup-secrets.sh
./setup-secrets.sh

# Atau manual:
echo "your-supabase-url" | gcloud secrets create supabase-url --data-file=-
echo "your-anon-key" | gcloud secrets create supabase-anon-key --data-file=-
echo "your-service-key" | gcloud secrets create supabase-service-key --data-file=-
echo "your-secret-key" | gcloud secrets create secret-key --data-file=-
```

#### 8.1.3 Build dan Deploy

```bash
# Build dan deploy dengan Cloud Build
gcloud builds submit --config cloudbuild.yaml

# Atau build Docker image manual
docker build -t gcr.io/YOUR_PROJECT_ID/jks-engine:latest .
docker push gcr.io/YOUR_PROJECT_ID/jks-engine:latest

# Deploy ke Cloud Run
gcloud run deploy jks-engine \
  --image gcr.io/YOUR_PROJECT_ID/jks-engine:latest \
  --platform managed \
  --region asia-southeast1 \
  --allow-unauthenticated \
  --set-env-vars ENVIRONMENT=production \
  --set-secrets SUPABASE_URL=supabase-url:latest,SUPABASE_ANON_KEY=supabase-anon-key:latest,SUPABASE_SERVICE_ROLE_KEY=supabase-service-key:latest,SECRET_KEY=secret-key:latest
```

### 8.2 Deployment ke Render.com

1. **Connect Repository:**
   - Login ke [Render.com](https://render.com)
   - Klik "New" → "Web Service"
   - Connect GitHub repository

2. **Configure Service:**
   - **Name:** jks-engine
   - **Environment:** Python 3
   - **Build Command:** `pip install -r requirements.txt && npm install && npm run build`
   - **Start Command:** `gunicorn app.main:app --workers 4 --worker-class uvicorn.workers.UvicornWorker --bind 0.0.0.0:$PORT`
   - **Environment Variables:** Tambahkan semua variabel dari `.env`

3. **Deploy:**
   - Klik "Create Web Service"
   - Render akan otomatis build dan deploy

### 8.3 Deployment dengan Docker

```bash
# Build Docker image
docker build -t jks-engine:latest .

# Run container
docker run -d \
  --name jks-engine \
  -p 8000:8080 \
  --env-file .env \
  jks-engine:latest

# Atau dengan docker-compose
docker-compose up -d
```

---

## 9. TROUBLESHOOTING

### 9.1 Database Connection Error

**Problem:** `Database Connection Failed`

**Solutions:**
1. Cek file `.env` - pastikan `SUPABASE_URL`, `SUPABASE_ANON_KEY`, dan `SUPABASE_SERVICE_ROLE_KEY` sudah benar
2. Cek koneksi internet
3. Cek apakah Supabase project masih aktif (tidak paused)
4. Test koneksi manual:
   ```bash
   python scripts/test_supabase_connection.py
   ```

### 9.2 Import Error

**Problem:** `ModuleNotFoundError: No module named 'app'`

**Solutions:**
1. Pastikan berada di root directory project
2. Pastikan virtual environment aktif
3. Install dependencies: `pip install -r requirements.txt`
4. Cek Python path:
   ```bash
   python -c "import sys; print(sys.path)"
   ```

### 9.3 Port Already in Use

**Problem:** `Address already in use`

**Solutions:**
1. Cek proses yang menggunakan port 8000:
   ```bash
   # Linux/Mac
   lsof -i :8000
   # Windows
   netstat -ano | findstr :8000
   ```
2. Kill proses atau gunakan port lain:
   ```bash
   python -m uvicorn app.main:app --reload --host 0.0.0.0 --port 8001
   ```

### 9.4 SECRET_KEY Error

**Problem:** `SECRET_KEY is required (fail-fast)`

**Solutions:**
1. Pastikan file `.env` ada di root directory
2. Pastikan `SECRET_KEY` minimal 32 karakter
3. Generate SECRET_KEY baru:
   ```bash
   python -c "import secrets; print(secrets.token_urlsafe(32))"
   ```

### 9.5 Frontend Build Error

**Problem:** `npm run build` fails

**Solutions:**
1. Install dependencies: `npm install`
2. Cek Node.js version (harus 18+)
3. Clear cache: `npm cache clean --force`
4. Delete `node_modules` dan reinstall:
   ```bash
   rm -rf node_modules package-lock.json
   npm install
   ```

### 9.6 Data Summary Conflict / Inkonsistensi

**Problem:** Angka di Division Summary berbeda dengan tabel detail, atau divisi orphan (e.g. TX4 1 toko) muncul

**Solutions:**
1. Baca analisis lengkap di **docs/ANALISIS_KONFLIK_DATA.md**
2. Jalankan `migrations/sql/COMMIT_STAGING_REPLACE_MODE.sql` di Supabase (agar upload replace benar)
3. Jalankan `migrations/sql/FIX_ORPHAN_TX4_STORE.sql` untuk hapus divisi orphan
4. Re-upload Excel via Upload Preview → Commit Staging

### 9.7 Logging Issues

**Problem:** Log file tidak terbuat atau kosong

**Solutions:**
1. Pastikan folder `logs/` ada:
   ```bash
   mkdir -p logs
   ```
2. Cek permission folder `logs/`
3. Cek `LOG_FILE` di `.env`
4. Cek `LOG_LEVEL` di `.env` (INFO, DEBUG, WARNING, ERROR)

---

## 10. CHECKLIST FINAL

### ✅ Pre-Deployment Checklist

- [ ] Python 3.9+ terinstall
- [ ] Virtual environment dibuat dan aktif
- [ ] Dependencies terinstall (`pip install -r requirements.txt`)
- [ ] File `.env` dibuat dengan semua variabel yang diperlukan
- [ ] SECRET_KEY sudah di-generate (minimal 32 karakter)
- [ ] Supabase credentials sudah benar
- [ ] Database migrations sudah dijalankan
- [ ] Database connection test berhasil
- [ ] Frontend build berhasil (`npm run build`)
- [ ] Backend server bisa start tanpa error
- [ ] Health check endpoint merespons (`/api/health`)
- [ ] Login berfungsi dengan credentials yang valid
- [ ] Logging berfungsi (cek `logs/jks_api.log`)

### ✅ Production Deployment Checklist

- [ ] Environment variables untuk production sudah di-set
- [ ] SECRET_KEY production berbeda dari development
- [ ] CORS origins sudah di-set dengan domain production
- [ ] Database production sudah di-setup
- [ ] Secrets di Secret Manager sudah di-setup (jika menggunakan Cloud Run)
- [ ] Docker image sudah di-build dan di-test
- [ ] Cloud Run service sudah di-deploy
- [ ] Domain sudah di-configure (jika menggunakan custom domain)
- [ ] SSL certificate sudah di-setup (HTTPS)
- [ ] Monitoring dan alerting sudah di-setup
- [ ] Backup database sudah di-setup
- [ ] Documentation sudah di-update

### ✅ Post-Deployment Checklist

- [ ] Aplikasi bisa diakses via URL production
- [ ] Login berfungsi di production
- [ ] API endpoints merespons dengan benar
- [ ] Database operations berfungsi
- [ ] Logging berfungsi
- [ ] Error handling bekerja dengan baik
- [ ] Performance acceptable (response time < 2s)
- [ ] No critical errors di logs

---

## 📞 SUPPORT & RESOURCES

### Dokumentasi Tambahan

- **README.md** - Overview aplikasi
- **docs/REVIEW_APLIKASI_MENYELURUH.md** - Review lengkap aplikasi
- **docs/ANALISIS_KONFLIK_DATA.md** - Analisis konflik data summary dan upload
- **docs/PERFORMANCE_OPTIMIZATIONS.md** - Optimasi performa
- **docs/SUPABASE_TROUBLESHOOTING.md** - Troubleshooting Supabase

### Kontak Support

Jika mengalami masalah yang tidak teratasi:

1. Cek file `logs/jks_api.log` untuk error details
2. Cek Supabase Dashboard untuk database issues
3. Cek Cloud Run logs (jika menggunakan Cloud Run)
4. Hubungi tim development

---

**Versi:** 1.0  
**Terakhir Diupdate:** Desember 2024  
**Aplikasi:** JKS Engine V2.5

