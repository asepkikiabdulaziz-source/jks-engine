/**
 * JKS Engine - Authentication Manager
 * ====================================
 * Handles client-side authentication, token management, and permission checking.
 * 
 * Features:
 * - Token storage and retrieval from localStorage
 * - User profile management
 * - Permission checking
 * - Auto-logout on token expiry
 * - Depo switching for SUPERADMIN
 * 
 * Usage:
 *   const auth = new AuthManager();
 *   if (!auth.isAuthenticated()) {
 *       window.location.href = '/login.html';
 *   }
 */

class AuthManager {
    constructor() {
        this.TOKEN_KEY = 'auth_token';
        this.USER_KEY = 'user_profile';
        this.SELECTED_DEPO_KEY = 'selected_depo'; // For SUPERADMIN depo switching
    }

    // ========================================
    // TOKEN MANAGEMENT
    // ========================================

    /**
     * Get the stored JWT token
     * @returns {string|null} JWT token or null if not found
     */
    getToken() {
        return localStorage.getItem(this.TOKEN_KEY);
    }

    /**
     * Store JWT token
     * @param {string} token - JWT token to store
     */
    setToken(token) {
        localStorage.setItem(this.TOKEN_KEY, token);
    }

    /**
     * Remove JWT token (logout)
     */
    clearToken() {
        localStorage.removeItem(this.TOKEN_KEY);
    }

    // ========================================
    // USER PROFILE MANAGEMENT
    // ========================================

    /**
     * Get stored user profile
     * @returns {object|null} User profile object or null
     */
    getUser() {
        const userStr = localStorage.getItem(this.USER_KEY);
        if (!userStr) return null;
        
        try {
            return JSON.parse(userStr);
        } catch (e) {
            console.error('[AUTH] Error parsing user profile:', e);
            return null;
        }
    }

    /**
     * Store user profile
     * @param {object} user - User profile object
     */
    setUser(user) {
        localStorage.setItem(this.USER_KEY, JSON.stringify(user));
    }

    /**
     * Remove user profile
     */
    clearUser() {
        localStorage.removeItem(this.USER_KEY);
    }

    /**
     * Get user's full name
     * @returns {string} User's full name or "User"
     */
    getUserName() {
        const user = this.getUser();
        return user ? user.full_name : 'User';
    }

    /**
     * Get user's role
     * @returns {string|null} User role (ADMIN, MANAGER, SPV)
     */
    getUserRole() {
        const user = this.getUser();
        return user ? user.role : null;
    }

    /**
     * Get user's depo ID
     * For SUPERADMIN, returns currently selected depo (or user.depo_id if no selection)
     * @returns {string|null} Depo ID
     */
    getUserDepo() {
        const user = this.getUser();
        console.log('[AUTH] getUserDepo called, user:', user);

        if (!user) {
            console.log('[AUTH] No user found, returning null');
            return null;
        }

        // For SUPERADMIN/MANAGER, check if they've switched depo
        if (user.can_switch_depo || user.can_filter_depo) {
            const selectedDepo = this.getSelectedDepo();
            console.log('[AUTH] User can switch depo, selected depo:', selectedDepo, 'user depo:', user.depo_id);
            return selectedDepo || user.depo_id;
        }

        console.log('[AUTH] Returning user depo:', user.depo_id);
        return user.depo_id;
    }

    /**
     * Get user's region
     * For SUPERADMIN, returns currently selected region (or user.region if no selection)
     * @returns {string|null} Region name
     */
    getUserRegion() {
        const user = this.getUser();
        if (!user) return null;

        // For SUPERADMIN, check if they've switched region
        if (user.can_switch_region) {
            return this.getSelectedRegion() || user.region;
        }

        return user.region;
    }

    // ========================================
    // AUTHENTICATION STATUS
    // ========================================

    /**
     * Check if user is authenticated (has valid token)
     * @returns {boolean} True if authenticated, false otherwise
     */
    isAuthenticated() {
        const token = this.getToken();
        const user = this.getUser();
        
        if (!token || !user) {
            return false;
        }

        // TODO: Optionally decode JWT and check expiration
        // For now, we rely on backend to return 401 if token is expired
        
        return true;
    }

    /**
     * Refresh user profile from backend
     * Call this after page refresh to verify token is still valid
     * @returns {Promise<object>} User profile
     */
    async refreshUserProfile() {
        try {
            const response = await fetch('/api/auth/me', {
                headers: {
                    'Authorization': `Bearer ${this.getToken()}`
                }
            });

            if (!response.ok) {
                throw new Error('Token invalid or expired');
            }

            const user = await response.json();
            this.setUser(user);
            return user;

        } catch (error) {
            console.error('[AUTH] Failed to refresh user profile:', error);
            this.logout();
            throw error;
        }
    }

    // ========================================
    // PERMISSION CHECKING
    // ========================================

    /**
     * Check if user has a specific permission
     * @param {string} permission - Permission to check (e.g., "create", "delete")
     * @returns {boolean} True if user has permission
     */
    hasPermission(permission) {
        const user = this.getUser();
        if (!user || !user.permissions) {
            return false;
        }

        // Wildcard "*" grants all permissions
        if (user.permissions.includes('*')) {
            return true;
        }

        // Check for specific permission
        return user.permissions.includes(permission);
    }

    /**
     * Check if user has any of the specified permissions
     * @param {string[]} permissions - Array of permissions to check
     * @returns {boolean} True if user has at least one permission
     */
    hasAnyPermission(permissions) {
        return permissions.some(p => this.hasPermission(p));
    }

    /**
     * Check if user has all specified permissions
     * @param {string[]} permissions - Array of permissions to check
     * @returns {boolean} True if user has all permissions
     */
    hasAllPermissions(permissions) {
        return permissions.every(p => this.hasPermission(p));
    }

    /**
     * Check if user is SUPERADMIN
     * @returns {boolean} True if user is SUPERADMIN
     */
    isSuperAdmin() {
        const user = this.getUser();
        return user ? user.can_switch_depo : false;
    }

    // ========================================
    // DEPO SWITCHING (SUPERADMIN ONLY)
    // ========================================

    /**
     * Get currently selected depo (for SUPERADMIN/MANAGER)
     * @returns {string|null} Selected depo ID
     */
    getSelectedDepo() {
        return localStorage.getItem(this.SELECTED_DEPO_KEY);
    }

    /**
     * Set selected depo (SUPERADMIN/MANAGER)
     * @param {string} depoId - Depo ID to select
     */
    setSelectedDepo(depoId) {
        const user = this.getUser();
        if (user && (user.can_switch_depo || user.can_filter_depo)) {
            localStorage.setItem(this.SELECTED_DEPO_KEY, depoId);
            console.log('[AUTH] Switched depo to:', depoId);
        } else {
            console.warn('[AUTH] User cannot switch depos');
        }
    }

    /**
     * Clear selected depo
     */
    clearSelectedDepo() {
        localStorage.removeItem(this.SELECTED_DEPO_KEY);
    }

    /**
     * Get currently selected region (for SUPERADMIN)
     * @returns {string|null} Selected region name
     */
    getSelectedRegion() {
        return localStorage.getItem('selected_region');
    }

    /**
     * Set selected region (SUPERADMIN only)
     * @param {string} regionName - Region name to select
     */
    setSelectedRegion(regionName) {
        const user = this.getUser();
        if (user && user.can_switch_region) {
            localStorage.setItem('selected_region', regionName);
            console.log('[AUTH] Switched region to:', regionName);
        } else {
            console.warn('[AUTH] User cannot switch regions');
        }
    }

    /**
     * Clear selected region
     */
    clearSelectedRegion() {
        localStorage.removeItem('selected_region');
    }

    // ========================================
    // LOGOUT
    // ========================================

    /**
     * Logout user and redirect to login page
     * Clears all stored data
     */
    logout() {
        console.log('[AUTH] Logging out user');
        
        try {
            // Clear all stored data FIRST (before redirect)
            this.clearToken();
            this.clearUser();
            this.clearSelectedDepo();
            this.clearSelectedRegion();
            
            // Small delay to ensure localStorage is cleared
            setTimeout(() => {
                // Force redirect (use replace instead of href to prevent back button)
                window.location.replace('/login.html');
            }, 100);
        } catch (error) {
            console.error('[AUTH] Error during logout:', error);
            // Force redirect even if error
            window.location.replace('/login.html');
        }
    }

    // ========================================
    // UI HELPER METHODS
    // ========================================

    /**
     * Show/hide elements based on permissions
     * Add data-requires="permission" attribute to elements
     * Example: <button data-requires="create">Create Plan</button>
     */
    applyPermissions() {
        const elementsWithPermissions = document.querySelectorAll('[data-requires]');
        
        elementsWithPermissions.forEach(element => {
            const requiredPermission = element.getAttribute('data-requires');
            
            if (!this.hasPermission(requiredPermission)) {
                // Hide element if user doesn't have permission
                element.style.display = 'none';
            }
        });

        console.log(`[AUTH] Applied permissions to ${elementsWithPermissions.length} elements`);
    }

    /**
     * Display user info in header
     * @param {string} selector - CSS selector for header element
     */
    displayUserInfo(selector = '#user-info') {
        const user = this.getUser();
        if (!user) return;

        const element = document.querySelector(selector);
        if (!element) return;

        const regionName = this.getUserRegion();
        const depoId = this.getUserDepo();
        
        element.innerHTML = `
            <div class="flex items-center gap-3">
                ${user.can_switch_region ? `
                    <div class="flex items-center gap-2">
                        <span class="text-xs font-semibold text-zinc-600">Region:</span>
                        <select id="region-switcher" class="text-xs border border-zinc-300 rounded-xl px-3 py-1.5 bg-white text-zinc-700 hover:bg-zinc-50 focus:ring-2 focus:ring-zinc-300 outline-none min-w-[150px]">
                            <option value="${regionName}">${regionName}</option>
                        </select>
                    </div>
                ` : (regionName !== 'ALL' ? `
                    <span class="text-xs text-zinc-600">📍 ${regionName}</span>
                ` : '')}
                
                ${(user.can_switch_depo || user.can_filter_depo) ? `
                    <div class="flex items-center gap-2">
                        <span class="text-xs font-semibold text-zinc-600">Depo:</span>
                        <select id="depo-switcher" class="text-xs border border-zinc-300 rounded-xl px-3 py-1.5 bg-white text-zinc-700 hover:bg-zinc-50 focus:ring-2 focus:ring-zinc-300 outline-none min-w-[180px]">
                            <option value="${depoId}">${depoId}</option>
                        </select>
                    </div>
                ` : (depoId !== 'ALL' ? `
                    <span class="text-xs text-zinc-600">📍 ${depoId}</span>
                ` : '')}
                
                <div class="flex items-center gap-2">
                    <span class="text-sm font-semibold text-zinc-900">${user.full_name}</span>
                    <span class="text-xs bg-blue-100 text-blue-800 px-2 py-1 rounded-xl font-semibold">${user.role_level || user.role}</span>
                </div>
                <button id="logout-btn" class="text-xs bg-red-500 text-white px-3 py-1.5 rounded-xl hover:bg-red-600 font-semibold transition">
                    Logout
                </button>
            </div>
        `;

        // Attach logout handler
        const logoutBtn = document.getElementById('logout-btn');
        if (logoutBtn) {
            logoutBtn.addEventListener('click', () => this.logout());
        }

        // Attach region switcher handler (if SUPERADMIN)
        if (user.can_switch_region) {
            this.setupRegionSwitcher();
        }

        // Attach depo switcher handler (if SUPERADMIN/MANAGER)
        if (user.can_switch_depo || user.can_filter_depo) {
            this.setupDepoSwitcher();
        }
    }

    /**
     * Setup depo switcher for SUPERADMIN
     * Loads all depos and allows switching
     */
    async setupDepoSwitcher() {
        const switcher = document.getElementById('depo-switcher');
        if (!switcher) return;

        const user = this.getUser();
        const currentRegion = this.getUserRegion();
        const currentDepo = this.getUserDepo();

        try {
            // Load all depos (authenticated endpoint)
            const token = this.getToken();
            const response = await fetch('/api/depots', {
                headers: {
                    'Authorization': `Bearer ${token}`
                }
            });
            if (!response.ok) throw new Error('Failed to load depos');

            let depos = await response.json();
            
            // Filter depos by region (if not ALL)
            if (currentRegion && currentRegion !== 'ALL') {
                console.log('[AUTH] Filtering depos by region:', currentRegion);
                depos = depos.filter(d => d.region_name === currentRegion);
            }
            
            // Populate dropdown
            switcher.innerHTML = '';
            console.log('[AUTH] Current depo for switcher:', currentDepo, 'Region:', currentRegion);
            
            // Add "ALL" option if applicable (SUPERADMIN or MANAGER)
            if (user && (user.can_switch_depo || user.can_filter_depo)) {
                const allOption = document.createElement('option');
                allOption.value = 'ALL';
                allOption.textContent = currentRegion === 'ALL' ? 'ALL Depos' : `ALL in ${currentRegion}`;
                if (currentDepo === 'ALL') {
                    allOption.selected = true;
                }
                switcher.appendChild(allOption);
                
                // Add separator
                if (depos.length > 0) {
                    const separator = document.createElement('option');
                    separator.disabled = true;
                    separator.textContent = '───────────';
                    switcher.appendChild(separator);
                }
            }
            
            // Add specific depos
            let foundCurrent = (currentDepo === 'ALL');
            depos.forEach(depo => {
                const option = document.createElement('option');
                option.value = depo.depo_id;
                option.textContent = `${depo.depo_name}${currentRegion === 'ALL' ? ` (${depo.region_name})` : ''}`;
                
                // Mark as selected if this is the current depo
                if (depo.depo_id === currentDepo) {
                    option.selected = true;
                    foundCurrent = true;
                }
                
                switcher.appendChild(option);
            });
            
            // Fallback: if current depo not found in list and not "ALL", select first
            if (!foundCurrent && depos.length > 0) {
                console.warn('[AUTH] Current depo not found in list, selecting first depo');
                switcher.selectedIndex = (user && (user.can_switch_depo || user.can_filter_depo)) ? 2 : 0; // Skip ALL and separator
            }

            // Handle change
            switcher.addEventListener('change', (e) => {
                const newDepo = e.target.value;
                const oldDepo = this.getUserDepo();
                
                if (newDepo === oldDepo) return; // No change
                
                this.setSelectedDepo(newDepo);
                
                console.log(`[AUTH] Depo switched: ${oldDepo} -> ${newDepo}`);
                
                // Dispatch custom event for main.js to listen
                console.log('[AUTH] About to dispatch depo-changed event');
                window.dispatchEvent(new CustomEvent('depo-changed', {
                    detail: { depoId: newDepo, oldDepoId: oldDepo }
                }));

                console.log('[AUTH] Event depo-changed dispatched with detail:', { depoId: newDepo, oldDepoId: oldDepo });
            });

        } catch (error) {
            console.error('[AUTH] Error setting up depo switcher:', error);
        }
    }

    /**
     * Setup region switcher for SUPERADMIN
     * Loads all regions and allows switching
     */
    async setupRegionSwitcher() {
        const switcher = document.getElementById('region-switcher');
        if (!switcher) return;

        try {
            // Load all regions (authenticated endpoint)
            const token = this.getToken();
            if (!token) {
                console.warn('[AUTH] No token available for region switcher');
                return;
            }
            
            const response = await fetch('/api/auth/regions', {
                headers: {
                    'Authorization': `Bearer ${token}`,
                    'Content-Type': 'application/json'
                }
            });
            
            if (!response.ok) {
                const errorText = await response.text();
                console.error('[AUTH] Failed to load regions:', response.status, errorText);
                throw new Error(`Failed to load regions: ${response.status} ${errorText}`);
            }

            const data = await response.json();
            if (!data || data.status !== 'success') {
                console.error('[AUTH] Invalid regions response:', data);
                throw new Error('Invalid regions response format');
            }
            
            const regions = data.regions || [];
            
            // Populate dropdown
            switcher.innerHTML = '';
            const currentRegion = this.getUserRegion();
            console.log('[AUTH] Current region for switcher:', currentRegion);
            
            // Add "ALL" option first
            const allOption = document.createElement('option');
            allOption.value = 'ALL';
            allOption.textContent = 'ALL Regions';
            if (currentRegion === 'ALL') {
                allOption.selected = true;
            }
            switcher.appendChild(allOption);
            
            // Add separator
            const separator = document.createElement('option');
            separator.disabled = true;
            separator.textContent = '───────────';
            switcher.appendChild(separator);
            
            // Add specific regions
            let foundCurrent = (currentRegion === 'ALL');
            regions.forEach(region => {
                const option = document.createElement('option');
                option.value = region.region_name;
                option.textContent = `${region.region_name} (${region.depo_count} depos)`;
                
                // Mark as selected if this is the current region
                if (region.region_name === currentRegion) {
                    option.selected = true;
                    foundCurrent = true;
                }
                
                switcher.appendChild(option);
            });

            // Handle change
            switcher.addEventListener('change', (e) => {
                const newRegion = e.target.value;
                const oldRegion = this.getUserRegion();
                
                if (newRegion === oldRegion) return; // No change
                
                this.setSelectedRegion(newRegion);
                
                console.log(`[AUTH] Region switched: ${oldRegion} -> ${newRegion}`);
                
                // Clear selected depo (because region changed)
                this.clearSelectedDepo();
                
                // Dispatch custom event for main.js to listen
                window.dispatchEvent(new CustomEvent('region-changed', {
                    detail: { regionName: newRegion, oldRegionName: oldRegion }
                }));
                
                // Refresh depo switcher with new region
                this.setupDepoSwitcher();
            });

        } catch (error) {
            console.error('[AUTH] Error setting up region switcher:', error);
            // Show user-friendly error message
            const errorMsg = error.message || 'Failed to load regions';
            console.warn(`[AUTH] Region switcher disabled: ${errorMsg}`);
            // Don't throw - just disable region switcher gracefully
            if (switcher) {
                switcher.disabled = true;
                switcher.title = `Region switcher unavailable: ${errorMsg}`;
            }
        }
    }
}

// ========================================
// GLOBAL INSTANCE
// ========================================

// Create global auth instance
const auth = new AuthManager();

// Export for ES6 modules (if needed)
if (typeof module !== 'undefined' && module.exports) {
    module.exports = AuthManager;
}

