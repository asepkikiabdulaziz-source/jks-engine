// =======================================================
// --- UTILITY FUNCTIONS ---------------------------------
// =======================================================

// API Configuration
// Use same-origin by default so the UI works regardless of whether backend runs on 8000/8001/etc.
// If you later want to override via env/build, you can replace this safely.
const API_URL = (() => {
    // Check if running from file:// protocol
    if (window.location.protocol === 'file:') {
        console.warn('[API] Running from file:// protocol. API calls will fail.');
        console.warn('[API] Please run via HTTP server (e.g., python -m http.server 8000)');
        // Fallback to localhost:8000 (most common)
        return 'http://localhost:8000';
    }
    
    // Use same-origin by default
    return window.location.origin;
})();

// Backend info tracking
let backendInfo = {
    version: null,
    project: null,
    url: API_URL,
    validated: false
};

// Backend health check and validation
async function checkBackendHealth() {
    try {
        const res = await fetch(`${API_URL}/api/health`);
        if (!res.ok) {
            throw new Error(`Backend health check failed: ${res.status}`);
        }
        const data = await res.json();
        
        backendInfo.version = data.version || 'unknown';
        backendInfo.project = data.project || 'unknown';
        backendInfo.validated = true;
        
        // Log for debugging
        console.log('[API] Backend health check OK:', {
            version: backendInfo.version,
            project: backendInfo.project,
            url: backendInfo.url
        });
        
        // Validate project name - STRICT CHECK
        if (backendInfo.project !== 'jks_engine') {
            console.error(`[API] ERROR: Connected to ${backendInfo.project} backend, expected jks_engine`);
            
            // Show user warning if Swal is available
            if (typeof Swal !== 'undefined') {
                Swal.fire({
                    icon: 'error',
                    title: '⚠️ Backend Mismatch Detected',
                    html: `
                        <div class="text-left">
                            <p class="mb-2"><strong>Frontend dan backend tidak match!</strong></p>
                            <ul class="text-sm mb-3">
                                <li>Backend yang terdeteksi: <strong>${backendInfo.project || 'unknown'}</strong></li>
                                <li>Backend yang diharapkan: <strong>jks_engine</strong></li>
                                <li>Backend URL: <strong>${backendInfo.url}</strong></li>
                            </ul>
                            <p class="text-xs text-gray-600 mt-3">
                                <strong>Kemungkinan penyebab:</strong><br>
                                • Anda membuka HTML file dari folder yang berbeda<br>
                                • Backend yang running bukan dari folder jks_engine<br>
                                • Multiple backend running di port yang sama
                            </p>
                            <p class="text-xs text-red-600 mt-2">
                                <strong>Solusi:</strong> Pastikan Anda mengakses dari folder jks_engine yang benar.
                            </p>
                        </div>
                    `,
                    confirmButtonText: 'OK',
                    width: '600px'
                });
            }
            
            // Return false to indicate mismatch
            return false;
        }
        
        return true;
    } catch (e) {
        console.error('[API] Backend health check failed:', e);
        backendInfo.validated = false;
        return false;
    }
}

// Make functions globally available
window.API_URL = API_URL;
window.backendInfo = backendInfo;
window.checkBackendHealth = checkBackendHealth;

// Log API URL on load
console.log('[API] Using backend URL:', API_URL);

// ========================================
// AUTHENTICATED FETCH WRAPPER
// ========================================
/**
 * Wrapper for fetch() that automatically adds authentication headers.
 * Handles 401 (redirect to login) and 403 (show permission error).
 * 
 * Usage: Replace fetch() with authenticatedFetch()
 *   const response = await authenticatedFetch('/api/plans');
 */
async function authenticatedFetch(url, options = {}) {
    // Get token from auth manager
    const token = auth.getToken();
    
    if (!token) {
        console.warn('[API] No token found, redirecting to login');
        auth.logout();
        throw new Error('Authentication required');
    }
    
    // Merge options with auth header
    // Note: Don't set Content-Type for FormData - browser will set it automatically with boundary
    const headers = {
        'Authorization': `Bearer ${token}`,
        ...options.headers
    };
    
    // Only set Content-Type if not FormData and not already set
    if (!(options.body instanceof FormData) && !headers['Content-Type']) {
        headers['Content-Type'] = 'application/json';
    }
    
    const authOptions = {
        ...options,
        headers: headers
    };
    
    try {
        // Allow both absolute URLs and relative paths
        const finalUrl = (typeof url === 'string' && /^https?:\/\//i.test(url)) ? url : `${API_URL}${url}`;
        const response = await fetch(finalUrl, authOptions);
        
        // Handle 401 Unauthorized - Token expired or invalid
        if (response.status === 401) {
            console.warn('[API] 401 Unauthorized - Token expired');
            Swal.fire({
                icon: 'warning',
                title: 'Session Expired',
                text: 'Your session has expired. Please login again.',
                confirmButtonColor: '#667eea'
            }).then(() => {
                auth.logout();
            });
            throw new Error('Unauthorized');
        }
        
        // Handle 403 Forbidden - No permission
        if (response.status === 403) {
            console.warn('[API] 403 Forbidden - No permission');
            Swal.fire({
                icon: 'error',
                title: 'Access Denied',
                text: 'You do not have permission to perform this action.',
                confirmButtonColor: '#667eea'
            });
            throw new Error('Forbidden');
        }
        
        return response;
        
    } catch (error) {
        // Re-throw fetch errors
        if (error.message === 'Unauthorized' || error.message === 'Forbidden') {
            throw error;
        }
        
        // Network or other errors
        console.error('[API] Fetch error:', error);
        throw error;
    }
}

// Clean sales name helper
// Sekarang return apa adanya (tidak menghilangkan prefix)
function getCleanSalesName(fullName) {
    // Return apa adanya tanpa modifikasi
    return fullName || '';
}

// Territory Assignment: Get display name with salesman assignment
// Format: "165247-TX2DA-PERY (Budi)" if assigned, or just "165247-TX2DA-PERY" if not
window.slotAssignments = {}; // Cache: { plan_id: { slot_code: salesman_name } }

function getSalesDisplayName(slotCode) {
    // Null safety
    if (!slotCode || typeof slotCode !== 'string') {
        return slotCode || '';
    }
    
    // Check if we have assignment data for current plan
    if (window?.currentPlanId && window?.slotAssignments && window.slotAssignments[window.currentPlanId]) {
        const assignments = window.slotAssignments[window.currentPlanId];
        
        if (!assignments || typeof assignments !== 'object') {
            return getCleanSalesName(slotCode); // Return full name apa adanya
        }
        
        // Try exact match first (full slot code)
        let assignment = assignments[slotCode];
        
        // If still not found, try to find by matching the end of slotCode
        // (untuk backward compatibility jika assignment menggunakan format pendek)
        if (!assignment && slotCode.includes('-')) {
            const parts = slotCode.split('-');
            if (parts.length >= 2) {
                // Try matching with last 2 parts (e.g., "TX2DA-PERY" from "165247-TX2DA-PERY")
                const shortSlot = parts.slice(-2).join('-');
                assignment = assignments[shortSlot];
            }
        }
        
        if (assignment && assignment.salesman_name && typeof assignment.salesman_name === 'string') {
            // Format: "165247-TX2DA-PERY (Budi)" - tampilkan full name dengan assignment
            return `${slotCode} (${assignment.salesman_name})`;
        }
    }
    
    // Return full slot name apa adanya if no assignment
    return getCleanSalesName(slotCode);
}

// Load assignment data for current plan
// Make it globally available via window
async function loadSlotAssignments(planId) {
    if (!planId) {
        if (!window.slotAssignments) {
            window.slotAssignments = {};
        }
        return;
    }
    
    // Initialize if not exists
    if (!window.slotAssignments) {
        window.slotAssignments = {};
    }
    
    try {
        const res = await authenticatedFetch(`${API_URL}/api/plan-assignments/${planId}`);
        const json = await res.json();
        
        if (res.ok && json.slots) {
            // Build assignment map: { slot_code: { salesman_id, salesman_name } }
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
            console.log(`[ASSIGNMENT] Loaded ${Object.keys(assignmentMap).length} assignments for plan ${planId}`);
        } else {
            // If endpoint returns error (e.g., table doesn't exist), just use empty assignments
            window.slotAssignments[planId] = {};
            console.log(`[ASSIGNMENT] No assignments found for plan ${planId} (table might not exist yet)`);
        }
    } catch (err) {
        // Silently fail - assignments are optional feature
        // If table doesn't exist, that's OK - just use empty assignments
        console.warn('Failed to load slot assignments (this is OK if table doesn\'t exist yet):', err.message);
        window.slotAssignments[planId] = {};
    }
}

// Make function globally available
window.loadSlotAssignments = loadSlotAssignments;

// Color management
const stableColorMap = {};
const colors = ['#ef4444', '#3b82f6', '#10b981', '#f59e0b', '#8b5cf6', '#881357', '#1e40af', '#4ade80', '#fb923c', '#9333ea'];
let colorIndex = 0;

// Deterministic color mapping for common keys
const predefinedColors = {
    // Days
    'Senin': '#8b5cf6',    // Purple
    'Selasa': '#3b82f6',   // Blue
    'Rabu': '#10b981',     // Green
    'Kamis': '#f59e0b',    // Orange
    'Jumat': '#ef4444',    // Red
    'Sabtu': '#ec4899',    // Pink
    // Cycles
    'Ganjil': '#3b82f6',   // Blue
    'Genap': '#ef4444',    // Red
    'Weekly': '#10b981'    // Green
};

function getColor(key) {
    // Check predefined colors first (for days and cycles)
    if (predefinedColors[key]) {
        return predefinedColors[key];
    }
    
    // Fall back to stable color map for sales names
    if (!stableColorMap[key]) { 
        stableColorMap[key] = colors[colorIndex % colors.length]; 
        colorIndex++; 
    }
    return stableColorMap[key];
}

// Format kelurahan list for matrix cells
function formatKelurahanCell(kelurahanCounts) {
    const entries = Object.entries(kelurahanCounts).sort((a,b) => b[1] - a[1]);
    if (entries.length === 0) return '-';
    
    return entries.map(([kel, count]) => {
        const shortKel = kel.length > 15 ? kel.substring(0, 13) + '..' : kel;
        return `${shortKel}(${count})`;
    }).join('<br>');
}

// Get value or null from input element
function valOrNull(id) {
    const el = document.getElementById(id);
    if (!el) return null;
    const v = el.value;
    if (v === '' || v === 'all' || v === 'keep') return null;
    return v;
}

// Check backend health (enhanced with version info)
async function checkHealth() { 
    try {
        // First check basic connectivity
        await fetch(API_URL);
        
        // Then check health endpoint for detailed info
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
                statusEl.title = `Backend: ${backendInfo.url}\nHealth check failed`;
            }
        }
    } catch(e) {
        const statusEl = document.getElementById('api-status');
        if (statusEl) {
            statusEl.innerText = "API OFFLINE";
            statusEl.className = "text-red-500 text-xs font-bold text-center";
            statusEl.title = `Cannot connect to backend at ${API_URL}`;
        }
        console.error('[API] Health check failed:', e);
    }
}

