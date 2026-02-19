# 🚀 QUICK START SETUP - JKS ENGINE

## ✅ Python Sudah Terinstall!

**Versi Python Anda:** Python 3.11.9 ✅ (Sangat baik! Lebih dari minimum requirement 3.9+)

---

## 📋 LANGKAH SELANJUTNYA

### Step 1: Keluar dari Python REPL

**Jika Anda masih di dalam Python shell (ada `>>>`):**
```
>>> exit()
```

**Atau tekan:** `Ctrl+Z` lalu Enter (Windows)

---

### Step 2: Cek Versi Python (di Terminal/PowerShell)

**Buka PowerShell baru** (bukan di dalam Python shell):

```powershell
# Cek versi Python
python --version
```

**Expected Output:**
```
Python 3.11.9
```

---

### Step 3: Install Dependencies

**Di PowerShell (bukan di Python shell):**

```powershell
# Pastikan Anda di folder project
cd D:\PROJECT\JKS-ENGINE\nabaticuan

# Install semua dependencies
pip install -r requirements.txt
```

**Tunggu sampai selesai.** Ini akan install semua package yang diperlukan.

---

### Step 4: Setup Environment File

**Pastikan file `.env` sudah ada:**

```powershell
# Cek apakah file .env ada
dir .env
```

**Jika tidak ada, buat file `.env` dengan isi:**
```
SUPABASE_URL=your_supabase_url
SUPABASE_ANON_KEY=your_anon_key
SUPABASE_SERVICE_ROLE_KEY=your_service_key
SECRET_KEY=your_secret_key_min_32_characters_long
```

---

### Step 5: Test Koneksi Database

```powershell
python -c "from app.core.supabase_singleton import get_supabase; supabase = get_supabase(); result = supabase.table('master_regions').select('region_id').limit(1).execute(); print('✅ Koneksi database berhasil!' if result.data else '❌ Koneksi database gagal')"
```

**Expected Output:**
```
✅ Koneksi database berhasil!
```

---

### Step 6: Start Backend Server

**Buka terminal baru** (biarkan terminal ini tetap running):

```powershell
python -m uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

**Expected Output:**
```
INFO:     Uvicorn running on http://0.0.0.0:8000 (Press CTRL+C to quit)
INFO:     Application startup complete.
```

---

### Step 7: Test Health Check

**Buka browser:**
- URL: `http://localhost:8000/api/health`

**Expected:** JSON response dengan status "healthy"

---

## 🎯 CATATAN PENTING

### ❌ Jangan jalankan command terminal di dalam Python REPL

**SALAH:**
```python
>>> python --version  # ❌ Ini akan error!
```

**BENAR:**
```powershell
PS> python --version  # ✅ Ini benar!
```

### ✅ Cara membedakan:

- **Python REPL:** Ada `>>>` di awal baris
- **Terminal/PowerShell:** Ada `PS>` atau `C:\>` di awal baris

---

## 🐛 TROUBLESHOOTING

### Problem: "python: command not found"

**Solusi:**
1. Pastikan Python sudah di PATH
2. Coba: `py --version` (Windows Python Launcher)
3. Atau: `python3 --version`

### Problem: "pip: command not found"

**Solusi:**
```powershell
python -m pip install -r requirements.txt
```

### Problem: Import error saat test koneksi

**Solusi:**
1. Pastikan semua dependencies terinstall: `pip install -r requirements.txt`
2. Pastikan file `.env` sudah benar
3. Cek koneksi internet

---

## ✅ CHECKLIST SETUP

- [ ] Python 3.11.9 terinstall ✅
- [ ] Keluar dari Python REPL
- [ ] Dependencies terinstall (`pip install -r requirements.txt`)
- [ ] File `.env` sudah ada dan valid
- [ ] Test koneksi database berhasil
- [ ] Backend server bisa start
- [ ] Health check endpoint berfungsi

---

## 📚 NEXT STEPS

Setelah setup selesai, lanjutkan dengan:
- **PANDUAN_TESTING_INTERAKTIF.md** - Untuk testing step by step
- **PANDUAN_TESTING_STEP_BY_STEP.md** - Untuk testing lengkap

---

**Selamat! Python Anda sudah siap digunakan! 🎉**

