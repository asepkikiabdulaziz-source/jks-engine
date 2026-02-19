# Analisis Kesesuaian UI dengan Dispatcher Backend

## Ringkasan Eksekutif

✅ **Strategi yang Sesuai:**
- NATURAL ✅
- BLOCKING ✅
- SECTOR (SEQUENTIAL/ALTERNATING) ✅
- TRAFFIC ✅
- HILBERT ✅

❌ **Strategi yang Tidak Sesuai:**
- FLEET_PARTITION ❌ (UI ada, backend tidak ada handler)
- CROSSDOCK ❌ (UI tidak ada, backend normalize DONUT -> CROSSDOCK tapi tidak ada handler)

---

## Detail Analisis

### 1. Flow Data Strategy

```
UI (main.js)
  ↓
collectTeamConfigs()
  ↓
buildPlanPayload()
  ↓
POST /api/create-plan
  ↓
Backend (create.py)
  ↓
normalize_strategy() [common.py]
  ↓
process_sales_team_routes() [engine.py]
  ↓
Dispatcher (if-elif-else)
```

### 2. Format Strategy dari UI

**File:** `main.js` (line 3231-3236)

```javascript
const baseStrategy = (el.querySelector('.t-strat')?.value || 'BLOCKING').toUpperCase();
let strategy = baseStrategy;

if (baseStrategy === 'SECTOR') {
    const sectorMode = (el.querySelector('.t-sector-mode')?.value || 'SEQUENTIAL').toUpperCase();
    strategy = `SECTOR ${sectorMode}`;  // "SECTOR SEQUENTIAL" atau "SECTOR ALTERNATING"
}
```

**Dropdown Options (line 2349-2356):**
- `NATURAL`
- `BLOCKING`
- `SECTOR` (akan menjadi "SECTOR SEQUENTIAL" atau "SECTOR ALTERNATING")
- `TRAFFIC`
- `HILBERT`
- `FLEET_PARTITION`

### 3. Normalisasi di Backend

**File:** `app/services/plan/common.py` (line 34-36)

```python
def normalize_strategy(raw: str) -> str:
    s: str = (raw or "").strip().upper()
    return "CROSSDOCK" if s == "DONUT" else s
```

**Hasil Normalisasi:**
- `"NATURAL"` → `"NATURAL"`
- `"BLOCKING"` → `"BLOCKING"`
- `"SECTOR SEQUENTIAL"` → `"SECTOR SEQUENTIAL"`
- `"SECTOR ALTERNATING"` → `"SECTOR ALTERNATING"`
- `"TRAFFIC"` → `"TRAFFIC"`
- `"HILBERT"` → `"HILBERT"`
- `"FLEET_PARTITION"` → `"FLEET_PARTITION"`
- `"DONUT"` → `"CROSSDOCK"` (legacy)

### 4. Dispatcher di Engine

**File:** `app/engine.py` (line 1375-1410)

```python
def process_sales_team_routes(...):
    strat = str(getattr(team, "strategy", "")).upper().strip()
    
    if "HILBERT" in strat:
        return process_hilbert_strategy(...)
    elif "TRAFFIC" in strat:
        return process_traffic_strategy(...)
    elif "BLOCKING" in strat:
        return process_legacy_strategy(...)
    elif "SECTOR" in strat or "PIZZA" in strat:
        return process_legacy_strategy(...)
    elif "NATURAL" in strat:
        return process_legacy_strategy(...)
    else:
        # Safety net: default ke NATURAL
        return process_legacy_strategy(...)
```

---

## Masalah yang Ditemukan

### ❌ Masalah 1: FLEET_PARTITION Tidak Ada Handler

**Status:** ❌ **TIDAK SESUAI**

**Detail:**
- UI memiliki dropdown option `FLEET_PARTITION` (line 2355)
- UI mengirim `n_fleets` parameter (line 3254-3264)
- Backend dispatcher **TIDAK** memiliki handler untuk `FLEET_PARTITION`
- Hasil: Strategy `FLEET_PARTITION` akan fallback ke `NATURAL` (safety net)

**Dampak:**
- User memilih `FLEET_PARTITION` di UI, tapi engine menjalankan `NATURAL`
- Parameter `n_fleets` diabaikan
- Tidak ada error/warning yang jelas

**Rekomendasi:**
1. **Opsi A:** Tambahkan handler `FLEET_PARTITION` di dispatcher
2. **Opsi B:** Hapus `FLEET_PARTITION` dari UI dropdown (jika tidak digunakan)
3. **Opsi C:** Implementasikan `process_fleet_partition_strategy()` function

### ❌ Masalah 2: CROSSDOCK Tidak Ada Handler

**Status:** ❌ **TIDAK SESUAI**

**Detail:**
- `normalize_strategy()` mengubah `"DONUT"` → `"CROSSDOCK"` (line 36)
- UI **TIDAK** memiliki dropdown option untuk `CROSSDOCK` atau `DONUT`
- Backend dispatcher **TIDAK** memiliki handler untuk `"CROSSDOCK"`
- Hasil: Strategy `CROSSDOCK` akan fallback ke `NATURAL` (safety net)

**Dampak:**
- Legacy code yang mungkin tidak digunakan lagi
- Jika ada data lama dengan `DONUT`, akan fallback ke `NATURAL`

**Rekomendasi:**
1. **Opsi A:** Tambahkan handler `CROSSDOCK` di dispatcher (jika masih digunakan)
2. **Opsi B:** Hapus normalisasi `DONUT` → `CROSSDOCK` (jika legacy)
3. **Opsi C:** Map `CROSSDOCK` → `BLOCKING` di dispatcher (jika equivalent)

---

## Strategi yang Sesuai

### ✅ NATURAL
- UI: ✅ Ada dropdown
- Backend: ✅ Handler ada (`elif "NATURAL" in strat`)
- Status: ✅ **SESUAI**

### ✅ BLOCKING
- UI: ✅ Ada dropdown
- Backend: ✅ Handler ada (`elif "BLOCKING" in strat`)
- Status: ✅ **SESUAI**

### ✅ SECTOR
- UI: ✅ Ada dropdown + mode selector (SEQUENTIAL/ALTERNATING)
- Format UI: `"SECTOR SEQUENTIAL"` atau `"SECTOR ALTERNATING"`
- Backend: ✅ Handler ada (`elif "SECTOR" in strat or "PIZZA" in strat`)
- Internal Logic: ✅ `process_legacy_strategy` menangani `"SEQUENTIAL"` dan `"ALTERNATING"` (line 1203-1206)
- Status: ✅ **SESUAI**

### ✅ TRAFFIC
- UI: ✅ Ada dropdown
- Backend: ✅ Handler ada (`elif "TRAFFIC" in strat`)
- Status: ✅ **SESUAI**

### ✅ HILBERT
- UI: ✅ Ada dropdown
- Backend: ✅ Handler ada (`if "HILBERT" in strat`)
- Status: ✅ **SESUAI**

---

## Rekomendasi Perbaikan

### Prioritas 1: FLEET_PARTITION Handler

**Jika FLEET_PARTITION masih digunakan:**

```python
# Di app/engine.py, tambahkan sebelum else block:
elif "FLEET_PARTITION" in strat or "FLEET" in strat:
    logger.info("[ROUTING] >> Executing FLEET_PARTITION Strategy")
    # TODO: Implement process_fleet_partition_strategy
    # Untuk sementara, fallback ke NATURAL dengan warning
    logger.warning(f"[ROUTING] FLEET_PARTITION not yet implemented, using NATURAL")
    return process_legacy_strategy(df_pool, df_master, depo_id, depo_lat, depo_lon, plan_id, team, work_days, target_buffer_percent)
```

**Atau jika FLEET_PARTITION tidak digunakan:**
- Hapus dari UI dropdown (line 2355)
- Hapus logika `n_fleets` dari `collectTeamConfigs()` (line 3254-3264)

### Prioritas 2: CROSSDOCK Handler

**Jika CROSSDOCK masih digunakan:**

```python
# Di app/engine.py, tambahkan sebelum else block:
elif "CROSSDOCK" in strat:
    logger.info("[ROUTING] >> Executing CROSSDOCK Strategy")
    # Map CROSSDOCK ke BLOCKING (jika equivalent)
    # Atau implement process_crossdock_strategy
    return process_legacy_strategy(df_pool, df_master, depo_id, depo_lat, depo_lon, plan_id, team, work_days, target_buffer_percent)
```

**Atau jika CROSSDOCK legacy:**
- Hapus normalisasi `DONUT` → `CROSSDOCK` dari `normalize_strategy()`

---

## Testing Checklist

- [ ] Test NATURAL strategy dari UI
- [ ] Test BLOCKING strategy dari UI
- [ ] Test SECTOR SEQUENTIAL dari UI
- [ ] Test SECTOR ALTERNATING dari UI
- [ ] Test TRAFFIC strategy dari UI
- [ ] Test HILBERT strategy dari UI
- [ ] Test FLEET_PARTITION dari UI (jika masih digunakan)
- [ ] Test legacy DONUT data (jika masih ada)

---

## Catatan

1. **Substring Matching:** Dispatcher menggunakan `if "HILBERT" in strat:` (substring matching), bukan exact match. Ini berarti `"HILBERT_TRAFFIC"` akan match ke HILBERT handler. **Ini sudah sesuai** karena UI hanya mengirim single strategy.

2. **SECTOR Mode:** UI mengirim `"SECTOR SEQUENTIAL"` atau `"SECTOR ALTERNATING"`, dan `process_legacy_strategy` menangani mode ini dengan `if "SEQUENTIAL" in team.strategy:` (line 1203). **Ini sudah sesuai**.

3. **Safety Net:** Dispatcher memiliki `else` block yang default ke `NATURAL`. Ini baik untuk backward compatibility, tapi bisa menyembunyikan bug jika strategy tidak dikenal.

---

**Dibuat:** 2024-12-19
**Status:** ⚠️ **PERLU PERBAIKAN** (FLEET_PARTITION dan CROSSDOCK)
