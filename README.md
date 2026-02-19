# 🚀 JKS Engine V2.5

**Sales Force Automation - Route Planning & User Management System**

## 📋 Overview

JKS Engine adalah sistem **Sales Force Automation (SFA)** yang lengkap untuk:
- ✅ **Perencanaan rute salesman** secara otomatis menggunakan algoritma AI dan optimization
- ✅ **Manajemen user** dengan sistem role-based access control (RBAC) yang fleksibel
- ✅ **Autentikasi hybrid** (Supabase Auth + Custom Database) untuk migrasi bertahap
- ✅ **Dashboard interaktif** dengan visualisasi peta dan matrix view

## 🏗️ Architecture

```
Frontend (Browser)
  ├── Login Page (login.html)
  ├── Routing Engine Dashboard (dashboard.html)
  └── HR Management Dashboard (hr-dashboard.html)
         ↓
Backend (FastAPI)
  ├── Authentication (JWT + Hybrid)
  ├── API Routes (REST)
  └── Routing Engine (OR-Tools)
         ↓
Database (Supabase PostgreSQL)
  ├── Auth (Hybrid)
  ├── Master Data
  └── Plans & Routes
```

## 🚀 Quick Start

### Prerequisites
- Python 3.9+
- Node.js (optional, untuk frontend)
- Supabase account & credentials

### Installation

1. **Clone repository**
```bash
git clone <repository-url>
cd nabaticuan
```

2. **Setup environment**
```bash
# Copy .env.example to .env
# Fill in Supabase credentials
```

3. **Install dependencies**
```bash
pip install -r requirements.txt
```

4. **Build frontend** (untuk production/static)
```bash
npm ci
npm run build
```

5. **Run backend**
```bash
python -m uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

6. **Access application**
- Login: `http://localhost:8000/login.html`
- Portal: `http://localhost:8000/portal.html`
- Routing Engine: `http://localhost:8000/dashboard.html`
- HR Dashboard: `http://localhost:8000/hr-dashboard.html`

## 📚 Documentation

- **[docs/DEPLOYMENT_CHECKLIST.md](docs/DEPLOYMENT_CHECKLIST.md)** - Checklist lengkap untuk deploy ke production
- **[PANDUAN_E2E_PROSES.md](PANDUAN_E2E_PROSES.md)** - Panduan E2E testing dan proses
- **[docs/STRATEGI_ROAD.md](docs/STRATEGI_ROAD.md)** - Strategi routing berbasis jalan raya (OSRM)
- **[docs/ROAD_ROUTING.md](docs/ROAD_ROUTING.md)** - Rute mengikuti jalan raya di peta

## 🎯 Key Features

### 1. Intelligent Route Planning
- **Strategies:** NATURAL, SECTOR, TRAFFIC, ROAD (jalan raya via OSRM)
- **TSP Optimization:** OR-Tools solver untuk rute optimal
- **Multi-day Planning:** 5-6 working days support
- **Performance:** Generate 2000-store plan in ~15 seconds

### 2. User Management System
- **Slots Management:** Create, edit, activate/deactivate organizational slots
- **Employees Management:** CRUD operations for employees
- **Assignments Management:** Link employees to slots
- **Position History:** Track employee position changes

### 3. Hybrid Authentication
- **Supabase Auth** (Priority) - Modern, secure, feature-rich
- **Custom Database Auth** (Fallback) - Untuk backward compatibility
- **4-Tier RBAC:** ADMIN_HQ, ADMIN_REGIONAL, MANAGER, SPV, SALESMAN
- **Database-driven Permissions:** Flexible permission system

### 4. Interactive Dashboards
- **Routing Engine Dashboard:** Plan creation, map visualization, matrix view
- **HR Management Dashboard:** User management, slots, assignments, position history
- **Portal System:** Multi-app platform with unified navigation

## 🔧 Technology Stack

- **Backend:** FastAPI, Python 3.9+
- **Frontend:** Vanilla JavaScript, Tailwind CSS, Leaflet.js
- **Database:** Supabase (PostgreSQL)
- **Authentication:** JWT, Supabase Auth
- **Optimization:** OR-Tools (TSP solver)
- **Maps:** Leaflet.js

## 📊 System Metrics

| Metric | Value |
|--------|-------|
| **Coverage** | 20 Regions, 300+ Depos, 2000+ Salesman |
| **Performance** | Generate 2000-store plan in ~15 seconds |
| **Optimization** | Up to 30% reduction in travel distance |
| **Strategies** | 4 clustering strategies |
| **User Roles** | 5 role levels (ADMIN_HQ to SALESMAN) |

## 🔒 Security

- ✅ JWT tokens (secure, stateless, 8-hour expiry)
- ✅ Password hashing (bcrypt, cost factor 12)
- ✅ CORS protection (whitelist only)
- ✅ Rate limiting (per endpoint)
- ✅ Login history audit trail
- ✅ Database-driven permissions

## 📝 Recent Updates (January 2025)

- ✅ **Refactoring:** Plan assignments menggunakan `slot_id` instead of `salesman_login`
- ✅ **Integration:** HR Dashboard dan Routing Engine integration
- ✅ **Navigation:** Unified navigation system dengan portal
- ✅ **UI/UX:** Clean, minimalist design dengan Tailwind CSS
- ✅ **Performance:** Client-side filtering untuk large datasets

## 🤝 Contributing

1. Create feature branch
2. Make changes
3. Test thoroughly
4. Submit pull request

## 📄 License

[Your License Here]

## 📞 Support

For issues and questions, please contact the development team.

---

**Version:** 2.5  
**Last Updated:** January 2025

