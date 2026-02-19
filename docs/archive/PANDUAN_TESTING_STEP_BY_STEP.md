# 🧪 PANDUAN TESTING STEP BY STEP - JKS ENGINE

**Panduan Praktis untuk Testing Sistem dari Awal sampai Akhir**

---

## 📋 DAFTAR ISI

1. [Persiapan Awal](#1-persiapan-awal)
2. [Test Koneksi Dasar](#2-test-koneksi-dasar)
3. [Test Backend Server](#3-test-backend-server)
4. [Test Authentication](#4-test-authentication)
5. [Test API Endpoints](#5-test-api-endpoints)
6. [Test Frontend Pages](#6-test-frontend-pages)
7. [Test User Flows](#7-test-user-flows)
8. [Troubleshooting](#8-troubleshooting)

---

## 1. PERSIAPAN AWAL

### ✅ Step 1.1: Cek Environment

**Buka terminal/PowerShell di folder project:**

```powershell
# Cek apakah kita di folder yang benar
pwd
# Harusnya: D:\PROJECT\JKS-ENGINE\nabaticuan

# Cek apakah file .env ada
dir .env
# Atau
ls .env
```

**✅ Expected:** File `.env` harus ada

**❌ Jika tidak ada:** 
- Copy dari `.env.example` (jika ada)
- Atau buat file `.env` dengan isi:
```
SUPABASE_URL=your_supabase_url
SUPABASE_ANON_KEY=your_anon_key
SUPABASE_SERVICE_ROLE_KEY=your_service_key
SECRET_KEY=your_secret_key_min_32_chars
```

---

### ✅ Step 1.2: Install Dependencies

```powershell
# Install semua package yang diperlukan
pip install -r requirements.txt
```

**✅ Expected:** Semua package terinstall tanpa error

**❌ Jika error:** 
- Cek koneksi internet
- Cek Python version (harus 3.9+): `python --version`

---

### ✅ Step 1.3: Buat Direktori Logs

```powershell
# Buat folder logs jika belum ada
if (!(Test-Path logs)) { New-Item -ItemType Directory -Path logs }
```

**✅ Expected:** Folder `logs` terbuat

---

## 2. TEST KONEKSI DASAR

### ✅ Step 2.1: Test Koneksi Database

```powershell
# Test koneksi ke Supabase
python -c "from app.core.supabase_singleton import get_supabase; supabase = get_supabase(); result = supabase.table('master_regions').select('region_id').limit(1).execute(); print('✅ Koneksi database berhasil!' if result.data else '❌ Koneksi database gagal')"
```

**✅ Expected Output:**
```
✅ Koneksi database berhasil!
```

**❌ Jika Error:**
- Cek file `.env` sudah benar
- Cek kredensial Supabase valid
- Cek koneksi internet

---

### ✅ Step 2.2: Test Import Modules

```powershell
# Test apakah semua module bisa diimport
python -c "from app.main import app; from app.core.config import settings; print('✅ Semua module berhasil diimport'); print(f'Environment: {settings.environment}')"
```

**✅ Expected Output:**
```
✅ Semua module berhasil diimport
Environment: development
```

---

## 3. TEST BACKEND SERVER

### ✅ Step 3.1: Start Backend Server

**Buka terminal baru (biarkan terminal ini tetap running):**

```powershell
# Jalankan backend server
python -m uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

**✅ Expected Output:**
```
INFO:     Uvicorn running on http://0.0.0.0:8000 (Press CTRL+C to quit)
INFO:     Started reloader process [xxxxx]
INFO:     Started server process [xxxxx]
INFO:     Waiting for application startup.
INFO:     Application startup complete.
```

**❌ Jika Error:**
- Cek port 8000 tidak digunakan aplikasi lain
- Cek file `.env` sudah benar
- Cek logs di `logs/jks_api.log`

---

### ✅ Step 3.2: Test Health Check Endpoint

**Buka browser atau gunakan curl:**

**Option 1: Browser**
- Buka: `http://localhost:8000/api/health`

**Option 2: PowerShell**
```powershell
# Test health check
Invoke-WebRequest -Uri "http://localhost:8000/api/health" -Method GET | Select-Object -ExpandProperty Content
```

**✅ Expected Response:**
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

### ✅ Step 3.3: Test Swagger UI

**Buka browser:**
- URL: `http://localhost:8000/docs`

**✅ Expected:** 
- Halaman Swagger UI muncul
- Semua endpoint terlihat di sidebar
- Bisa expand/collapse endpoint

---

## 4. TEST AUTHENTICATION

### ✅ Step 4.1: Test Login Page

**Buka browser:**
- URL: `http://localhost:8000/login.html`

**✅ Expected:**
- Halaman login muncul
- Ada 2 field: "Email/Login Code" dan "Password"
- Ada tombol "Login"
- Tidak ada error di console (F12 → Console)

---

### ✅ Step 4.2: Test Login dengan Email

**Persiapan:** Siapkan credentials user yang valid dari database

**Steps:**
1. Buka browser: `http://localhost:8000/login.html`
2. Buka Developer Tools (F12) → tab **Network**
3. Input email di field "Email/Login Code"
4. Input password di field "Password"
5. Klik tombol "Login"

**✅ Expected:**
- Network tab: POST `/api/auth/login` status `200 OK`
- Response berisi `access_token`
- Redirect ke `/portal.html` atau dashboard
- Token tersimpan di localStorage (F12 → Application → Local Storage)

**❌ Jika Error:**
- Cek Network tab untuk error message
- Cek Console tab untuk JavaScript errors
- Cek credentials user valid di database

---

### ✅ Step 4.3: Test Login dengan Login Code

**Steps:**
1. Buka: `http://localhost:8000/login.html`
2. Input login code (contoh: `R14`) di field "Email/Login Code"
3. Input password
4. Klik "Login"

**✅ Expected:** Login berhasil sama seperti dengan email

---

### ✅ Step 4.4: Test Login Error Cases

**Test 1: Password Salah**
1. Input email/login code yang benar
2. Input password yang **salah**
3. Klik "Login"

**✅ Expected:**
- Error message: "Email/Login code atau password salah"
- Tidak redirect
- Bisa input ulang

**Test 2: User Tidak Ada**
1. Input email/login code yang **tidak ada** di database
2. Input password apapun
3. Klik "Login"

**✅ Expected:**
- Error message: "Email/Login code atau password salah"
- Tidak redirect

---

### ✅ Step 4.5: Test Get Current User Info

**Persiapan:** Harus sudah login (ada token di localStorage)

**Buka browser console (F12 → Console):**
```javascript
// Ambil token dari localStorage
const token = localStorage.getItem('token') || localStorage.getItem('access_token');

// Test endpoint /api/auth/me
fetch('http://localhost:8000/api/auth/me', {
  headers: {
    'Authorization': `Bearer ${token}`
  }
})
.then(r => r.json())
.then(data => console.log('✅ User info:', data))
.catch(err => console.error('❌ Error:', err));
```

**✅ Expected:**
```json
{
  "status": "success",
  "user": {
    "id": "...",
    "login_code": "...",
    "full_name": "...",
    "role": "...",
    ...
  }
}
```

---

## 5. TEST API ENDPOINTS

### ✅ Step 5.1: Test dengan Swagger UI

**Buka:** `http://localhost:8000/docs`

**Steps:**
1. Cari endpoint `/api/auth/login`
2. Klik "Try it out"
3. Input JSON body:
```json
{
  "user_input": "your_email@example.com",
  "password": "yourpassword"
}
```
4. Klik "Execute"

**✅ Expected:**
- Response 200 OK
- Response body berisi `access_token`

---

### ✅ Step 5.2: Test dengan PowerShell (curl alternative)

**Test Login:**
```powershell
$body = @{
    user_input = "your_email@example.com"
    password = "yourpassword"
} | ConvertTo-Json

Invoke-RestMethod -Uri "http://localhost:8000/api/auth/login" `
    -Method POST `
    -ContentType "application/json" `
    -Body $body
```

**✅ Expected:** Response berisi `access_token`

---

### ✅ Step 5.3: Test Protected Endpoints

**Persiapan:** Ambil token dari login sebelumnya

```powershell
# Simpan token (ganti dengan token yang valid)
$token = "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9..."

# Test endpoint yang butuh authentication
Invoke-RestMethod -Uri "http://localhost:8000/api/auth/me" `
    -Method GET `
    -Headers @{
        "Authorization" = "Bearer $token"
    }
```

**✅ Expected:** Response berisi user info

**❌ Jika 401 Unauthorized:**
- Token expired atau invalid
- Login ulang untuk dapat token baru

---

## 6. TEST FRONTEND PAGES

### ✅ Step 6.1: Test Login Page

**Buka:** `http://localhost:8000/login.html`

**Checklist:**
- [ ] Halaman muncul tanpa error
- [ ] Form login terlihat
- [ ] Bisa input text di field
- [ ] Tombol Login bisa diklik
- [ ] Tidak ada error di console (F12)

---

### ✅ Step 6.2: Test Portal Page

**Buka:** `http://localhost:8000/portal.html`

**Persiapan:** Harus sudah login

**Checklist:**
- [ ] Halaman portal muncul
- [ ] Nama user terlihat
- [ ] Menu navigasi muncul
- [ ] Tidak ada error di console

---

### ✅ Step 6.3: Test Dashboard

**Buka:** `http://localhost:8000/dashboard.html`

**Persiapan:** Harus sudah login dengan role yang sesuai

**Checklist:**
- [ ] Dashboard muncul
- [ ] List plans terlihat (jika ada)
- [ ] Tidak ada error di console
- [ ] Map view bisa diakses (jika ada data)

---

### ✅ Step 6.4: Test HR Dashboard

**Buka:** `http://localhost:8000/hr-dashboard.html`

**Persiapan:** Harus sudah login dengan role ADMIN atau MANAGER

**Checklist:**
- [ ] HR Dashboard muncul
- [ ] Menu user management terlihat
- [ ] Tidak ada error di console

---

## 7. TEST USER FLOWS

### ✅ Step 7.1: Flow Login → Portal → Dashboard

**Steps:**
1. Buka `http://localhost:8000/login.html`
2. Login dengan credentials valid
3. **Expected:** Redirect ke portal
4. Klik menu "Routing Engine" atau "Dashboard"
5. **Expected:** Dashboard muncul
6. Cek apakah data plans ter-load

**✅ Success Criteria:**
- Login berhasil
- Portal muncul
- Dashboard bisa diakses
- Data ter-load tanpa error

---

### ✅ Step 7.2: Flow Create Plan (jika punya permission)

**Persiapan:** Login sebagai user dengan permission `plan.create`

**Steps:**
1. Buka Dashboard
2. Klik tombol "Create Plan" atau "New Plan"
3. Isi form:
   - Depo ID
   - Effective Date
   - Sales Teams config
4. Klik "Submit" atau "Create"
5. **Expected:** Plan berhasil dibuat, muncul di list

**✅ Success Criteria:**
- Form muncul
- Bisa input data
- Submit berhasil
- Plan muncul di list

---

### ✅ Step 7.3: Flow View Plan Details

**Steps:**
1. Buka Dashboard
2. Klik salah satu plan dari list
3. **Expected:** Detail plan muncul
4. Cek Map View
5. Cek Matrix View

**✅ Success Criteria:**
- Detail plan muncul
- Map view menampilkan routes
- Matrix view menampilkan data
- Tidak ada error

---

## 8. TROUBLESHOOTING

### ❌ Problem: Backend tidak start

**Cek:**
1. Port 8000 sudah digunakan?
   ```powershell
   netstat -ano | findstr :8000
   ```
2. File `.env` ada dan valid?
3. Dependencies terinstall?
   ```powershell
   pip list | findstr fastapi
   ```
4. Cek logs: `logs/jks_api.log`

---

### ❌ Problem: Database connection failed

**Cek:**
1. File `.env` berisi credentials yang benar?
2. Supabase URL dan keys valid?
3. Koneksi internet aktif?
4. Test koneksi manual:
   ```powershell
   python -c "from app.core.database import get_supabase_client; client = get_supabase_client(); print('OK' if client else 'FAILED')"
   ```

---

### ❌ Problem: Login selalu gagal

**Cek:**
1. User ada di database?
2. Password benar?
3. User punya assignment aktif?
4. Cek Network tab di browser untuk error message
5. Cek logs: `logs/jks_api.log`

---

### ❌ Problem: 401 Unauthorized

**Cek:**
1. Token expired? (Token berlaku 8 jam)
2. Token format benar? (Harus: `Bearer <token>`)
3. Login ulang untuk dapat token baru

---

### ❌ Problem: 403 Forbidden

**Cek:**
1. User punya permission yang diperlukan?
2. Cek role dan permissions user di database
3. Endpoint memerlukan permission tertentu

---

## 📊 CHECKLIST TESTING LENGKAP

### Backend
- [ ] Server bisa start
- [ ] Health check endpoint berfungsi
- [ ] Swagger UI bisa diakses
- [ ] Database connection berhasil

### Authentication
- [ ] Login page muncul
- [ ] Login dengan email berhasil
- [ ] Login dengan login code berhasil
- [ ] Login error handling bekerja
- [ ] Token ter-generate dan tersimpan
- [ ] Get current user info berfungsi

### Frontend
- [ ] Login page tanpa error
- [ ] Portal page bisa diakses
- [ ] Dashboard bisa diakses
- [ ] HR Dashboard bisa diakses (jika punya permission)

### User Flows
- [ ] Login → Portal → Dashboard flow berhasil
- [ ] Create Plan flow berhasil (jika punya permission)
- [ ] View Plan Details flow berhasil

---

## 🎯 NEXT STEPS

Setelah semua test di atas berhasil:

1. **Test dengan data real** dari production (jika ada)
2. **Test performance** dengan data besar
3. **Test edge cases** (data kosong, data invalid, dll)
4. **Test dengan berbagai role** (ADMIN, MANAGER, SPV, SALESMAN)

---

## 📝 CATATAN TESTING

**Buat file untuk mencatat hasil testing:**

```markdown
# Hasil Testing - [Tanggal]

## Test yang Berhasil ✅
- Login dengan email
- Dashboard bisa diakses
- ...

## Test yang Gagal ❌
- Create Plan (error: ...)
- ...

## Issues Found
1. Issue 1: ...
2. Issue 2: ...
```

---

**Selamat Testing! 🎉**

Jika ada pertanyaan atau masalah, cek:
- Logs: `logs/jks_api.log`
- Console browser (F12)
- Network tab di browser

