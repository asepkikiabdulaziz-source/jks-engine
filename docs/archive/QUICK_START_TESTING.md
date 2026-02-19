# 🚀 Quick Start Testing - JKS Engine

## Langkah Cepat (5 Menit)

### 1. Persiapan
```bash
# Install dependencies (jika belum)
pip install -r requirements.txt

# Pastikan .env file sudah ada dan valid
# (SUPABASE_URL, SUPABASE_ANON_KEY, SECRET_KEY, dll)
```

### 2. Jalankan Backend
```bash
# Terminal 1: Start backend server
python -m uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

### 3. Test Koneksi Dasar
```bash
# Terminal 2: Test koneksi (Windows)
quick_test.bat

# Atau langsung dengan Python
python test_e2e_helper.py --url http://localhost:8000
```

**Expected:** ✅ Health check passed

### 4. Test Login
```bash
# Test dengan credentials
python test_e2e_helper.py --url http://localhost:8000 --user admin@company.com --password yourpassword

# Atau dengan quick_test.bat
quick_test.bat admin@company.com yourpassword
```

**Expected:** ✅ Login berhasil, token ter-generate

### 5. Test Manual di Browser
1. Buka: `http://localhost:8000/login.html`
2. Login dengan credentials
3. Akses dashboard: `http://localhost:8000/dashboard.html`

---

## 📚 Panduan Lengkap

Untuk panduan lengkap dan detail, lihat:
- **PANDUAN_TEST_E2E_PRAKTIS.md** - Panduan praktis step-by-step
- **PANDUAN_E2E_TESTING.md** - Panduan lengkap dengan detail teknis
- **TEST_LOGIN_STEP_BY_STEP.md** - Panduan khusus test login

---

## 🛠️ Tools yang Tersedia

1. **test_e2e_helper.py** - Script Python untuk automated testing
2. **quick_test.bat** - Script batch untuk quick test (Windows)
3. **quick_test.sh** - Script bash untuk quick test (Linux/Mac)

---

## ✅ Checklist Cepat

- [ ] Backend server running (`http://localhost:8000/api/health`)
- [ ] Health check passed
- [ ] Login berhasil
- [ ] Token ter-generate
- [ ] Dashboard bisa diakses
- [ ] Tidak ada error di console

---

**Selamat Testing! 🎉**

