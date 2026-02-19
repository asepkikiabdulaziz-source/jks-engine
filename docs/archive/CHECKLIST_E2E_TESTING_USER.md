# ✅ Checklist Cepat: End-to-End Testing (User Perspective)

## 🎯 Cara Menggunakan Checklist Ini

1. Print checklist ini atau buka di device lain
2. Centang (✅) setiap item yang sudah ditest dan **PASS**
3. Tandai (❌) setiap item yang **FAIL** dan catat di bagian "Issues Found"
4. Tandai (⏸️) setiap item yang **BLOCKED** (tidak bisa ditest karena dependency)

---

## 👤 User Journey 1: Login

### Login dengan Email
- [ ] Halaman login muncul
- [ ] Field email bisa diisi
- [ ] Field password bisa diisi
- [ ] Tombol Login bisa diklik
- [ ] Login berhasil → redirect ke portal
- [ ] Nama user muncul setelah login

### Login dengan Login Code
- [ ] Login dengan login code (contoh: R14) berhasil
- [ ] Redirect ke portal setelah login

### Error Cases
- [ ] Password salah → error message muncul
- [ ] Email/login code tidak ada → error message muncul
- [ ] Form kosong → warning muncul

---

## 👤 User Journey 2: Salesman Melihat Plan

- [ ] Dashboard Routing Engine bisa diakses
- [ ] List plans muncul (jika ada)
- [ ] Klik plan → detail plan muncul
- [ ] Map view menampilkan routes (jika ada)
- [ ] Matrix view menampilkan data (jika ada)
- [ ] Tidak ada error di console

---

## 👤 User Journey 3: Manager Membuat Plan

- [ ] Form create plan muncul
- [ ] Field Plan Name bisa diisi
- [ ] Dropdown Region terisi dan bisa dipilih
- [ ] Dropdown Depo terisi dan bisa dipilih
- [ ] Dropdown Strategy terisi dan bisa dipilih
- [ ] Field Working Days bisa diisi
- [ ] Submit form → loading indicator muncul
- [ ] Success message muncul setelah selesai
- [ ] Plan baru muncul di list

---

## 👤 User Journey 4: Admin Mengelola Slot & Employee

### Slots Management
- [ ] List slots muncul
- [ ] Create slot → form muncul
- [ ] Submit create slot → success message
- [ ] Slot baru muncul di list
- [ ] Edit slot → form terisi dengan data lama
- [ ] Submit edit → success message
- [ ] Delete slot → confirmation dialog muncul
- [ ] Konfirmasi delete → slot terhapus

### Employees Management
- [ ] List employees muncul
- [ ] Create employee → form muncul
- [ ] Submit create employee → success message
- [ ] Employee baru muncul di list
- [ ] Email duplikat → error message muncul
- [ ] Edit employee → form terisi dengan data lama
- [ ] Delete employee → confirmation dialog muncul

### Assignments Management
- [ ] List assignments muncul
- [ ] Create assignment → form muncul
- [ ] Dropdown employee terisi
- [ ] Dropdown slot terisi
- [ ] Date picker effective date bekerja
- [ ] Submit create assignment → success message
- [ ] Assignment baru muncul di list

---

## 👤 User Journey 5: Edit & Delete Plan

- [ ] Klik plan → detail muncul
- [ ] Klik Edit → form edit muncul
- [ ] Field terisi dengan data plan
- [ ] Ubah Plan Name → submit
- [ ] Success message muncul
- [ ] Nama plan di list berubah
- [ ] Klik Delete → confirmation dialog muncul
- [ ] Klik Cancel → dialog tertutup, plan masih ada
- [ ] Klik Confirm → success message, plan terhapus

---

## 👤 User Journey 6: Filter & Search

### Filter Plans
- [ ] Filter by Region → list ter-filter
- [ ] Filter by Date Range → list ter-filter
- [ ] Clear filter → semua plans muncul kembali

### Search Employees
- [ ] Search field muncul
- [ ] Ketik keyword → list ter-filter
- [ ] Hapus keyword → semua employees muncul kembali

---

## 👤 User Journey 7: Permission Testing

### Test sebagai ADMIN
- [ ] Bisa akses semua menu
- [ ] Bisa create/edit/delete plans
- [ ] Bisa create/edit/delete slots
- [ ] Bisa create/edit/delete employees
- [ ] Bisa switch region/depo (jika ada)

### Test sebagai MANAGER
- [ ] Bisa akses Routing Engine Dashboard
- [ ] Bisa create/edit plans (di scope sendiri)
- [ ] TIDAK bisa akses HR Dashboard (jika tidak diizinkan)
- [ ] TIDAK bisa switch ke region lain

### Test sebagai SPV
- [ ] Bisa view plans (di scope sendiri)
- [ ] TIDAK bisa create/edit/delete plans
- [ ] Bisa view assignments

### Test sebagai SALESMAN
- [ ] Bisa view plans assigned
- [ ] TIDAK bisa create/edit/delete plans
- [ ] TIDAK bisa akses HR Dashboard

---

## 🎨 UI/UX Testing

### Loading States
- [ ] Loading indicator muncul saat proses
- [ ] Loading tidak freeze/tidak selesai

### Error Messages
- [ ] Error message jelas dan informatif
- [ ] Error message muncul di tempat yang tepat

### Success Messages
- [ ] Success message muncul setelah action berhasil
- [ ] Success message jelas

### Confirmation Dialogs
- [ ] Confirmation dialog muncul untuk delete action
- [ ] Dialog memiliki tombol Cancel dan Confirm

### Form Validation
- [ ] Required fields tidak bisa submit jika kosong
- [ ] Format email divalidasi
- [ ] Format date divalidasi
- [ ] Number fields hanya menerima angka

---

## 🐛 Issues Found

**Issue #1:**
- Deskripsi: _________________________________________________
- Langkah Reproduksi: _______________________________________
- Expected: _________________________________________________
- Actual: ___________________________________________________
- Severity: [ ] Critical [ ] High [ ] Medium [ ] Low

**Issue #2:**
- Deskripsi: _________________________________________________
- Langkah Reproduksi: _______________________________________
- Expected: _________________________________________________
- Actual: ___________________________________________________
- Severity: [ ] Critical [ ] High [ ] Medium [ ] Low

**Issue #3:**
- Deskripsi: _________________________________________________
- Langkah Reproduksi: _______________________________________
- Expected: _________________________________________________
- Actual: ___________________________________________________
- Severity: [ ] Critical [ ] High [ ] Medium [ ] Low

---

## 📊 Summary

**Tanggal Testing:** _______________

**Tester:** _______________

**Environment:** [ ] Development [ ] Staging [ ] Production

**Total Test Cases:** ______

**Passed:** ______

**Failed:** ______

**Blocked:** ______

**Pass Rate:** ______%

---

## 📝 Notes

_______________________________________________________________________

_______________________________________________________________________

_______________________________________________________________________

---

**Referensi:**
- **PANDUAN_E2E_TESTING_USER_PERSPECTIVE.md** - Panduan lengkap dengan detail
- **PANDUAN_TEST_E2E_PRAKTIS.md** - Panduan praktis step-by-step

