# 🧪 Panduan Praktis Testing End-to-End JKS Engine

## 📋 Daftar Isi
1. [Persiapan Awal](#1-persiapan-awal)
2. [Setup Environment](#2-setup-environment)
3. [Jalankan Backend](#3-jalankan-backend)
4. [Test Login & Authentication](#4-test-login--authentication)
5. [Test Routing Engine Dashboard](#5-test-routing-engine-dashboard)
6. [Test HR Dashboard](#6-test-hr-dashboard)
7. [Test User Flows Lengkap](#7-test-user-flows-lengkap)
8. [Troubleshooting](#8-troubleshooting)

---

## 1. Persiapan Awal

### 1.1 Cek Prerequisites
```bash
# Cek Python version (harus 3.9+)
python --version

# Cek pip
pip --version

# Cek apakah direktori logs ada
# Windows:
if not exist logs mkdir logs
# Linux/Mac:
mkdir -p logs
```

### 1.2 Install Dependencies
```bash
# Install semua dependencies
pip install -r requirements.txt

# Verifikasi instalasi penting
pip list | findstr fastapi
pip list | findstr supabase
pip list | findstr uvicorn
```

---

## 2. Setup Environment

### 2.1 Buat File .env
Buat file `.env` di root project dengan isi:

```env
# Database Supabase
SUPABASE_URL=https://your-project.supabase.co
SUPABASE_ANON_KEY=your_anon_key_here
SUPABASE_SERVICE_ROLE_KEY=your_service_role_key_here

# Security
SECRET_KEY=your_secret_key_min_32_characters_long
ALGORITHM=HS256
ACCESS_TOKEN_EXPIRE_MINUTES=480

# CORS
ALLOWED_ORIGINS=http://localhost:8000,http://127.0.0.1:8000

# Rate Limiting
RATE_LIMIT_PER_MINUTE=100
RATE_LIMIT_LOGIN_PER_MINUTE=5

# Logging
LOG_LEVEL=INFO
LOG_FILE=logs/jks_api.log

# TSP Settings
TSP_TIME_LIMIT_SECONDS=30

# Environment
ENVIRONMENT=development
```

**⚠️ PENTING:** 
- Jangan hardcode credentials di kode
- Pastikan `.env` sudah di-ignore di `.gitignore`
- Gunakan credentials yang valid untuk testing

### 2.2 Test Koneksi Database
```bash
# Test koneksi (Windows PowerShell)
python -c "from app.core.supabase_singleton import supabase; result = supabase.table('master_regions').select('region_id').limit(1).execute(); print('✅ Koneksi database berhasil' if result.data else '❌ Koneksi database gagal')"
```

---

## 3. Jalankan Backend

### 3.1 Start Server
```bash
# Jalankan backend server
python -m uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

**Expected Output:**
```
INFO:     Uvicorn running on http://0.0.0.0:8000 (Press CTRL+C to quit)
INFO:     Started reloader process
INFO:     Started server process
INFO:     Waiting for application startup.
INFO:     Application startup complete.
```

### 3.2 Verifikasi Server Berjalan
Buka browser dan akses:
- **Swagger UI:** `http://localhost:8000/docs`
- **Health Check:** `http://localhost:8000/api/health`

**Expected Response (Health Check):**
```json
{
  "status": "healthy",
  "version": "2.5",
  "project": "jks_engine",
  "timestamp": "2025-01-XX...",
  "environment": "development"
}
```

---

## 4. Test Login & Authentication

### 4.1 Test Login Page
1. Buka browser: `http://localhost:8000/login.html`
2. Buka Developer Console (F12) → tab **Console** dan **Network**
3. **Expected:** Form login muncul dengan 2 field (Email/Login Code, Password)

### 4.2 Test Login dengan Email
**Steps:**
1. Input email user yang ada di database (contoh: `admin@company.com`)
2. Input password yang sesuai
3. Klik tombol "Login"

**Expected Results:**
- ✅ Redirect ke `/portal.html`
- ✅ Console: `[AUTH] Login successful`
- ✅ Network tab: POST `/api/auth/login` status `200 OK`
- ✅ Token tersimpan di localStorage

**Test dengan curl (alternatif):**
```bash
curl -X POST http://localhost:8000/api/auth/login ^
  -H "Content-Type: application/json" ^
  -d "{\"user_input\": \"admin@company.com\", \"password\": \"yourpassword\"}"
```

### 4.3 Test Login dengan Login Code
**Steps:**
1. Input login code (slot_id) yang ada di database (contoh: `R14`)
2. Input password yang sesuai
3. Klik tombol "Login"

**Expected Results:** Sama seperti 4.2

### 4.4 Test Error Cases
**Test Cases:**
- ❌ Email/login code tidak ada → Error: `Email/Login code atau password salah`
- ❌ Password salah → Error: `Email/Login code atau password salah`
- ❌ Form kosong → JavaScript validation error

### 4.5 Verifikasi Token
Setelah login berhasil, test endpoint yang memerlukan auth:

```bash
# Ambil token dari response login sebelumnya
TOKEN="your_token_here"

# Test get current user
curl -X GET http://localhost:8000/api/auth/me ^
  -H "Authorization: Bearer %TOKEN%"
```

**Expected Response:**
```json
{
  "user_id": "...",
  "full_name": "...",
  "role": "...",
  ...
}
```

---

## 5. Test Routing Engine Dashboard

### 5.1 Akses Dashboard
1. Login terlebih dahulu (lihat section 4)
2. Buka: `http://localhost:8000/dashboard.html`
3. **Expected:** Dashboard load tanpa error, filter dropdown terisi

### 5.2 Test Create Plan
**Steps:**
1. Klik "Create New Plan" atau buka form create plan
2. Isi form:
   - **Plan Name:** "Test Plan E2E"
   - **Region:** Pilih region (contoh: JAKARTA)
   - **Depo:** Pilih depo
   - **Strategy:** NATURAL
   - **Working Days:** 5
3. Klik "Create Plan"
4. Tunggu proses selesai (progress indicator muncul)

**Expected Results:**
- ✅ Progress indicator muncul
- ✅ Success message muncul setelah selesai
- ✅ Plan muncul di list plans
- ✅ Tidak ada error di console

**Test dengan API (alternatif):**
```bash
curl -X POST http://localhost:8000/api/plan-management/plans ^
  -H "Authorization: Bearer %TOKEN%" ^
  -H "Content-Type: application/json" ^
  -d "{\"plan_name\": \"Test Plan API\", \"region\": \"JAKARTA\", \"depo_id\": \"DEPO001\", \"strategy\": \"NATURAL\", \"working_days\": 5}"
```

### 5.3 Test View Plan
**Steps:**
1. Pilih plan dari list
2. Klik plan untuk melihat detail
3. **Expected:** 
   - Detail plan muncul
   - Map menampilkan routes (jika ada)
   - Matrix view menampilkan data

### 5.4 Test Filter Plans
**Steps:**
1. Gunakan filter dropdown (Region, Depo, Date Range)
2. **Expected:** List plans ter-filter sesuai pilihan

### 5.5 Test Map Visualization
**Steps:**
1. Buka plan yang sudah dibuat
2. **Expected:**
   - Map load dengan Leaflet
   - Markers muncul untuk stores
   - Routes muncul untuk salesman
   - Klik marker → info popup muncul

### 5.6 Test Matrix View
**Steps:**
1. Toggle ke matrix view
2. **Expected:**
   - Table matrix muncul
   - Sorting bekerja
   - Filter bekerja

---

## 6. Test HR Dashboard

### 6.1 Akses HR Dashboard
1. Login sebagai ADMIN_HQ atau role yang memiliki akses
2. Buka: `http://localhost:8000/hr-dashboard.html`
3. **Expected:** HR Dashboard load tanpa error

### 6.2 Test Slots Management
**Steps:**
1. Klik "Slots Management"
2. **Create Slot:**
   - Klik "Create New Slot"
   - Isi form (Slot Name, Region, Depo, Role Type)
   - Submit → slot terbuat
3. **Edit Slot:**
   - Klik slot dari list
   - Edit beberapa field
   - Submit → slot ter-update
4. **Delete Slot:**
   - Klik delete pada slot
   - Konfirmasi → slot terhapus

**Expected Results:**
- ✅ CRUD operations bekerja
- ✅ Data tersimpan di database
- ✅ Tidak ada error

### 6.3 Test Employees Management
**Steps:**
1. Klik "Employees Management"
2. **Create Employee:**
   - Klik "Create New Employee"
   - Isi form (NIK, Email, Full Name, dll)
   - Submit → employee terbuat
3. **Edit/Delete Employee:** Sama seperti slots

**Expected Results:**
- ✅ CRUD operations bekerja
- ✅ Validation bekerja (email unique, dll)

### 6.4 Test Assignments Management
**Steps:**
1. Klik "Assignments Management"
2. **Create Assignment:**
   - Klik "Create New Assignment"
   - Pilih slot dan employee
   - Set effective date
   - Submit → assignment terbuat
3. **Edit Assignment:**
   - Edit effective date atau end date
   - Submit → assignment ter-update

**Expected Results:**
- ✅ Assignment terbuat dan link ke slot & employee
- ✅ Effective date validation bekerja
- ✅ End date filter bekerja (lihat ANALISIS_DAMPAK_END_DATE_KE_LOGIN.md)

### 6.5 Test Position History
**Steps:**
1. Klik "Position History"
2. Filter by employee atau date range
3. **Expected:** List position history muncul dengan benar

---

## 7. Test User Flows Lengkap

### 7.1 Flow: Login → Create Plan → View Plan
**Checklist:**
- [ ] Login berhasil
- [ ] Redirect ke portal
- [ ] Akses Routing Engine Dashboard
- [ ] Create plan berhasil
- [ ] Plan muncul di list
- [ ] View plan detail berhasil
- [ ] Map menampilkan routes
- [ ] Matrix view menampilkan data

### 7.2 Flow: Login → Manage Slots → Assign Employee
**Checklist:**
- [ ] Login sebagai ADMIN_HQ
- [ ] Akses HR Dashboard
- [ ] Create slot berhasil
- [ ] Create employee berhasil (jika belum ada)
- [ ] Create assignment berhasil
- [ ] Assignment link ke slot & employee
- [ ] Effective date tersimpan dengan benar

### 7.3 Flow: Multi-User Permission Testing
**Test dengan berbagai role:**

**ADMIN_HQ:**
- [ ] Bisa akses semua fitur
- [ ] Bisa create/edit/delete semua resources
- [ ] Bisa switch region/branch/depo

**ADMIN_REGIONAL:**
- [ ] Bisa akses fitur di region sendiri
- [ ] Tidak bisa akses region lain
- [ ] Bisa create/edit/delete di scope region

**MANAGER:**
- [ ] Bisa akses fitur di branch/depo sendiri
- [ ] Tidak bisa akses branch/depo lain
- [ ] Bisa view plans, tidak bisa delete

**SPV:**
- [ ] Bisa view plans di scope sendiri
- [ ] Tidak bisa create/edit/delete plans
- [ ] Bisa view assignments

**SALESMAN:**
- [ ] Hanya bisa view plans assigned ke dia
- [ ] Tidak bisa create/edit/delete
- [ ] Bisa view own profile

---

## 8. Troubleshooting

### 8.1 Backend Tidak Start
**Gejala:** Error saat menjalankan `uvicorn`

**Solusi:**
1. Cek `.env` file sudah ada dan valid
2. Cek koneksi database (SUPABASE_URL dan keys)
3. Cek port 8000 tidak digunakan aplikasi lain
4. Cek logs di `logs/jks_api.log`
5. Cek Python version (harus 3.9+)

### 8.2 Frontend Tidak Bisa Connect ke Backend
**Gejala:** Error di browser console, API calls gagal

**Solusi:**
1. Buka browser console (F12) untuk lihat error
2. Cek CORS configuration di `app/core/config.py`
3. Cek backend server running (`http://localhost:8000/api/health`)
4. Cek `ALLOWED_ORIGINS` di `.env` file
5. Cek API_BASE_URL di frontend (harus `http://localhost:8000`)

### 8.3 Authentication Error
**Gejala:** Login gagal, token invalid

**Solusi:**
1. Cek `SECRET_KEY` di `.env` (min 32 karakter)
2. Cek token di localStorage (browser DevTools → Application → Local Storage)
3. Cek token expiration (default 480 menit)
4. Cek user credentials di database:
   ```sql
   SELECT email, password_text IS NOT NULL as has_password
   FROM master_employee
   WHERE email = 'your_email@company.com';
   ```
5. Cek view `view_auth_session` return data:
   ```sql
   SELECT * FROM view_auth_session
   WHERE email = 'your_email@company.com';
   ```

### 8.4 Database Connection Error
**Gejala:** Error koneksi ke Supabase

**Solusi:**
1. Cek `SUPABASE_URL` dan keys di `.env`
2. Cek network connection
3. Cek Supabase dashboard untuk status
4. Cek firewall/proxy settings
5. Test koneksi manual:
   ```python
   from app.core.supabase_singleton import supabase
   result = supabase.table('master_regions').select('region_id').limit(1).execute()
   print(result.data)
   ```

### 8.5 Plan Creation Error
**Gejala:** Create plan gagal atau timeout

**Solusi:**
1. Cek data stores di database (harus ada stores untuk region/depo)
2. Cek data salesman/assignments (harus ada assignments aktif)
3. Cek TSP_TIME_LIMIT_SECONDS di `.env` (default 30 detik)
4. Cek logs di `logs/jks_api.log` untuk error detail
5. Test dengan region/depo yang lebih kecil dulu

### 8.6 View Auth Session Error
**Gejala:** User tidak muncul di `view_auth_session`

**Solusi:**
1. Cek assignment aktif:
   ```sql
   SELECT * FROM master_assignment
   WHERE nik = 'YOUR_NIK' AND is_active = TRUE;
   ```
2. Cek effective_date dan end_date:
   ```sql
   SELECT * FROM master_assignment
   WHERE nik = 'YOUR_NIK'
   AND (effective_date IS NULL OR effective_date <= CURRENT_DATE)
   AND (end_date IS NULL OR end_date > CURRENT_DATE);
   ```
3. Cek slot job_title tidak NULL:
   ```sql
   SELECT slot_id, job_title FROM master_slots
   WHERE slot_id = 'YOUR_SLOT_ID';
   ```

---

## ✅ Checklist Final Testing

### Pre-Deployment Checklist
- [ ] Semua environment variables ter-set dengan benar
- [ ] Database migrations sudah dijalankan
- [ ] Logs directory ada dan writable
- [ ] CORS origins sudah dikonfigurasi dengan benar
- [ ] Rate limiting sudah dikonfigurasi
- [ ] Error handling bekerja di semua endpoint
- [ ] Authentication & authorization bekerja
- [ ] Frontend bisa connect ke backend
- [ ] Semua user flows berjalan tanpa error

### Security Checklist
- [ ] Tidak ada hardcoded credentials
- [ ] Password hashing bekerja (bcrypt)
- [ ] JWT tokens expire dengan benar
- [ ] CORS protection aktif
- [ ] Rate limiting aktif
- [ ] Input validation di semua endpoint

### Functionality Checklist
- [ ] Login/Logout bekerja
- [ ] User management (CRUD) bekerja
- [ ] Plan management (CRUD) bekerja
- [ ] Route generation bekerja
- [ ] Map visualization bekerja
- [ ] Matrix view bekerja
- [ ] Slots management bekerja
- [ ] Employees management bekerja
- [ ] Assignments management bekerja
- [ ] Position history bekerja
- [ ] Permissions & RBAC bekerja
- [ ] Filtering & pagination bekerja

---

## 📝 Catatan Testing

**Tanggal Testing:** _______________

**Tester:** _______________

**Environment:** Development / Staging / Production

**Hasil Testing:**
- Total Test Cases: ______
- Passed: ______
- Failed: ______
- Blocked: ______

**Issues Found:**
1. 
2. 
3. 

**Notes:**
- 
- 
- 

---

## 📚 Referensi

- **PANDUAN_E2E_TESTING.md** - Panduan lengkap dengan detail teknis
- **QUICK_START_E2E_TESTING.md** - Quick start guide
- **TEST_LOGIN_STEP_BY_STEP.md** - Panduan khusus test login
- **ANALISIS_DAMPAK_END_DATE_KE_LOGIN.md** - Analisis filter end_date

---

**Selamat Testing! 🚀**

