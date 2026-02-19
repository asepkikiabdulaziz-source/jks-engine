/**
 * Routing Service - Road-following geometry via OSRM
 * Mengambil geometry jalan raya untuk ditampilkan di peta (bukan garis lurus).
 */

const OSRM_PUBLIC = 'https://router.project-osrm.org';
const REQUEST_DELAY_MS = 600; // Throttle untuk OSRM public (~1 req/sec)

/**
 * Ambil URL base OSRM dari konfigurasi (window atau env).
 */
function getOsrmBase() {
    return (typeof window !== 'undefined' && window.OSRM_ROUTING_URL) || OSRM_PUBLIC;
}

/**
 * Ambil geometry jalan raya dari OSRM untuk serangkaian waypoint.
 * @param {Array<[number, number]>} latLngs - Koordinat [[lat, lon], [lat, lon], ...]
 * @param {string} baseUrl - OSRM base URL (optional)
 * @returns {Promise<Array<[number, number]>|null>} Koordinat [lat, lon][] untuk polyline, atau null jika gagal
 */
export async function fetchRoadGeometry(latLngs, baseUrl = null) {
    if (!latLngs || latLngs.length < 2) return null;
    const base = baseUrl || getOsrmBase();
    const coordsStr = latLngs.map(([lat, lon]) => `${lon},${lat}`).join(';');
    const url = `${base}/route/v1/driving/${coordsStr}?overview=full&geometries=geojson&steps=false`;

    try {
        const controller = new AbortController();
        const timeout = setTimeout(() => controller.abort(), 15000);
        const res = await fetch(url, { signal: controller.signal });
        clearTimeout(timeout);
        if (!res.ok) return null;
        const data = await res.json();
        if (data.code !== 'Ok' || !data.routes?.[0]?.geometry?.coordinates) return null;
        const coords = data.routes[0].geometry.coordinates;
        return coords.map(([lon, lat]) => [lat, lon]); // GeoJSON [lon,lat] -> Leaflet [lat,lon]
    } catch (e) {
        console.warn('[ROUTING] OSRM fetch failed:', e.message);
        return null;
    }
}

/**
 * Fetch road geometry via backend proxy (jika frontend direct ke OSRM kena CORS).
 */
export async function fetchRoadGeometryViaProxy(latLngs) {
    if (!latLngs || latLngs.length < 2) return null;
    const coordsStr = latLngs.map(([lat, lon]) => `${lon},${lat}`).join(';');
    const apiUrl = `/api/routing/road-route?coords=${encodeURIComponent(coordsStr)}`;
    try {
        const authObj = typeof window !== 'undefined' && window.auth ? window.auth : null;
        const token = authObj?.getToken?.();
        const headers = token ? { Authorization: `Bearer ${token}` } : {};
        const res = await fetch(apiUrl, { headers });
        if (!res.ok) return null;
        const data = await res.json();
        if (!data.coordinates) return null;
        return data.coordinates; // Backend returns [lat, lon][]
    } catch (e) {
        console.warn('[ROUTING] Proxy fetch failed:', e.message);
        return null;
    }
}

/**
 * Coba fetch geometry: proxy dulu, fallback ke OSRM direct.
 */
async function fetchGeometry(latLngs, useProxy = true) {
    if (useProxy) {
        const viaProxy = await fetchRoadGeometryViaProxy(latLngs);
        if (viaProxy) return viaProxy;
    }
    return fetchRoadGeometry(latLngs);
}

/**
 * Delay helper untuk throttling.
 */
function delay(ms) {
    return new Promise((r) => setTimeout(r, ms));
}

/**
 * Fetch road geometry untuk banyak grup rute (dengan throttle).
 * @param {Array<{ latlngs: Array<[number, number]>, color: string }>} groups
 * @param {Object} opts - { useProxy: boolean, onProgress?: (done, total) => void }
 * @returns {Promise<Array<{ latlngs: Array<[number, number]>, color: string }>>}
 */
export async function fetchRoadGeometryForGroups(groups, opts = {}) {
    const { useProxy = true, onProgress } = opts || {};
    const results = [];
    let done = 0;
    for (const g of groups) {
        const road = await fetchGeometry(g.latlngs, useProxy);
        const latlngs = road || g.latlngs; // Fallback ke garis lurus
        results.push({ latlngs, color: g.color });
        done++;
        if (onProgress) onProgress(done, groups.length);
        if (done < groups.length) await delay(REQUEST_DELAY_MS);
    }
    return results;
}
