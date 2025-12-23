# 📋 Panduan Test Login - Step by Step

## ✅ Prerequisites

1. ✅ Backend server sudah running di `http://127.0.0.1:8000`
2. ✅ View `view_auth_session` sudah dibuat di database
3. ✅ Data test user sudah ada di database:
   - `master_employee` dengan `email` dan `password_text`
   - `master_slots` dengan `slot_id` dan `job_title` (tidak NULL)
   - `master_assignment` aktif (link antara employee dan slot)

## 🚀 Langkah Test Login

### Step 1: Buka Login Page

1. Buka browser (Chrome/Firefox/Edge)
2. Buka URL: `http://localhost:8000/login.html`
3. Atau: `http://127.0.0.1:8000/login.html`

**Expected**: Form login muncul dengan 2 field:
- **Email atau Login Code** (input text)
- **Password** (input password)

---

### Step 2: Buka Developer Console

1. Tekan **F12** atau **Ctrl+Shift+I** (Windows/Linux) atau **Cmd+Option+I** (Mac)
2. Pilih tab **Console** (untuk melihat log dan error)
3. Pilih tab **Network** (untuk melihat request ke API)

**Tips**: Keep console open selama test untuk melihat error message jika ada.

---

### Step 3: Test Login dengan Email

1. **Input Email**: Masukkan email user yang ada di `master_employee.email`
   - Contoh: `admin@company.com` atau `user@company.com`
   
2. **Input Password**: Masukkan password yang ada di `master_employee.password_text`

3. **Klik tombol "Login"**

**Expected Results**:

✅ **SUCCESS**:
- Redirect ke `/portal.html` atau `/dashboard.html`
- Di console: `[AUTH] Login successful`, `[AUTH] Token stored`
- Di Network tab: POST `/api/auth/login` status `200 OK`

❌ **FAILED**:
- Error message muncul di form
- Di console: `[AUTH] Login failed: ...`
- Di Network tab: POST `/api/auth/login` status `401` atau `500`

**Common Errors**:

| Error | Kemungkinan Penyebab | Solusi |
|-------|---------------------|--------|
| `Email/Login code atau password salah` | Password salah atau user tidak ditemukan | Periksa `master_employee.password_text` |
| `Data user tidak lengkap: full_name tidak ditemukan` | `master_employee.full_name` NULL | Update data employee |
| `Data user tidak lengkap: role_level tidak ditemukan` | `master_slots.job_title` NULL | Update data slot dengan `job_title` |
| `User dengan login_code 'XXX' tidak ditemukan di view_auth_session` | View tidak return data untuk user ini | Periksa JOIN condition di view |

---

### Step 4: Test Login dengan Login Code

1. **Input Login Code**: Masukkan `slot_id` yang ada di `master_slots.slot_id`
   - Contoh: `R14`, `SPV-BDG-A`, `1000861-LUMAJANG`
   
2. **Input Password**: Masukkan password yang sama seperti sebelumnya

3. **Klik tombol "Login"**

**Expected Results**: Sama seperti Step 3 (SUCCESS atau FAILED)

---

### Step 5: Test Error Cases

#### 5.1. Test dengan Email/Login Code yang tidak ada

- Input: Email atau login code yang tidak ada di database
- Expected: Error `Email/Login code atau password salah`

#### 5.2. Test dengan Password yang salah

- Input: Email/login code benar, tapi password salah
- Expected: Error `Email/Login code atau password salah`

#### 5.3. Test dengan Form kosong

- Input: Kosongkan salah satu atau kedua field
- Expected: JavaScript validation error muncul (jangan submit form)

---

### Step 6: Verifikasi Data di Database

Jika login gagal, verifikasi data user di database:

```sql
-- Check user di view_auth_session
SELECT 
    email,
    login_code,
    full_name,
    job_title,
    role_level,
    region_id,
    branch_id,
    depo_id
FROM view_auth_session
WHERE email = 'your_email@company.com'
   OR login_code = 'YOUR_LOGIN_CODE';

-- Check master_employee
SELECT 
    nik,
    email,
    full_name,
    password_text IS NOT NULL as has_password
FROM master_employee
WHERE email = 'your_email@company.com';

-- Check master_assignment (harus aktif)
SELECT 
    nik,
    slot_id,
    is_active
FROM master_assignment
WHERE nik = 'YOUR_NIK';

-- Check master_slots (job_title tidak boleh NULL)
SELECT 
    slot_id,
    job_title,
    is_active,
    depo_id,
    region_id,
    branch_id
FROM master_slots
WHERE slot_id = 'YOUR_LOGIN_CODE';
```

---

## 🔍 Debugging Tips

### 1. Check Console Logs

Lihat console untuk melihat log dari frontend:
- `[AUTH] Login attempt: ...`
- `[AUTH] Login failed: ...`
- `[AUTH] Login successful`

### 2. Check Network Tab

Lihat Network tab untuk melihat response dari API:
- Request: `POST /api/auth/login`
- Response status: `200` (success), `401` (unauthorized), `500` (server error)
- Response body: Error message atau user data

### 3. Check Backend Logs

Lihat terminal/console tempat backend server running:
- Error stack trace
- Database query errors
- Validation errors

### 4. Verify View_auth_session

Pastikan view `view_auth_session` return data yang benar:

```sql
-- Test query view
SELECT * FROM view_auth_session LIMIT 5;

-- Check apakah user test ada di view
SELECT 
    email,
    login_code,
    full_name,
    job_title,
    role_level
FROM view_auth_session
WHERE email = 'your_test_email@company.com';
```

---

## ✅ Success Criteria

Login test berhasil jika:

1. ✅ User bisa login dengan email
2. ✅ User bisa login dengan login_code
3. ✅ After login, redirect ke portal/dashboard
4. ✅ Token disimpan di localStorage
5. ✅ User data tersimpan di localStorage
6. ✅ Tidak ada error di console
7. ✅ API return status `200 OK`

---

## 📝 Notes

- **Password**: Password disimpan di `master_employee.password_text`, bisa berupa:
  - Plain text (backward compatibility)
  - Bcrypt hash (format: `$2b$...`)
  
- **Job Title**: Harus tidak NULL di `master_slots.job_title`, karena ini digunakan sebagai `role_level`

- **Assignment**: Harus aktif (`is_active = TRUE`) agar user muncul di `view_auth_session`

- **View Dependency**: View `view_auth_session` bergantung pada:
  - `master_employee` (email, password_text, full_name, nik)
  - `master_assignment` (link employee ke slot, harus aktif)
  - `master_slots` (slot_id, job_title, region_id, branch_id, depo_id)

