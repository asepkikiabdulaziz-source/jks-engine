# 🎯 PANDUAN TESTING INTERAKTIF - JKS ENGINE

**Ikuti langkah-langkah ini satu per satu. Jangan skip!**

---

## 🚀 LANGKAH 1: PERSIAPAN (5 menit)

### ✅ Step 1.1: Cek File .env

**Buka PowerShell di folder project:**
```powershell
# Cek apakah file .env ada
dir .env
```

**✅ Jika file ada:** Lanjut ke Step 1.2  
**❌ Jika file tidak ada:** 
- Buat file `.env` dengan isi minimal:
```
SUPABASE_URL=your_url
SUPABASE_ANON_KEY=your_key
SUPABASE_SERVICE_ROLE_KEY=your_service_key
SECRET_KEY=your_secret_key_min_32_chars
```

---

### ✅ Step 1.2: Install Dependencies

```powershell
pip install -r requirements.txt
```

**Tunggu sampai selesai. Jika ada error, catat errornya.**

---

### ✅ Step 1.3: Test Koneksi Database

```powershell
python -c "from app.core.supabase_singleton import get_supabase; supabase = get_supabase(); result = supabase.table('master_regions').select('region_id').limit(1).execute(); print('✅ OK' if result.data else '❌ GAGAL')"
```

**✅ Jika muncul "✅ OK":** Database terhubung, lanjut ke Langkah 2  
**❌ Jika muncul "❌ GAGAL":** 
- Cek file `.env` sudah benar
- Cek koneksi internet
- Hubungi tim developer

---

## 🖥️ LANGKAH 2: START BACKEND SERVER (2 menit)

### ✅ Step 2.1: Buka Terminal Baru

**Buka PowerShell/CMD baru** (biarkan terminal ini tetap running)

---

### ✅ Step 2.2: Jalankan Server

```powershell
py -m uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

**✅ Expected Output:**
```
INFO:     Uvicorn running on http://0.0.0.0:8000
INFO:     Application startup complete.
```

**❌ Jika Error:**
- Port 8000 sudah digunakan? Cek dengan: `netstat -ano | findstr :8000`
- File `.env` sudah benar?
- Dependencies terinstall? Cek: `pip list | findstr fastapi`

**💡 TIP:** Biarkan terminal ini tetap terbuka. Server harus running terus.

---

## 🧪 LANGKAH 3: TEST DASAR (3 menit)

### ✅ Step 3.1: Test Health Check

**Buka browser:**
- URL: `http://localhost:8000/api/health`

**✅ Expected:** Muncul JSON seperti ini:
```json
{
  "status": "healthy",
  "version": "2.5",
  "project": "jks_engine"
}
```

**❌ Jika Error:** 
- Server belum running? Kembali ke Langkah 2
- Cek terminal server untuk error message

---

### ✅ Step 3.2: Test dengan Script Helper

**Buka terminal baru** (terminal ketiga):

```powershell
# Test health check saja
python test_helper.py

# Atau test dengan login (ganti dengan credentials Anda)
python test_helper.py your_email@example.com yourpassword
```

**✅ Expected Output:**
```
✅ Health check passed: healthy
✅ Login successful!
✅ Get current user successful!
```

**❌ Jika Error:** Catat error message dan lanjut ke troubleshooting

---

## 🌐 LANGKAH 4: TEST FRONTEND (5 menit)

### ✅ Step 4.1: Test Login Page

**Buka browser:**
- URL: `http://localhost:8000/login.html`

**Checklist:**
- [ ] Halaman muncul tanpa error
- [ ] Ada 2 field: "Email/Login Code" dan "Password"
- [ ] Ada tombol "Login"
- [ ] Buka Developer Tools (F12) → Console, tidak ada error merah

**✅ Jika semua checklist tercentang:** Lanjut ke Step 4.2  
**❌ Jika ada error:** Catat error di console

---

### ✅ Step 4.2: Test Login

**Persiapan:** Siapkan credentials user yang valid

**Steps:**
1. Input email atau login code di field pertama
2. Input password di field kedua
3. Klik tombol "Login"
4. Buka Developer Tools (F12) → tab **Network**

**✅ Expected:**
- Network tab: POST `/api/auth/login` status `200`
- Redirect ke portal atau dashboard
- Tidak ada error di console

**❌ Jika Error:**
- Cek Network tab untuk error message
- Cek Console tab untuk JavaScript errors
- Cek credentials user valid

---

### ✅ Step 4.3: Test Portal

**Setelah login berhasil:**
- URL biasanya: `http://localhost:8000/portal.html`

**Checklist:**
- [ ] Portal page muncul
- [ ] Nama user terlihat
- [ ] Menu navigasi muncul
- [ ] Tidak ada error di console

---

### ✅ Step 4.4: Test Dashboard

**Klik menu "Routing Engine" atau "Dashboard":**
- URL: `http://localhost:8000/dashboard.html`

**Checklist:**
- [ ] Dashboard muncul
- [ ] List plans terlihat (jika ada)
- [ ] Tidak ada error di console

---

## 📊 LANGKAH 5: TEST API ENDPOINTS (5 menit)

### ✅ Step 5.1: Buka Swagger UI

**Buka browser:**
- URL: `http://localhost:8000/docs`

**✅ Expected:** 
- Halaman Swagger UI muncul
- Semua endpoint terlihat di sidebar

---

### ✅ Step 5.2: Test Login Endpoint

**Di Swagger UI:**
1. Cari endpoint: `POST /api/auth/login`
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

**❌ Jika Error:**
- Cek error message di response
- Cek credentials valid

---

### ✅ Step 5.3: Test Get Current User

**Di Swagger UI:**
1. Cari endpoint: `GET /api/auth/me`
2. Klik "Try it out"
3. Klik "Authorize" (lock icon di atas)
4. Input: `Bearer <your_token>` (token dari login sebelumnya)
5. Klik "Execute"

**✅ Expected:**
- Response 200 OK
- Response body berisi user info

---

## 🎯 LANGKAH 6: TEST USER FLOWS (10 menit)

### ✅ Flow 1: Login → Portal → Dashboard

**Steps:**
1. Buka `http://localhost:8000/login.html`
2. Login dengan credentials valid
3. **Expected:** Redirect ke portal
4. Klik menu "Routing Engine" atau "Dashboard"
5. **Expected:** Dashboard muncul

**✅ Success:** Semua step berhasil tanpa error

---

### ✅ Flow 2: View Plan Details (jika ada plan)

**Steps:**
1. Buka Dashboard
2. Klik salah satu plan dari list
3. **Expected:** Detail plan muncul
4. Cek Map View
5. Cek Matrix View

**✅ Success:** Detail plan muncul, map dan matrix view berfungsi

---

## 🐛 TROUBLESHOOTING

### ❌ Problem: Server tidak start

**Solusi:**
1. Cek port 8000: `netstat -ano | findstr :8000`
2. Jika port digunakan, kill process atau ganti port
3. Cek file `.env` sudah benar
4. Cek logs: `logs/jks_api.log`

---

### ❌ Problem: Database connection failed

**Solusi:**
1. Cek file `.env` berisi credentials yang benar
2. Test koneksi manual:
   ```powershell
   python -c "from app.core.database import get_supabase_client; client = get_supabase_client(); print('OK' if client else 'FAILED')"
   ```
3. Cek koneksi internet

---

### ❌ Problem: Login selalu gagal

**Solusi:**
1. Cek user ada di database
2. Cek password benar
3. Cek user punya assignment aktif
4. Cek Network tab untuk error message
5. Cek logs: `logs/jks_api.log`

---

### ❌ Problem: 401 Unauthorized

**Solusi:**
1. Token expired? (Token berlaku 8 jam)
2. Login ulang untuk dapat token baru
3. Cek format token: `Bearer <token>`

---

### ❌ Problem: 403 Forbidden

**Solusi:**
1. User punya permission yang diperlukan?
2. Cek role dan permissions user di database

---

## ✅ CHECKLIST FINAL

Setelah semua testing, pastikan:

- [ ] Backend server bisa start
- [ ] Health check endpoint berfungsi
- [ ] Login page muncul tanpa error
- [ ] Login berhasil (dengan email dan login code)
- [ ] Portal page bisa diakses
- [ ] Dashboard bisa diakses
- [ ] API endpoints bisa diakses via Swagger
- [ ] Tidak ada error di console browser
- [ ] Tidak ada error di logs (`logs/jks_api.log`)

---

## 📝 CATATAN TESTING

**Buat file untuk mencatat hasil:**

```markdown
# Hasil Testing - [Tanggal]

## ✅ Test yang Berhasil
- Login dengan email
- Dashboard bisa diakses
- ...

## ❌ Test yang Gagal
- Create Plan (error: ...)
- ...

## 🐛 Issues Found
1. Issue 1: ...
2. Issue 2: ...
```

---

## 🎉 SELESAI!

**Jika semua test berhasil, sistem Anda sudah siap digunakan!**

**Next Steps:**
1. Test dengan data real dari production
2. Test performance dengan data besar
3. Test edge cases
4. Test dengan berbagai role user

---

**Butuh bantuan?** Cek:
- Logs: `logs/jks_api.log`
- Console browser (F12)
- Network tab di browser
- Dokumentasi lengkap: `PANDUAN_TESTING_STEP_BY_STEP.md`

