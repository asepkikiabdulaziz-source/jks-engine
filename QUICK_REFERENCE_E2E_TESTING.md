# ⚡ Quick Reference: E2E Testing (User Perspective)

## 🚀 Quick Start

1. **Pastikan aplikasi berjalan:** Buka `http://localhost:8000`
2. **Login:** Gunakan credentials yang valid
3. **Test sesuai role:** Ikuti user journey sesuai role Anda

---

## 📋 User Journeys (Ringkas)

### 👤 Salesman
1. Login → Dashboard → View Plan → Map/Matrix View

### 👨‍💼 Manager
1. Login → Dashboard → Create Plan → View/Edit/Delete Plan

### 👔 Admin
1. Login → HR Dashboard → Manage Slots → Manage Employees → Manage Assignments

---

## ✅ Quick Checklist

### Authentication
- [ ] Login dengan email ✅
- [ ] Login dengan login code ✅
- [ ] Password salah → error ✅
- [ ] Logout ✅

### Routing Engine
- [ ] View plans ✅
- [ ] Create plan ✅
- [ ] Edit plan ✅
- [ ] Delete plan ✅
- [ ] Filter plans ✅
- [ ] Map view ✅
- [ ] Matrix view ✅

### HR Dashboard
- [ ] Manage slots (CRUD) ✅
- [ ] Manage employees (CRUD) ✅
- [ ] Manage assignments (CRUD) ✅
- [ ] Search/filter ✅

### Permissions
- [ ] ADMIN: Full access ✅
- [ ] MANAGER: Scope limited ✅
- [ ] SPV: View only ✅
- [ ] SALESMAN: View assigned only ✅

---

## 🐛 Common Issues

| Issue | Quick Fix |
|-------|-----------|
| Tidak bisa login | Cek credentials, cek aplikasi running |
| Halaman blank | Refresh (F5), cek console (F12) |
| Data tidak muncul | Cek filter, cek permission |
| Form tidak submit | Cek required fields, cek console |

---

## 📞 Need Help?

- **Detail Panduan:** `PANDUAN_E2E_TESTING_USER_PERSPECTIVE.md`
- **Checklist Lengkap:** `CHECKLIST_E2E_TESTING_USER.md`
- **Panduan Praktis:** `PANDUAN_TEST_E2E_PRAKTIS.md`

---

**Happy Testing! 🎉**

