/**
 * API Module
 * Centralized handling of all API requests.
 */

const API_BASE_URL = '/api';

/**
 * Generic fetch wrapper with authentication support (uses auth.js global object for now)
 * @param {string} endpoint - API Endpoint (e.g., '/salesman')
 * @param {Object} options - Fetch options
 */
export async function authenticatedFetch(endpoint, options = {}) {
    // Ensure we have a valid token (using existing auth global)
    // Check window.auth first (set by auth.js module)
    const authObj = typeof window !== 'undefined' && window.auth ? window.auth : (typeof auth !== 'undefined' ? auth : null);
    
    // Initialize headers if not present
    if (!options.headers) {
        options.headers = {};
    }
    
    if (authObj && authObj.getToken) {
        const token = authObj.getToken();
        if (token) {
            options.headers['Authorization'] = `Bearer ${token}`;
            console.log(`[API] authenticatedFetch: Sending request to ${endpoint} with token (length: ${token.length})`);
            console.log(`[API] authenticatedFetch: Authorization header: Bearer ${token.substring(0, 20)}...`);
        } else {
            console.error(`[API] authenticatedFetch: No token available for ${endpoint}`);
            console.error(`[API] authenticatedFetch: authObj exists: ${!!authObj}, getToken exists: ${!!authObj.getToken}`);
        }
    } else {
        console.error(`[API] authenticatedFetch: auth object not available for ${endpoint}`);
        console.error(`[API] authenticatedFetch: window.auth: ${typeof window !== 'undefined' && window.auth ? 'exists' : 'undefined'}`);
        console.error(`[API] authenticatedFetch: global auth: ${typeof auth !== 'undefined' ? 'exists' : 'undefined'}`);
    }

    const url = endpoint.startsWith('http') ? endpoint : (endpoint.startsWith('/api') ? endpoint : `${API_BASE_URL}${endpoint}`);
    
    console.log(`[API] authenticatedFetch: Final URL: ${url}`);
    console.log(`[API] authenticatedFetch: Final headers:`, options.headers);

    try {
        const response = await fetch(url, options);

        // Handle 401 Unauthorized globally
        if (response.status === 401) {
            console.error('[API] Unauthorized access');
            await Swal.fire({
                icon: 'warning',
                title: 'Sesi Berakhir',
                text: 'Sesi login Anda telah berakhir. Silakan login kembali.',
                confirmButtonText: 'Login'
            });
            if (typeof auth !== 'undefined' && auth.logout) {
                auth.logout();
            }
            throw new Error('Unauthorized');
        }

        // Handle 403 Forbidden globally
        if (response.status === 403) {
            console.error('[API] Forbidden access');
            Swal.fire({
                icon: 'error',
                title: 'Akses Ditolak',
                text: 'Anda tidak memiliki izin untuk melakukan tindakan ini.'
            });
            throw new Error('Forbidden');
        }

        // Handle 500 Server Error globally
        if (response.status >= 500) {
            const errText = await response.text().catch(() => 'Internal Server Error');
            console.error('[API] Server Error:', errText);
            Swal.fire({
                icon: 'error',
                title: 'Server Error',
                text: 'Terjadi kesalahan di server. Silakan coba lagi nanti.'
            });
            throw new Error(`Server Error: ${response.status}`);
        }

        return response;
    } catch (error) {
        console.error(`[API] Fetch error for ${endpoint}:`, error);

        // Don't show generic network error if we already handled specific status codes above that threw errors
        if (error.message !== 'Unauthorized' && error.message !== 'Forbidden' && !error.message.startsWith('Server Error')) {
            Swal.fire({
                icon: 'error',
                title: 'Koneksi Gagal',
                text: 'Gagal terhubung ke server. Periksa koneksi internet Anda.'
            });
        }

        throw error;
    }
}

/**
 * Salesman Related API Calls
 */
export const SalesmanAPI = {
    getAll: async (params = {}) => {
        const query = new URLSearchParams(params).toString();
        const response = await authenticatedFetch(`/salesman?${query}`);
        return response.json();
    },

    update: async (id, data) => {
        const response = await authenticatedFetch(`/salesman/${id}`, {
            method: 'PUT',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(data)
        });
        return response.json();
    },

    deactivate: async (id) => {
        const response = await authenticatedFetch(`/salesman/${id}`, {
            method: 'DELETE'
        });
        return response.json();
    }
};

/**
 * Metadata API Calls (Regions, Depos, etc.)
 */
export const MetadataAPI = {
    getRegions: async () => {
        const response = await authenticatedFetch('/regions');
        return response.json();
    },

    getDepos: async (regionId) => {
        const query = regionId ? `?region=${regionId}` : '';
        const response = await authenticatedFetch(`/auth/depos${query}`);
        return response.json();
    }
};

export let backendInfo = {
    version: null,
    project: null,
    url: API_BASE_URL,
    validated: false
};

// Backend health check (Moved from utils.js)
export async function checkBackendHealth() {
    try {
        const res = await fetch(`${API_BASE_URL}/health`);
        // Fallback or explicit check
        if (!res.ok && res.status !== 404) {
            console.warn('[API] Health check failed with status:', res.status);
            // If /health doesn't exist (404), maybe it's an old backend, so we skip or try another?
            // But existing code used /api/health with API_URL.
            // Let's stick to valid fetch.
        }

        // Re-implementing original logic roughly but cleaner
        // Original used API_URL/api/health. API_BASE_URL is /api. So /api/health.

        const data = await res.json();

        backendInfo.version = data.version || 'unknown';
        backendInfo.project = data.project || 'unknown';
        backendInfo.validated = true;

        console.log('[API] Backend health check OK:', {
            version: backendInfo.version,
            project: backendInfo.project
        });

        // Validate project name
        if (backendInfo.project !== 'jks_engine') {
            console.error(`[API] ERROR: Connected to ${backendInfo.project} backend, expected jks_engine`);
            if (typeof Swal !== 'undefined') {
                Swal.fire({
                    icon: 'error',
                    title: '⚠️ Backend Mismatch Detected',
                    text: 'Frontend dan backend tidak match!',
                });
            }
            return false;
        }
        return true;
    } catch (e) {
        console.error('[API] Backend health check failed:', e);
        backendInfo.validated = false;
        return false;
    }
}
