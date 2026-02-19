/**
 * Global Utility Functions Module
 * Migration Note: Originally in root utils.js. Now modularized.
 * Exposed to window for backward compatibility.
 */

// Import api for authenticatedFetch and ensure no circular dependency
// Wait, authenticatedFetch was defined in utils.js separately from js/api.js?
// Yes, utils.js had its own implementation. We should consolidate.
// For now, let's keep it self-contained or import from api.js if stable.
// Given js/api.js is the modernization target, we should prefer importing from it.
// However, utils.js defines API_URL which api.js might use (or api.js defines its own).
// js/api.js defines: const API_BASE_URL = '/api';
// utils.js defines: dynamic API_URL based on window.location.

// Let's rely on relative paths for API (Vite proxy style) to be future proof.
export const API_URL = (() => {
    // Check if running from file:// protocol
    if (window.location.protocol === 'file:') {
        console.warn('[API] Running from file:// protocol. API calls will fail.');
        return 'http://localhost:8000';
    }
    return window.location.origin;
})();

// Backend info tracking
// Backend info tracking - now imported from api.js
// export let backendInfo = ... (Removed, see imports)

// Import centralized auth fetch if possible, or redefine?
// To avoid circular dependency (api depends on auth/utils?), let's import it.
// But api.js is purely API. utils.js handles UI stuff too.
// Let's import authenticatedFetch from ../js/api.js if possible.
// Wait, api.js exports authenticatedFetch.
// Import centralized auth fetch and health check
import {
    authenticatedFetch as apiAuthenticatedFetch,
    checkBackendHealth as apiCheckBackendHealth,
    backendInfo as apiBackendInfo
} from './api.js';

// Re-export or wrapper
export const authenticatedFetch = apiAuthenticatedFetch;
export const checkBackendHealth = apiCheckBackendHealth;
export const backendInfo = apiBackendInfo;

// Backend health check
// Backend health check logic moved to js/api.js

// Check backend health (enhanced wrapper)
export async function checkHealth() {
    try {
        await fetch(API_URL); // Basic connectivity
        const healthOk = await checkBackendHealth();

        const statusEl = document.getElementById('api-status');
        if (statusEl) {
            if (healthOk && backendInfo.validated) {
                statusEl.innerText = `API ONLINE (${backendInfo.project} v${backendInfo.version})`;
                statusEl.className = "text-green-500 text-xs font-bold text-center";
                statusEl.title = `Backend: ${backendInfo.url}\nProject: ${backendInfo.project}\nVersion: ${backendInfo.version}`;
            } else {
                statusEl.innerText = "API ONLINE (unverified)";
                statusEl.className = "text-yellow-500 text-xs font-bold text-center";
            }
        }
    } catch (e) {
        const statusEl = document.getElementById('api-status');
        if (statusEl) {
            statusEl.innerText = "API OFFLINE";
            statusEl.className = "text-red-500 text-xs font-bold text-center";
        }
        console.error('[API] Health check failed:', e);
    }
}

// Clean sales name helper
export function getCleanSalesName(fullName) {
    return fullName || '';
}

// Territory Assignment Helper
// Note: We use window.currentPlanId which is set in main.js
export const slotAssignments = {};

export function getSalesDisplayName(slotCode) {
    if (!slotCode || typeof slotCode !== 'string') return slotCode || '';

    // Check global assignments cache
    // We access window.slotAssignments for backward compatibility logic
    // But since we are modularizing, we should try to use our local export if possible
    // or rely on the window object as a shared state store for now.
    const assignmentsCache = window.slotAssignments || {};
    const currentPlanId = window.currentPlanId;

    if (currentPlanId && assignmentsCache[currentPlanId]) {
        const assignments = assignmentsCache[currentPlanId];
        // ... (logic copy from original)
        let assignment = assignments[slotCode];

        if (!assignment && slotCode.includes('-')) {
            const parts = slotCode.split('-');
            if (parts.length >= 2) {
                const shortSlot = parts.slice(-2).join('-');
                assignment = assignments[shortSlot];
            }
        }

        if (assignment && assignment.salesman_name) {
            return `${slotCode} (${assignment.salesman_name})`;
        }
    }

    return getCleanSalesName(slotCode);
}

// Load assignment data
export async function loadSlotAssignments(planId) {
    if (!window.slotAssignments) window.slotAssignments = {};
    if (!planId) return;

    try {
        // Use authenticatedFetch imported from api.js
        const res = await authenticatedFetch(`/api/plan-assignments/${planId}`);
        const json = await res.json();

        if (res.ok && json.slots) {
            const assignmentMap = {};
            json.slots.forEach(slot => {
                if (slot.is_assigned && slot.salesman_name) {
                    assignmentMap[slot.slot_code] = {
                        salesman_login: slot.salesman_login,
                        salesman_name: slot.salesman_name
                    };
                }
            });
            window.slotAssignments[planId] = assignmentMap;
        } else {
            window.slotAssignments[planId] = {};
        }
    } catch (err) {
        console.warn('Failed to load slot assignments:', err.message);
        window.slotAssignments[planId] = {};
    }
}

// Color management - Palette diperluas untuk mengurangi collision (2 sales warna sama)
// Minimal 24 warna yang visually distinct agar tim besar (>10 sales) tetap mudah dibedakan
const stableColorMap = {};
const colors = [
    '#ef4444', '#3b82f6', '#10b981', '#f59e0b', '#8b5cf6',  // merah, biru, hijau, oranye, ungu
    '#ec4899', '#14b8a6', '#f97316', '#6366f1', '#84cc16',  // pink, teal, oranye tua, indigo, lime
    '#e11d48', '#0ea5e9', '#22c55e', '#eab308', '#a855f7',  // rose, sky, emerald, kuning, violet
    '#f43f5e', '#06b6d4', '#4ade80', '#fbbf24', '#78716c',  // rose-600, cyan, green-400, amber, stone
    '#dc2626', '#2563eb', '#059669', '#d97706', '#7c3aed',  // red-600, blue-600, emerald-600, amber-600, violet-600
];
let colorIndex = 0;

const predefinedColors = {
    'Senin': '#8b5cf6', 'Selasa': '#3b82f6', 'Rabu': '#10b981', 'Kamis': '#f59e0b', 'Jumat': '#ef4444', 'Sabtu': '#ec4899',
    'Ganjil': '#3b82f6', 'Genap': '#ef4444', 'Weekly': '#10b981'
};

export function getColor(key) {
    if (predefinedColors[key]) return predefinedColors[key];
    if (!stableColorMap[key]) {
        stableColorMap[key] = colors[colorIndex % colors.length];
        colorIndex++;
    }
    return stableColorMap[key];
}

export function formatKelurahanCell(kelurahanCounts) {
    const entries = Object.entries(kelurahanCounts).sort((a, b) => b[1] - a[1]);
    if (entries.length === 0) return '-';

    return entries.map(([kel, count]) => {
        const shortKel = kel.length > 15 ? kel.substring(0, 13) + '..' : kel;
        return `${shortKel}(${count})`;
    }).join('<br>');
}

export function valOrNull(id) {
    const el = document.getElementById(id);
    if (!el) return null;
    const v = el.value;
    if (v === '' || v === 'all' || v === 'keep') return null;
    return v;
}

/**
 * Escapes HTML special characters to prevent XSS attacks.
 * @param {string} text - The text to escape
 * @returns {string} - HTML-safe text
 */
export function escapeHtml(text) {
    if (!text) return text;
    return String(text)
        .replace(/&/g, "&amp;")
        .replace(/</g, "&lt;")
        .replace(/>/g, "&gt;")
        .replace(/"/g, "&quot;")
        .replace(/'/g, "&#039;");
}

// WINDOW EXPORTS FOR BACKWARD COMPATIBILITY
// This allows legacy scripts (main.js) to continue using these functions globally
window.API_URL = API_URL;
window.backendInfo = backendInfo;
window.checkBackendHealth = checkBackendHealth;
window.checkHealth = checkHealth;
window.authenticatedFetch = authenticatedFetch; // Override/Export
window.getCleanSalesName = getCleanSalesName;
window.getSalesDisplayName = getSalesDisplayName;
window.loadSlotAssignments = loadSlotAssignments;
window.getColor = getColor;
window.formatKelurahanCell = formatKelurahanCell;
window.valOrNull = valOrNull;
window.escapeHtml = escapeHtml;

console.log('[UTILS] Logic modularized and exposed to window for compatibility.');
