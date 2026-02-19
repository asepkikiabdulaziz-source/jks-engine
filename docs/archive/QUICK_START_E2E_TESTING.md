# 🚀 Quick Start: End-to-End Testing

## Langkah Cepat untuk Memulai Testing

### 1. Persiapan (Sekali Saja)

```bash
# Install dependencies (termasuk requests untuk testing)
pip install -r requirements.txt

# Pastikan .env file sudah dikonfigurasi dengan benar
# (SUPABASE_URL, SUPABASE_ANON_KEY, SECRET_KEY, dll)
```

### 2. Jalankan Backend Server

```bash
# Terminal 1: Jalankan backend
python -m uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

### 3. Quick Test (Automated)

**Windows:**
```bash
# Test koneksi dasar (tanpa login)
quick_test.bat

# Test dengan login
quick_test.bat your_email@example.com yourpassword
```

**Linux/Mac:**
```bash
# Berikan permission execute
chmod +x quick_test.sh

# Test koneksi dasar (tanpa login)
./quick_test.sh

# Test dengan login
./quick_test.sh your_email@example.com yourpassword
```

**Atau langsung dengan Python:**
```bash
# Test koneksi dasar
python test_e2e_helper.py

# Test dengan login
python test_e2e_helper.py --user your_email@example.com --password yourpassword
```

### 4. Manual Testing

Ikuti panduan lengkap di **`PANDUAN_E2E_TESTING.md`** untuk:
- ✅ Testing semua endpoint API
- ✅ Testing frontend pages
- ✅ Testing user flows end-to-end
- ✅ Testing integrasi dan performance

### 5. Checklist Testing

Gunakan checklist di **`PANDUAN_E2E_TESTING.md`** section 7 untuk memastikan semua fitur sudah ditest.

---

## File yang Tersedia

1. **`PANDUAN_E2E_TESTING.md`** - Panduan lengkap step-by-step
2. **`test_e2e_helper.py`** - Script Python untuk automated testing
3. **`quick_test.sh`** - Script bash untuk quick test (Linux/Mac)
4. **`quick_test.bat`** - Script batch untuk quick test (Windows)

---

## Troubleshooting

### Backend tidak start
- Cek `.env` file sudah ada dan valid
- Cek port 8000 tidak digunakan aplikasi lain
- Cek logs di `logs/jks_api.log`

### Test helper error
- Pastikan `requests` sudah terinstall: `pip install requests`
- Pastikan backend server sudah running
- Cek koneksi database di `.env`

### Frontend tidak bisa connect
- Buka browser console (F12) untuk lihat error
- Cek CORS configuration di `app/core/config.py`
- Pastikan API_BASE_URL di frontend benar

---

**Selamat Testing! 🎉**

