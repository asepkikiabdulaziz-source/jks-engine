# 🧪 Panduan End-to-End Testing: Sudut Pandang User

## 📖 Tentang Panduan Ini

Panduan ini dirancang untuk **tester non-teknis** atau **stakeholder** yang ingin melakukan testing aplikasi JKS Engine dari **sudut pandang pengguna akhir**. Fokus pada **apa yang user lihat dan lakukan**, bukan detail teknis.

---

## 🎯 Prinsip Testing dari Sudut Pandang User

1. **Think Like a User**: Bayangkan Anda adalah user yang akan menggunakan aplikasi ini setiap hari
2. **Test Real Scenarios**: Test skenario yang benar-benar terjadi di dunia nyata
3. **Check What You See**: Fokus pada apa yang muncul di layar, bukan kode di belakang layar
4. **Report What's Wrong**: Catat jika ada yang tidak sesuai ekspektasi

---

## 🚀 Persiapan Awal (Sekali Saja)

### 1. Pastikan Aplikasi Sudah Berjalan

**Cara Cek:**
- Buka browser (Chrome/Edge/Firefox)
- Ketik di address bar: `http://localhost:8000`
- Jika muncul halaman atau tidak error, berarti aplikasi sudah berjalan ✅

**Jika Error:**
- Hubungi tim developer untuk memastikan backend server sudah running
- Atau cek file `QUICK_START_E2E_TESTING.md` untuk panduan setup

### 2. Siapkan Data Test

**Yang Diperlukan:**
- Email atau Login Code user yang valid
- Password user tersebut
- Informasi role user (ADMIN, MANAGER, SPV, atau SALESMAN)

**Catatan:** Minta data test dari tim developer atau database administrator.

---

## 👤 User Journey 1: Login sebagai Salesman

### 🎬 Skenario
Anda adalah seorang **Salesman** yang ingin login ke aplikasi untuk melihat rencana kunjungan hari ini.

### ✅ Checklist Testing

#### Step 1: Buka Halaman Login
- [ ] Buka browser
- [ ] Ketik: `http://localhost:8000/login.html`
- [ ] Tekan Enter
- [ ] **Yang Harus Terlihat:**
  - Halaman login muncul
  - Ada 2 field input: "Email/Login Code" dan "Password"
  - Ada checkbox "Remember Me"
  - Ada tombol "Login"

#### Step 2: Input Credentials
- [ ] Klik field "Email/Login Code"
- [ ] Ketik email atau login code (contoh: `R14` atau `salesman@company.com`)
- [ ] Klik field "Password"
- [ ] Ketik password
- [ ] **Yang Harus Terlihat:**
  - Text yang diketik muncul di field (kecuali password yang tersembunyi dengan dots)
  - Tidak ada error message

#### Step 3: Klik Tombol Login
- [ ] Klik tombol "Login"
- [ ] **Yang Harus Terlihat:**
  - Loading indicator muncul (spinner atau progress bar)
  - Setelah beberapa detik, halaman berubah ke halaman portal/dashboard
  - Tidak ada error message

#### Step 4: Verifikasi Login Berhasil
- [ ] **Yang Harus Terlihat:**
  - Nama user muncul di pojok kanan atas
  - Role "SALESMAN" terlihat (jika ada)
  - Menu navigasi muncul sesuai role
  - Tidak ada pesan error

#### Step 5: Test Error Cases
**Test dengan password salah:**
- [ ] Input email/login code yang benar
- [ ] Input password yang **salah**
- [ ] Klik "Login"
- [ ] **Yang Harus Terlihat:**
  - Error message muncul: "Email/Login code atau password salah"
  - Tidak redirect ke halaman lain
  - Field password bisa diisi ulang

**Test dengan form kosong:**
- [ ] Kosongkan semua field
- [ ] Klik "Login"
- [ ] **Yang Harus Terlihat:**
  - Warning message muncul (bisa di browser atau aplikasi)
  - Tidak bisa submit form

---

## 👤 User Journey 2: Salesman Melihat Rencana Kunjungan

### 🎬 Skenario
Setelah login, sebagai **Salesman**, Anda ingin melihat rencana kunjungan (plan) yang sudah dibuat untuk Anda.

### ✅ Checklist Testing

#### Step 1: Akses Dashboard Routing Engine
- [ ] Setelah login, cari menu "Routing Engine" atau "Dashboard"
- [ ] Klik menu tersebut
- [ ] **Yang Harus Terlihat:**
  - Halaman dashboard muncul
  - Tidak ada error message
  - Loading indicator muncul sebentar (jika ada data yang di-load)

#### Step 2: Lihat List Plans
- [ ] **Yang Harus Terlihat:**
  - List rencana kunjungan muncul (jika ada)
  - Setiap plan menampilkan:
    - Nama plan
    - Tanggal
    - Region/Depo
    - Status (jika ada)
  - Jika tidak ada plan, muncul pesan "Tidak ada data" atau sejenisnya

#### Step 3: Pilih Plan untuk Dilihat Detail
- [ ] Klik salah satu plan dari list
- [ ] **Yang Harus Terlihat:**
  - Detail plan muncul
  - Informasi lengkap plan terlihat:
    - Nama plan
    - Tanggal efektif
    - Daftar toko yang harus dikunjungi
    - Rute perjalanan (jika ada)
  - Map menampilkan lokasi toko (jika ada fitur map)

#### Step 4: Lihat Map View (jika ada)
- [ ] Cari tombol atau tab "Map View" atau "Peta"
- [ ] Klik tombol tersebut
- [ ] **Yang Harus Terlihat:**
  - Peta muncul
  - Markers/pin muncul untuk setiap toko
  - Route/garis muncul untuk rute perjalanan
  - Bisa zoom in/out
  - Klik marker → info popup muncul

#### Step 5: Lihat Matrix View (jika ada)
- [ ] Cari tombol atau tab "Matrix View" atau "Tabel"
- [ ] Klik tombol tersebut
- [ ] **Yang Harus Terlihat:**
  - Tabel muncul dengan data plan
  - Kolom-kolom terlihat jelas (Toko, Tanggal, Salesman, dll)
  - Bisa scroll jika data banyak

---

## 👤 User Journey 3: Manager Membuat Plan Baru

### 🎬 Skenario
Anda adalah seorang **Manager** yang ingin membuat rencana kunjungan baru untuk tim sales di region Anda.

### ✅ Checklist Testing

#### Step 1: Login sebagai Manager
- [ ] Login dengan credentials Manager
- [ ] **Yang Harus Terlihat:**
  - Login berhasil
  - Role "MANAGER" terlihat (jika ada)
  - Menu yang sesuai role Manager muncul

#### Step 2: Akses Dashboard Routing Engine
- [ ] Klik menu "Routing Engine" atau "Dashboard"
- [ ] **Yang Harus Terlihat:**
  - Dashboard muncul
  - Ada tombol "Create New Plan" atau "Buat Plan Baru"

#### Step 3: Buka Form Create Plan
- [ ] Klik tombol "Create New Plan"
- [ ] **Yang Harus Terlihat:**
  - Form create plan muncul (bisa popup atau halaman baru)
  - Field-field form terlihat:
    - Plan Name (Nama Plan)
    - Region (dropdown)
    - Branch (dropdown, jika ada)
    - Depo (dropdown)
    - Strategy (dropdown)
    - Working Days (input number)

#### Step 4: Isi Form Create Plan
- [ ] Isi "Plan Name": contoh "Plan Test Januari 2025"
- [ ] Pilih "Region" dari dropdown (contoh: JAKARTA)
- [ ] Pilih "Depo" dari dropdown (setelah pilih region)
- [ ] Pilih "Strategy" dari dropdown (contoh: NATURAL)
- [ ] Isi "Working Days": contoh `5`
- [ ] **Yang Harus Terlihat:**
  - Semua field bisa diisi
  - Dropdown terisi dengan pilihan yang benar
  - Tidak ada error saat mengisi

#### Step 5: Submit Form
- [ ] Klik tombol "Create Plan" atau "Submit"
- [ ] **Yang Harus Terlihat:**
  - Loading indicator muncul (progress bar atau spinner)
  - Pesan "Creating plan..." atau sejenisnya
  - Setelah beberapa detik (bisa 10-30 detik), muncul:
    - Success message: "Plan berhasil dibuat" atau sejenisnya
    - Plan baru muncul di list plans
  - Tidak ada error message

#### Step 6: Verifikasi Plan Terbuat
- [ ] Cek list plans
- [ ] **Yang Harus Terlihat:**
  - Plan baru muncul di list
  - Nama plan sesuai yang diinput
  - Status plan terlihat (misal: "Active" atau "Draft")
  - Bisa klik plan untuk lihat detail

---

## 👤 User Journey 4: Admin Mengelola Slot dan Employee

### 🎬 Skenario
Anda adalah seorang **Admin** yang ingin mengelola slot (posisi) dan employee (karyawan) di sistem.

### ✅ Checklist Testing

#### Step 1: Login sebagai Admin
- [ ] Login dengan credentials Admin
- [ ] **Yang Harus Terlihat:**
  - Login berhasil
  - Role "ADMIN" atau "ADMIN_HQ" terlihat
  - Menu lengkap muncul (termasuk HR Dashboard)

#### Step 2: Akses HR Dashboard
- [ ] Cari menu "HR Dashboard" atau "Employee Management"
- [ ] Klik menu tersebut
- [ ] **Yang Harus Terlihat:**
  - HR Dashboard muncul
  - Ada beberapa tab atau menu:
    - Slots Management
    - Employees Management
    - Assignments Management
    - Position History

#### Step 3: Create Slot Baru
**Akses Slots Management:**
- [ ] Klik tab "Slots Management"
- [ ] **Yang Harus Terlihat:**
  - List slots muncul
  - Ada tombol "Create New Slot" atau "Tambah Slot"

**Isi Form Create Slot:**
- [ ] Klik "Create New Slot"
- [ ] **Yang Harus Terlihat:**
  - Form create slot muncul
  - Field-field terlihat:
    - Slot Name
    - Region (dropdown)
    - Branch (dropdown)
    - Depo (dropdown)
    - Role Type (dropdown: SALESMAN, SPV, dll)

**Submit Form:**
- [ ] Isi semua field yang required
- [ ] Klik "Submit" atau "Create"
- [ ] **Yang Harus Terlihat:**
  - Success message muncul
  - Slot baru muncul di list
  - Tidak ada error

#### Step 4: Create Employee Baru
**Akses Employees Management:**
- [ ] Klik tab "Employees Management"
- [ ] **Yang Harus Terlihat:**
  - List employees muncul
  - Ada tombol "Create New Employee"

**Isi Form Create Employee:**
- [ ] Klik "Create New Employee"
- [ ] **Yang Harus Terlihat:**
  - Form create employee muncul
  - Field-field terlihat:
    - NIK
    - Email
    - Full Name
    - Phone (jika ada)
    - dll

**Submit Form:**
- [ ] Isi semua field yang required
- [ ] Klik "Submit"
- [ ] **Yang Harus Terlihat:**
  - Success message muncul
  - Employee baru muncul di list
  - Jika email duplikat, muncul error message yang jelas

#### Step 5: Assign Employee ke Slot
**Akses Assignments Management:**
- [ ] Klik tab "Assignments Management"
- [ ] **Yang Harus Terlihat:**
  - List assignments muncul
  - Ada tombol "Create New Assignment"

**Isi Form Create Assignment:**
- [ ] Klik "Create New Assignment"
- [ ] **Yang Harus Terlihat:**
  - Form create assignment muncul
  - Field-field terlihat:
    - Employee (dropdown)
    - Slot (dropdown)
    - Effective Date (date picker)
    - End Date (date picker, optional)

**Submit Form:**
- [ ] Pilih employee dari dropdown
- [ ] Pilih slot dari dropdown
- [ ] Pilih effective date (tanggal mulai)
- [ ] Klik "Submit"
- [ ] **Yang Harus Terlihat:**
  - Success message muncul
  - Assignment baru muncul di list
  - Assignment link ke employee dan slot dengan benar

---

## 👤 User Journey 5: Edit dan Delete Plan

### 🎬 Skenario
Sebagai **Manager**, Anda ingin mengedit nama plan yang sudah dibuat, atau menghapus plan yang tidak diperlukan lagi.

### ✅ Checklist Testing

#### Step 1: Edit Plan
**Buka Plan untuk Edit:**
- [ ] Login sebagai Manager
- [ ] Akses Dashboard Routing Engine
- [ ] Pilih plan dari list
- [ ] Klik plan untuk lihat detail
- [ ] **Yang Harus Terlihat:**
  - Detail plan muncul
  - Ada tombol "Edit" atau icon edit

**Edit Plan:**
- [ ] Klik tombol "Edit"
- [ ] **Yang Harus Terlihat:**
  - Form edit muncul
  - Field-field terisi dengan data plan yang ada
  - Bisa edit field yang diizinkan (misal: Plan Name)

**Submit Edit:**
- [ ] Ubah "Plan Name" (contoh: dari "Plan A" menjadi "Plan A - Updated")
- [ ] Klik "Save" atau "Update"
- [ ] **Yang Harus Terlihat:**
  - Success message: "Plan berhasil diupdate"
  - Nama plan di list berubah sesuai edit
  - Tidak ada error

#### Step 2: Delete Plan
**Hapus Plan:**
- [ ] Pilih plan yang ingin dihapus
- [ ] Klik tombol "Delete" atau icon delete
- [ ] **Yang Harus Terlihat:**
  - Confirmation dialog muncul: "Apakah Anda yakin ingin menghapus plan ini?"
  - Ada tombol "Cancel" dan "Delete" atau "Confirm"

**Konfirmasi Delete:**
- [ ] Klik "Delete" atau "Confirm" di confirmation dialog
- [ ] **Yang Harus Terlihat:**
  - Success message: "Plan berhasil dihapus"
  - Plan hilang dari list
  - Tidak ada error

**Cancel Delete:**
- [ ] Klik "Cancel" di confirmation dialog
- [ ] **Yang Harus Terlihat:**
  - Dialog tertutup
  - Plan masih ada di list
  - Tidak ada perubahan

---

## 👤 User Journey 6: Filter dan Search

### 🎬 Skenario
Sebagai user, Anda ingin mencari atau memfilter data (plans, employees, slots) berdasarkan kriteria tertentu.

### ✅ Checklist Testing

#### Step 1: Filter Plans by Region
- [ ] Akses Dashboard Routing Engine
- [ ] Cari dropdown "Filter by Region" atau sejenisnya
- [ ] **Yang Harus Terlihat:**
  - Dropdown filter muncul
  - List region terlihat di dropdown

**Test Filter:**
- [ ] Pilih region dari dropdown (contoh: JAKARTA)
- [ ] **Yang Harus Terlihat:**
  - List plans ter-filter, hanya menampilkan plans dari region yang dipilih
  - Loading indicator muncul sebentar saat filter
  - Tidak ada error

**Test Clear Filter:**
- [ ] Pilih "All" atau "Semua" di dropdown filter
- [ ] **Yang Harus Terlihat:**
  - Semua plans muncul kembali
  - Filter ter-reset

#### Step 2: Filter Plans by Date Range
- [ ] Cari field "Date From" dan "Date To" atau "Date Range"
- [ ] **Yang Harus Terlihat:**
  - Date picker muncul saat klik field

**Test Filter:**
- [ ] Pilih tanggal mulai (Date From)
- [ ] Pilih tanggal akhir (Date To)
- [ ] Klik "Apply" atau filter otomatis
- [ ] **Yang Harus Terlihat:**
  - List plans ter-filter sesuai date range
  - Hanya plans dalam range tanggal yang dipilih yang muncul

#### Step 3: Search Employees
- [ ] Akses HR Dashboard → Employees Management
- [ ] Cari field "Search" atau icon search
- [ ] **Yang Harus Terlihat:**
  - Search field muncul

**Test Search:**
- [ ] Ketik nama employee atau NIK di search field
- [ ] **Yang Harus Terlihat:**
  - List employees ter-filter sesuai keyword
  - Hasil search muncul real-time atau setelah tekan Enter
  - Jika tidak ada hasil, muncul "Tidak ada data"

**Test Clear Search:**
- [ ] Hapus text di search field
- [ ] **Yang Harus Terlihat:**
  - Semua employees muncul kembali
  - Search ter-reset

---

## 👤 User Journey 7: Permission Testing (Multi-User)

### 🎬 Skenario
Test apakah setiap role user hanya bisa mengakses fitur yang sesuai dengan permission mereka.

### ✅ Checklist Testing

#### Test sebagai ADMIN
- [ ] Login sebagai ADMIN
- [ ] **Yang Harus Terlihat:**
  - [ ] Bisa akses semua menu (Routing Engine, HR Dashboard, User Management)
  - [ ] Bisa create/edit/delete plans
  - [ ] Bisa create/edit/delete slots
  - [ ] Bisa create/edit/delete employees
  - [ ] Bisa create/edit/delete assignments
  - [ ] Bisa switch region/branch/depo (jika ada dropdown switch)

#### Test sebagai MANAGER
- [ ] Login sebagai MANAGER
- [ ] **Yang Harus Terlihat:**
  - [ ] Bisa akses Routing Engine Dashboard
  - [ ] Bisa create/edit plans (di region sendiri)
  - [ ] **TIDAK** bisa akses HR Dashboard (jika tidak diizinkan)
  - [ ] **TIDAK** bisa switch ke region lain (jika ada dropdown switch)
  - [ ] Filter region/branch/depo terbatas pada scope sendiri

#### Test sebagai SPV
- [ ] Login sebagai SPV
- [ ] **Yang Harus Terlihat:**
  - [ ] Bisa akses Routing Engine Dashboard
  - [ ] Bisa **view** plans (di scope sendiri)
  - [ ] **TIDAK** bisa create/edit/delete plans (jika tidak diizinkan)
  - [ ] Bisa view assignments
  - [ ] Filter terbatas pada scope sendiri

#### Test sebagai SALESMAN
- [ ] Login sebagai SALESMAN
- [ ] **Yang Harus Terlihat:**
  - [ ] Bisa akses Dashboard (untuk lihat plans assigned)
  - [ ] Hanya bisa **view** plans yang assigned ke dia
  - [ ] **TIDAK** bisa create/edit/delete plans
  - [ ] **TIDAK** bisa akses HR Dashboard
  - [ ] **TIDAK** bisa akses User Management

---

## 🐛 Troubleshooting untuk User

### Masalah: Tidak Bisa Login

**Yang Harus Dicek:**
1. Pastikan email/login code dan password benar
2. Pastikan aplikasi sudah berjalan (cek `http://localhost:8000`)
3. Cek apakah ada error message yang muncul
4. Cek browser console (tekan F12 → tab Console) untuk error

**Jika Masih Error:**
- Hubungi tim developer dengan informasi:
  - Email/login code yang digunakan
  - Error message yang muncul
  - Screenshot error (jika ada)

### Masalah: Halaman Tidak Load atau Blank

**Yang Harus Dicek:**
1. Refresh halaman (tekan F5)
2. Cek koneksi internet
3. Cek browser console (F12 → Console) untuk error
4. Coba browser lain (Chrome, Edge, Firefox)

**Jika Masih Error:**
- Hubungi tim developer dengan:
  - URL halaman yang error
  - Screenshot halaman blank
  - Error di console (jika ada)

### Masalah: Data Tidak Muncul

**Yang Harus Dicek:**
1. Pastikan ada data di database (tanya database admin)
2. Cek filter yang aktif (mungkin ter-filter sehingga tidak ada data)
3. Cek apakah user memiliki permission untuk melihat data tersebut
4. Refresh halaman

**Jika Masih Error:**
- Hubungi tim developer dengan:
  - Data apa yang tidak muncul
  - Filter apa yang digunakan
  - Role user yang digunakan

### Masalah: Form Tidak Bisa Submit

**Yang Harus Dicek:**
1. Pastikan semua field required sudah diisi
2. Cek apakah ada error message di form
3. Cek browser console (F12 → Console) untuk error
4. Coba submit lagi setelah beberapa detik

**Jika Masih Error:**
- Hubungi tim developer dengan:
  - Form apa yang tidak bisa submit
  - Data apa yang diinput
  - Error message yang muncul (jika ada)

---

## ✅ Checklist Final Testing

### Pre-Deployment Checklist (untuk Tester)

#### Authentication & Access
- [ ] Login dengan email berhasil
- [ ] Login dengan login code berhasil
- [ ] Login dengan password salah → error message muncul
- [ ] Login dengan user tidak ada → error message muncul
- [ ] Logout berfungsi
- [ ] Remember Me berfungsi (jika ada)

#### User Interface
- [ ] Semua halaman load tanpa error
- [ ] Menu navigasi muncul sesuai role
- [ ] Form validation bekerja (required fields, format email, dll)
- [ ] Loading indicator muncul saat proses
- [ ] Success message muncul setelah action berhasil
- [ ] Error message jelas dan informatif
- [ ] Confirmation dialog muncul untuk delete action

#### Functionality - Routing Engine
- [ ] Create plan berhasil
- [ ] View plan detail berhasil
- [ ] Edit plan berhasil
- [ ] Delete plan berhasil (dengan confirmation)
- [ ] Filter plans by region bekerja
- [ ] Filter plans by date range bekerja
- [ ] Map view menampilkan routes (jika ada)
- [ ] Matrix view menampilkan data (jika ada)

#### Functionality - HR Dashboard
- [ ] Create slot berhasil
- [ ] Edit slot berhasil
- [ ] Delete slot berhasil
- [ ] Create employee berhasil
- [ ] Edit employee berhasil
- [ ] Delete employee berhasil
- [ ] Create assignment berhasil
- [ ] Edit assignment berhasil
- [ ] Delete assignment berhasil
- [ ] Search employees bekerja
- [ ] Filter assignments bekerja

#### Permissions & Security
- [ ] ADMIN bisa akses semua fitur
- [ ] MANAGER hanya bisa akses di scope sendiri
- [ ] SPV hanya bisa view (tidak bisa create/edit/delete)
- [ ] SALESMAN hanya bisa view plans assigned
- [ ] User tidak bisa akses fitur yang tidak diizinkan

#### Performance
- [ ] Halaman load dalam waktu wajar (< 3 detik)
- [ ] Create plan selesai dalam waktu wajar (< 30 detik untuk 2000 stores)
- [ ] Filter/search responsif (tidak lag)
- [ ] Map render dengan baik (tidak freeze)

---

## 📝 Template Laporan Testing

**Tanggal Testing:** _______________

**Tester:** _______________

**Environment:** Development / Staging / Production

**User Role yang Ditest:** ADMIN / MANAGER / SPV / SALESMAN

### Hasil Testing

**Total Test Cases:** ______

**Passed:** ______

**Failed:** ______

**Blocked:** ______

### Issues Found

**Issue #1:**
- **Deskripsi:** (Jelaskan masalah yang ditemukan)
- **Langkah Reproduksi:** (Step-by-step cara membuat masalah muncul)
- **Expected:** (Apa yang seharusnya terjadi)
- **Actual:** (Apa yang benar-benar terjadi)
- **Screenshot:** (Jika ada)
- **Severity:** Critical / High / Medium / Low

**Issue #2:**
- ...

### Notes

- (Catatan tambahan, saran, atau feedback)

---

## 🎓 Tips untuk Tester

1. **Test dengan Data Real**: Gunakan data yang mirip dengan data production
2. **Test Edge Cases**: Test dengan data kosong, data sangat panjang, karakter khusus
3. **Test di Browser Berbeda**: Chrome, Edge, Firefox (jika memungkinkan)
4. **Test di Ukuran Layar Berbeda**: Desktop, tablet, mobile (jika responsive)
5. **Catat Semua yang Tidak Sesuai**: Jangan anggap remeh, catat semua yang tidak sesuai ekspektasi
6. **Screenshot Error**: Ambil screenshot saat menemukan error
7. **Test dengan User Berbeda**: Test dengan berbagai role untuk memastikan permission bekerja

---

## 📚 Referensi

- **PANDUAN_E2E_TESTING.md** - Panduan lengkap dengan detail teknis
- **PANDUAN_TEST_E2E_PRAKTIS.md** - Panduan praktis step-by-step
- **QUICK_START_E2E_TESTING.md** - Quick start guide

---

**Selamat Testing! 🚀**

*Panduan ini dibuat untuk memudahkan testing dari sudut pandang user. Jika ada pertanyaan atau saran perbaikan, silakan hubungi tim developer.*

