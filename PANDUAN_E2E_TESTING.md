# 🧪 Panduan End-to-End Testing JKS Engine

## 📋 Daftar Isi
1. [Persiapan Environment](#1-persiapan-environment)
2. [Setup dan Verifikasi](#2-setup-dan-verifikasi)
3. [Testing Backend API](#3-testing-backend-api)
4. [Testing Frontend](#4-testing-frontend)
5. [Testing User Flows End-to-End](#5-testing-user-flows-end-to-end)
6. [Testing Integrasi](#6-testing-integrasi)
7. [Checklist Final](#7-checklist-final)

---

## 1. Persiapan Environment

### 1.1 Verifikasi Prerequisites
```bash
# Cek versi Python (harus 3.9+)
python --version

# Cek apakah pip terinstall
pip --version

# Cek apakah virtual environment sudah dibuat (opsional tapi direkomendasikan)
# Jika belum, buat dengan:
python -m venv venv
# Aktifkan:
# Windows:
venv\Scripts\activate
# Linux/Mac:
source venv/bin/activate
```

### 1.2 Install Dependencies
```bash
# Install semua dependencies dari requirements.txt
pip install -r requirements.txt

# Verifikasi instalasi
pip list | grep fastapi
pip list | grep supabase
pip list | grep ortools
```

### 1.3 Setup Environment Variables
Buat file `.env` di root project (jika belum ada):

```env
# Database Supabase
SUPABASE_URL=your_supabase_url
SUPABASE_ANON_KEY=your_anon_key
SUPABASE_SERVICE_ROLE_KEY=your_service_role_key

# Security
SECRET_KEY=your_secret_key_min_32_chars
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

### 1.4 Verifikasi Koneksi Database
```bash
# Test koneksi Supabase (buat script test atau gunakan Python REPL)
python -c "
from app.core.supabase_singleton import supabase
try:
    result = supabase.table('master_regions').select('region_id').limit(1).execute()
    print('✅ Koneksi database berhasil')
    print(f'Data sample: {result.data}')
except Exception as e:
    print(f'❌ Koneksi database gagal: {e}')
"
```

---

## 2. Setup dan Verifikasi

### 2.1 Buat Direktori Logs
```bash
# Pastikan direktori logs ada
mkdir -p logs
# Windows:
if not exist logs mkdir logs
```

### 2.2 Verifikasi Struktur File
Pastikan file-file berikut ada:
- ✅ `app/main.py` - Entry point FastAPI
- ✅ `app/core/config.py` - Konfigurasi aplikasi
- ✅ `app/core/database.py` - Koneksi database
- ✅ `login.html` - Halaman login
- ✅ `dashboard.html` - Dashboard routing engine
- ✅ `hr-dashboard.html` - Dashboard HR management
- ✅ `portal.html` - Portal utama

### 2.3 Jalankan Backend Server
```bash
# Jalankan server dengan uvicorn
python -m uvicorn app.main:app --reload --host 0.0.0.0 --port 8000

# Atau gunakan script start.sh (jika di Linux/Mac)
# ./start.sh
```

**Verifikasi server berjalan:**
- Buka browser: `http://localhost:8000/docs` (Swagger UI)
- Atau: `http://localhost:8000/redoc` (ReDoc)
- Harus muncul dokumentasi API

### 2.4 Test Health Check Endpoint
```bash
# Test endpoint dasar
curl http://localhost:8000/api/health
# Atau buka di browser: http://localhost:8000/api/health
```

---

## 3. Testing Backend API

### 3.1 Testing Authentication Endpoints

#### 3.1.1 Test Login (POST /api/auth/login)
```bash
# Test dengan curl
curl -X POST http://localhost:8000/api/auth/login \
  -H "Content-Type: application/json" \
  -d '{
    "user_input": "test@example.com",
    "password": "testpassword"
  }'

# Atau gunakan Swagger UI di http://localhost:8000/docs
```

**Expected Response:**
```json
{
  "access_token": "eyJ...",
  "token_type": "bearer",
  "user": {
    "user_id": "...",
    "full_name": "...",
    "role": "...",
    ...
  }
}
```

**Test Cases:**
- ✅ Login dengan email valid
- ✅ Login dengan login_code valid
- ✅ Login dengan password salah (harus return 401)
- ✅ Login dengan user tidak ada (harus return 401)
- ✅ Login dengan form kosong (harus return 422)

#### 3.1.2 Test Get Current User (GET /api/auth/me)
```bash
# Setelah login, ambil token dari response sebelumnya
TOKEN="your_token_here"

curl -X GET http://localhost:8000/api/auth/me \
  -H "Authorization: Bearer $TOKEN"
```

**Test Cases:**
- ✅ Get user dengan token valid
- ✅ Get user tanpa token (harus return 401)
- ✅ Get user dengan token invalid (harus return 401)
- ✅ Get user dengan token expired (harus return 401)

#### 3.1.3 Test Change Password (POST /api/auth/change-password)
```bash
curl -X POST http://localhost:8000/api/auth/change-password \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{
    "old_password": "oldpass",
    "new_password": "newpass"
  }'
```

### 3.2 Testing User Management Endpoints

#### 3.2.1 Test Get Users (GET /api/user-management/users)
```bash
curl -X GET http://localhost:8000/api/user-management/users \
  -H "Authorization: Bearer $TOKEN"
```

**Test Cases:**
- ✅ Get users dengan role ADMIN_HQ (harus bisa akses semua)
- ✅ Get users dengan role MANAGER (harus terfilter sesuai scope)
- ✅ Test pagination (limit, offset)
- ✅ Test filtering (role, region, branch, depo)

#### 3.2.2 Test Create User (POST /api/user-management/users)
```bash
curl -X POST http://localhost:8000/api/user-management/users \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{
    "login_code": "TEST001",
    "email": "test@example.com",
    "full_name": "Test User",
    "role": "SALESMAN",
    ...
  }'
```

**Test Cases:**
- ✅ Create user dengan data valid
- ✅ Create user dengan email duplikat (harus return error)
- ✅ Create user dengan login_code duplikat (harus return error)
- ✅ Create user tanpa permission (harus return 403)

### 3.3 Testing Plan Management Endpoints

#### 3.3.1 Test Create Plan (POST /api/plan-management/plans)
```bash
curl -X POST http://localhost:8000/api/plan-management/plans \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{
    "plan_name": "Test Plan",
    "region": "JAKARTA",
    "depo_id": "DEPO001",
    "strategy": "NATURAL",
    "working_days": 5
  }'
```

**Test Cases:**
- ✅ Create plan dengan parameter valid
- ✅ Create plan dengan region tidak ada (harus return error)
- ✅ Create plan dengan depo tidak ada (harus return error)
- ✅ Test semua strategy (NATURAL, BLOCKING, CROSSDOCK, PIZZA)
- ✅ Test dengan working_days berbeda (5, 6)

#### 3.3.2 Test Get Plans (GET /api/plan-management/plans)
```bash
curl -X GET "http://localhost:8000/api/plan-management/plans?region=JAKARTA&limit=10&offset=0" \
  -H "Authorization: Bearer $TOKEN"
```

**Test Cases:**
- ✅ Get plans dengan filter region
- ✅ Get plans dengan filter depo
- ✅ Test pagination
- ✅ Test sorting

#### 3.3.3 Test Get Plan Details (GET /api/plan-management/plans/{plan_id})
```bash
curl -X GET http://localhost:8000/api/plan-management/plans/{plan_id} \
  -H "Authorization: Bearer $TOKEN"
```

### 3.4 Testing Boundary Services Endpoints

#### 3.4.1 Test Get Regions (GET /api/boundary-services/regions)
```bash
curl -X GET http://localhost:8000/api/boundary-services/regions \
  -H "Authorization: Bearer $TOKEN"
```

#### 3.4.2 Test Get Branches (GET /api/boundary-services/branches)
```bash
curl -X GET "http://localhost:8000/api/boundary-services/branches?region=JAKARTA" \
  -H "Authorization: Bearer $TOKEN"
```

#### 3.4.3 Test Get Depos (GET /api/boundary-services/depos)
```bash
curl -X GET "http://localhost:8000/api/boundary-services/depos?region=JAKARTA&branch_id=BRANCH001" \
  -H "Authorization: Bearer $TOKEN"
```

### 3.5 Testing Assignment Services Endpoints

#### 3.5.1 Test Get Slots (GET /api/assignment-services/slots)
```bash
curl -X GET "http://localhost:8000/api/assignment-services/slots?region=JAKARTA" \
  -H "Authorization: Bearer $TOKEN"
```

#### 3.5.2 Test Create Slot (POST /api/assignment-services/slots)
```bash
curl -X POST http://localhost:8000/api/assignment-services/slots \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{
    "slot_name": "Test Slot",
    "region": "JAKARTA",
    "depo_id": "DEPO001",
    ...
  }'
```

### 3.6 Testing Rate Limiting
```bash
# Test rate limiting dengan multiple requests cepat
for i in {1..110}; do
  curl -X GET http://localhost:8000/api/boundary-services/regions \
    -H "Authorization: Bearer $TOKEN"
  echo "Request $i"
done
# Request ke-101+ harus return 429 (Too Many Requests)
```

### 3.7 Testing Error Handling
```bash
# Test 404 - endpoint tidak ada
curl http://localhost:8000/api/nonexistent

# Test 422 - validation error
curl -X POST http://localhost:8000/api/auth/login \
  -H "Content-Type: application/json" \
  -d '{}'

# Test 500 - internal server error (jika ada)
```

---

## 4. Testing Frontend

### 4.1 Testing Login Page

**URL:** `http://localhost:8000/login.html`

**Test Cases:**
1. ✅ **UI Rendering**
   - Form login muncul dengan benar
   - Input fields (email/login code, password) ada
   - Checkbox "Remember Me" ada
   - Button "Login" ada dan enabled

2. ✅ **Form Validation**
   - Submit dengan form kosong → muncul warning
   - Submit dengan hanya email → muncul warning
   - Submit dengan hanya password → muncul warning

3. ✅ **Login Flow**
   - Login dengan credentials valid → redirect ke portal
   - Login dengan credentials invalid → muncul error message
   - Token disimpan di localStorage
   - User profile disimpan di localStorage

4. ✅ **Remember Me**
   - Centang "Remember Me" → user_input tersimpan
   - Reload page → user_input terisi otomatis

5. ✅ **Error Handling**
   - Network error → muncul error message
   - Server error → muncul error message

### 4.2 Testing Portal Page

**URL:** `http://localhost:8000/portal.html`

**Test Cases:**
1. ✅ **Access Control**
   - Akses tanpa login → redirect ke login
   - Akses dengan token valid → portal muncul

2. ✅ **Navigation**
   - Menu navigation muncul sesuai role
   - Klik menu → redirect ke halaman yang benar
   - Active menu ter-highlight

3. ✅ **User Profile Display**
   - Nama user muncul
   - Role user muncul
   - Logout button berfungsi

### 4.3 Testing Routing Engine Dashboard

**URL:** `http://localhost:8000/dashboard.html`

**Test Cases:**
1. ✅ **Page Load**
   - Dashboard load tanpa error
   - Filter dropdown terisi (region, branch, depo)
   - Map container muncul

2. ✅ **Plan Creation**
   - Form create plan muncul
   - Input semua field (plan name, region, depo, strategy, working days)
   - Submit create plan → plan terbuat
   - Progress indicator muncul saat processing
   - Success message muncul setelah selesai

3. ✅ **Plan List**
   - List plans muncul
   - Filter plans bekerja (region, depo, date range)
   - Pagination bekerja
   - Klik plan → detail plan muncul

4. ✅ **Map Visualization**
   - Map load dengan Leaflet
   - Markers muncul untuk stores
   - Routes muncul untuk salesman
   - Klik marker → info popup muncul
   - Zoom in/out bekerja

5. ✅ **Matrix View**
   - Toggle ke matrix view bekerja
   - Table matrix muncul
   - Sorting bekerja
   - Filter bekerja

6. ✅ **Plan Actions**
   - Edit plan → form edit muncul
   - Delete plan → confirmation muncul
   - Export plan → file download

### 4.4 Testing HR Dashboard

**URL:** `http://localhost:8000/hr-dashboard.html`

**Test Cases:**
1. ✅ **Slots Management**
   - List slots muncul
   - Create slot → form muncul, submit berhasil
   - Edit slot → form terisi, update berhasil
   - Delete slot → confirmation, delete berhasil
   - Activate/Deactivate slot bekerja

2. ✅ **Employees Management**
   - List employees muncul
   - Create employee → form muncul, submit berhasil
   - Edit employee → form terisi, update berhasil
   - Delete employee → confirmation, delete berhasil
   - Search/filter employees bekerja

3. ✅ **Assignments Management**
   - List assignments muncul
   - Create assignment → form muncul, submit berhasil
   - Edit assignment → form terisi, update berhasil
   - Delete assignment → confirmation, delete berhasil
   - Effective date validation bekerja

4. ✅ **Position History**
   - List position history muncul
   - Filter by employee bekerja
   - Filter by date range bekerja
   - Export history bekerja

### 4.5 Testing Cross-Browser Compatibility
Test di browser berikut:
- ✅ Chrome/Edge (latest)
- ✅ Firefox (latest)
- ✅ Safari (jika ada Mac)

### 4.6 Testing Responsive Design
Test di berbagai ukuran layar:
- ✅ Desktop (1920x1080)
- ✅ Laptop (1366x768)
- ✅ Tablet (768x1024)
- ✅ Mobile (375x667)

---

## 5. Testing User Flows End-to-End

### 5.1 Flow: Login → Create Plan → View Plan

**Steps:**
1. ✅ Buka `http://localhost:8000/login.html`
2. ✅ Login dengan credentials valid
3. ✅ Redirect ke portal
4. ✅ Klik menu "Routing Engine"
5. ✅ Di dashboard, klik "Create New Plan"
6. ✅ Isi form:
   - Plan Name: "Test Plan E2E"
   - Region: Pilih region
   - Depo: Pilih depo
   - Strategy: NATURAL
   - Working Days: 5
7. ✅ Klik "Create Plan"
8. ✅ Tunggu proses selesai (progress indicator)
9. ✅ Plan muncul di list
10. ✅ Klik plan → detail muncul
11. ✅ Map menampilkan routes
12. ✅ Matrix view menampilkan data

**Expected Results:**
- Semua step berjalan tanpa error
- Plan terbuat di database
- Routes ter-generate dengan benar
- Map menampilkan visualisasi yang benar

### 5.2 Flow: Login → Manage Slots → Assign Employee

**Steps:**
1. ✅ Login sebagai ADMIN_HQ
2. ✅ Buka HR Dashboard
3. ✅ Klik "Slots Management"
4. ✅ Klik "Create New Slot"
5. ✅ Isi form slot:
   - Slot Name: "Test Slot E2E"
   - Region: Pilih region
   - Depo: Pilih depo
   - Role Type: SALESMAN
6. ✅ Submit → slot terbuat
7. ✅ Klik "Employees Management"
8. ✅ Klik "Create New Employee" (jika belum ada)
9. ✅ Isi form employee
10. ✅ Submit → employee terbuat
11. ✅ Klik "Assignments Management"
12. ✅ Klik "Create New Assignment"
13. ✅ Pilih slot dan employee
14. ✅ Set effective date
15. ✅ Submit → assignment terbuat

**Expected Results:**
- Slot terbuat di database
- Employee terbuat di database
- Assignment terbuat dan link ke slot & employee
- Effective date tersimpan dengan benar

### 5.3 Flow: Login → View Plan → Edit Plan → Delete Plan

**Steps:**
1. ✅ Login
2. ✅ Buka Routing Engine Dashboard
3. ✅ Pilih plan dari list
4. ✅ View plan details
5. ✅ Klik "Edit Plan"
6. ✅ Ubah beberapa field (misal: plan name)
7. ✅ Submit → plan ter-update
8. ✅ Verifikasi perubahan tersimpan
9. ✅ Klik "Delete Plan"
10. ✅ Konfirmasi delete
11. ✅ Plan terhapus dari list

**Expected Results:**
- Edit berhasil, perubahan tersimpan
- Delete berhasil, plan hilang dari list
- Data terhapus dari database

### 5.4 Flow: Multi-User Permission Testing

**Test dengan berbagai role:**

1. ✅ **ADMIN_HQ**
   - Bisa akses semua fitur
   - Bisa create/edit/delete semua resources
   - Bisa switch region/branch/depo

2. ✅ **ADMIN_REGIONAL**
   - Bisa akses fitur di region sendiri
   - Tidak bisa akses region lain
   - Bisa create/edit/delete di scope region

3. ✅ **MANAGER**
   - Bisa akses fitur di branch/depo sendiri
   - Tidak bisa akses branch/depo lain
   - Bisa view plans, tidak bisa delete

4. ✅ **SPV**
   - Bisa view plans di scope sendiri
   - Tidak bisa create/edit/delete plans
   - Bisa view assignments

5. ✅ **SALESMAN**
   - Hanya bisa view plans assigned ke dia
   - Tidak bisa create/edit/delete
   - Bisa view own profile

---

## 6. Testing Integrasi

### 6.1 Testing Database Integration

**Test Cases:**
1. ✅ **Data Consistency**
   - Create plan → data tersimpan di `plans` table
   - Create slot → data tersimpan di `slots` table
   - Create assignment → data tersimpan di `assignments` table
   - Foreign key constraints bekerja

2. ✅ **Transaction Integrity**
   - Create plan dengan error → rollback (tidak ada data partial)
   - Update dengan constraint violation → error, tidak update

3. ✅ **View dan Function**
   - `view_auth_session` return data benar
   - Function `get_stores_summary` bekerja
   - Function `get_staging_stores` bekerja

### 6.2 Testing Authentication Integration

**Test Cases:**
1. ✅ **JWT Token Flow**
   - Login → token generated
   - Token digunakan untuk request → authorized
   - Token expired → request rejected
   - Token invalid → request rejected

2. ✅ **Session Management**
   - Multiple login → token baru replace token lama
   - Logout → token invalidated (jika ada mechanism)
   - Remember me → session persist

### 6.3 Testing API-Frontend Integration

**Test Cases:**
1. ✅ **API Calls dari Frontend**
   - Semua API calls menggunakan base URL yang benar
   - Headers (Authorization, Content-Type) ter-set dengan benar
   - Error handling di frontend menampilkan pesan yang tepat

2. ✅ **Data Flow**
   - API return data → frontend render dengan benar
   - Frontend submit data → API terima dan proses dengan benar
   - Loading states muncul saat API call

### 6.4 Testing Performance

**Test Cases:**
1. ✅ **Response Time**
   - Simple GET request < 500ms
   - Complex query (plan creation) < 30s untuk 2000 stores
   - Pagination response < 1s

2. ✅ **Concurrent Requests**
   - Multiple users login bersamaan → tidak error
   - Multiple plan creation bersamaan → handled dengan concurrency limit

3. ✅ **Large Data**
   - Load 1000+ plans → pagination bekerja
   - Load 2000+ stores → tidak timeout
   - Map dengan 1000+ markers → render dengan baik

---

## 7. Checklist Final

### 7.1 Pre-Deployment Checklist

- [ ] ✅ Semua environment variables ter-set dengan benar
- [ ] ✅ Database migrations sudah dijalankan
- [ ] ✅ Logs directory ada dan writable
- [ ] ✅ CORS origins sudah dikonfigurasi dengan benar
- [ ] ✅ Rate limiting sudah dikonfigurasi
- [ ] ✅ Error handling bekerja di semua endpoint
- [ ] ✅ Authentication & authorization bekerja
- [ ] ✅ Frontend bisa connect ke backend
- [ ] ✅ Semua user flows berjalan tanpa error

### 7.2 Security Checklist

- [ ] ✅ Tidak ada hardcoded credentials
- [ ] ✅ Password hashing bekerja (bcrypt)
- [ ] ✅ JWT tokens expire dengan benar
- [ ] ✅ CORS protection aktif
- [ ] ✅ Rate limiting aktif
- [ ] ✅ Input validation di semua endpoint
- [ ] ✅ SQL injection protection (parameterized queries)
- [ ] ✅ XSS protection (sanitization)

### 7.3 Functionality Checklist

- [ ] ✅ Login/Logout bekerja
- [ ] ✅ User management (CRUD) bekerja
- [ ] ✅ Plan management (CRUD) bekerja
- [ ] ✅ Route generation bekerja
- [ ] ✅ Map visualization bekerja
- [ ] ✅ Matrix view bekerja
- [ ] ✅ Slots management bekerja
- [ ] ✅ Employees management bekerja
- [ ] ✅ Assignments management bekerja
- [ ] ✅ Position history bekerja
- [ ] ✅ Permissions & RBAC bekerja
- [ ] ✅ Filtering & pagination bekerja

### 7.4 UI/UX Checklist

- [ ] ✅ Responsive design bekerja
- [ ] ✅ Loading states muncul
- [ ] ✅ Error messages jelas dan informatif
- [ ] ✅ Success messages muncul
- [ ] ✅ Navigation intuitive
- [ ] ✅ Forms validation bekerja
- [ ] ✅ Confirmation dialogs muncul untuk destructive actions

### 7.5 Documentation Checklist

- [ ] ✅ API documentation (Swagger) up-to-date
- [ ] ✅ README.md up-to-date
- [ ] ✅ Environment variables documented
- [ ] ✅ Deployment guide up-to-date

---

## 🐛 Troubleshooting

### Issue: Backend tidak start
**Solution:**
- Cek environment variables (.env file)
- Cek koneksi database
- Cek port 8000 tidak digunakan aplikasi lain
- Cek logs di `logs/jks_api.log`

### Issue: Frontend tidak bisa connect ke backend
**Solution:**
- Cek CORS configuration
- Cek API_BASE_URL di frontend
- Cek backend server running
- Cek browser console untuk error

### Issue: Authentication error
**Solution:**
- Cek SECRET_KEY di .env
- Cek token di localStorage
- Cek token expiration
- Cek user credentials di database

### Issue: Database connection error
**Solution:**
- Cek SUPABASE_URL dan keys di .env
- Cek network connection
- Cek Supabase dashboard untuk status
- Cek firewall/proxy settings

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

**Selamat Testing! 🚀**

