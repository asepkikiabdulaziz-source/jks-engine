// HTML escaping utility moved to utils.js
import './auth.js'; // Ensure auth is loaded and attached to window
import { checkBackendHealth } from './js/api.js';
import {
    escapeHtml,
    valOrNull,
    getColor,
    formatKelurahanCell,
    getSalesDisplayName,
    loadSlotAssignments
} from './js/utils.js';

// Since this is now a module, we must ensure global libraries are available or assume they are on window (Leaflet, Swal, etc)
// window.L, window.Swal are fine.

// =======================================================
// --- GLOBAL VARIABLES & INIT ---------------------------
// =======================================================
let globalData = [], allDepots = [], availableRoles = [];
let currentDepoId = null;
let currentPlanId = null;
let hasUnsavedChanges = false;

// CRITICAL: Initialize window.globalData for map-view.js compatibility
// map-view.js accesses window.globalData, so we need to keep it in sync
if (typeof window !== 'undefined') {
    window.globalData = [];
    window.currentPlanId = null;
}
let adjustmentChanges = []; // Track all changes for batch save
let eventListenersInitialized = false; // Prevent duplicate event listeners

// CRITICAL: Expose functions to window early (before DOMContentLoaded)
// This ensures they're available for inline handlers and event listeners
if (typeof window !== 'undefined') {
    // These will be defined later, but we create placeholders to prevent ReferenceError
    window.onTeamStrategyChange = function (selectEl) {
        // This will be replaced when the actual function is defined
        console.warn('[TEAM-CONFIG] onTeamStrategyChange called before function is loaded');
    };
    window.onTeamBalanceChange = function (inputEl) {
        // This will be replaced when the actual function is defined
        console.warn('[TEAM-CONFIG] onTeamBalanceChange called before function is loaded');
    };

    // Preview/Staging functions - expose early (will be defined later in file)
    // Note: showKecamatanDetail and toggleRawDataTable are defined before generateGroupingSummary
    // to ensure they're available when HTML is generated
}

document.addEventListener('DOMContentLoaded', async () => {
    const dateInput = document.getElementById('inp_date');
    if (dateInput) dateInput.valueAsDate = new Date();

    // Validate backend match BEFORE doing anything else
    if (typeof checkBackendHealth === 'function') {
        const backendValid = await checkBackendHealth();
        if (!backendValid) {
            console.error('[DASHBOARD] Backend validation failed - stopping initialization');
            // Don't proceed if backend doesn't match
            return;
        }
    }

    checkHealth();
    loadMetadata();

    // AUTO-LOAD LAST PLAN jika ada di localStorage
    tryAutoLoadLastPlan();

    // App Launcher populated via portal.html, optional here
    // initAppLauncher(); // REMOVED: Undefined function

    // Load engine version and setup UI based on user role
    loadEngineVersionAndSetupUI();
});

// Warn user before leaving with unsaved changes
window.addEventListener('beforeunload', (e) => {
    if (hasUnsavedChanges) {
        e.preventDefault();
        e.returnValue = '';
    }
});

// =======================================================
// --- UNSAVED CHANGES MANAGEMENT ------------------------
// =======================================================

function showUnsavedBanner() {
    const banner = document.getElementById('unsaved-changes-banner');
    const countSpan = document.getElementById('unsaved-count');
    if (banner && countSpan) {
        countSpan.textContent = adjustmentChanges.length;
        banner.classList.remove('hidden');
    }

    // Disable submit button if exists
    updateSubmitButtonState();
}

function hideUnsavedBanner() {
    const banner = document.getElementById('unsaved-changes-banner');
    if (banner) {
        banner.classList.add('hidden');
    }

    // Re-enable submit button
    updateSubmitButtonState();
}

function updateSubmitButtonState() {
    // Disable/enable submit plan button based on unsaved changes
    const submitBtns = document.querySelectorAll('[onclick*="submitPlan"]');
    submitBtns.forEach(btn => {
        if (hasUnsavedChanges) {
            btn.disabled = true;
            btn.classList.add('opacity-50', 'cursor-not-allowed');
            btn.title = 'Save adjustments first before submitting';
        } else {
            btn.disabled = false;
            btn.classList.remove('opacity-50', 'cursor-not-allowed');
            btn.title = '';
        }
    });
}

async function discardAdjustments() {
    if (!hasUnsavedChanges) return;

    const result = await Swal.fire({
        title: '⚠️ Discard Changes?',
        html: `All <b>${adjustmentChanges.length}</b> unsaved adjustments will be lost.<br>This cannot be undone.`,
        icon: 'warning',
        showCancelButton: true,
        confirmButtonColor: '#6b7280',
        cancelButtonColor: '#3b82f6',
        confirmButtonText: 'Yes, Discard',
        cancelButtonText: 'Cancel'
    });

    if (!result.isConfirmed) return;

    // Reload data from database
    Swal.fire({
        title: 'Reloading...',
        text: 'Fetching original data from database...',
        allowOutsideClick: false,
        didOpen: () => Swal.showLoading()
    });

    const reloaded = await reloadPlanData(currentPlanId);

    if (reloaded) {
        // Reset state
        hasUnsavedChanges = false;
        adjustmentChanges = [];
        hideUnsavedBanner();

        Swal.fire({
            title: 'Discarded!',
            text: 'All changes reverted to saved state.',
            icon: 'success',
            timer: 2000
        });
    } else {
        Swal.fire('Error', 'Failed to reload data from database.', 'error');
    }
}

async function saveAdjustments() {
    if (!hasUnsavedChanges || adjustmentChanges.length === 0) {
        return Swal.fire('Info', 'No unsaved changes to save.', 'info');
    }

    Swal.fire({
        title: 'Saving...',
        text: `Saving ${adjustmentChanges.length} adjustment(s) to database...`,
        allowOutsideClick: false,
        didOpen: () => Swal.showLoading()
    });

    try {
        const res = await authenticatedFetch(`${API_URL}/api/save-adjustments`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({
                plan_id: currentPlanId,
                adjustments: adjustmentChanges
            })
        });

        const json = await res.json();

        if (res.ok) {
            // Reset state
            hasUnsavedChanges = false;
            adjustmentChanges = [];
            hideUnsavedBanner();

            Swal.fire({
                title: '✅ Saved!',
                text: json.message || 'All adjustments saved successfully.',
                icon: 'success',
                timer: 2000
            });
        } else {
            throw new Error(json.detail || 'Failed to save adjustments');
        }
    } catch (err) {
        Swal.fire('Error', err.message, 'error');
    }
}

// =======================================================
// --- NAVIGATION ----------------------------------------
// =======================================================

function toggleMapMenu() {
    const submenu = document.getElementById('map-submenu');
    const chevron = document.getElementById('map-chevron');
    submenu.classList.toggle('hidden');
    chevron.classList.toggle('rotate-180');
}

function switchTab(id) {
    document.querySelectorAll('section').forEach(el => el.classList.add('hidden'));
    document.getElementById('view-' + id).classList.remove('hidden');
    document.querySelectorAll('.sidebar-item').forEach(el => el.classList.remove('active', 'bg-slate-800', 'border-blue-500', 'text-white'));
    document.getElementById('menu-' + id).classList.add('active');

    // Manage global info bar visibility
    const globalInfo = document.getElementById('global-plan-info');
    if (globalInfo && currentPlanId) {
        // Hide global info bar in map view (karena sudah ada detail panel lengkap)
        // Show di matrix dan bulk view
        if (id === 'map') {
            globalInfo.classList.add('hidden');
        } else {
            globalInfo.classList.remove('hidden');
        }
    }

    if (id === 'map') {
        // Initialize map first (async)
        (async () => {
            try {
                await initMap();
                console.log('[SWITCH-TAB] Map initialized');

                // Force map resize immediately (optimized: removed delay)
                if (map) {
                    map.invalidateSize();
                    console.log('[SWITCH-TAB] Map size invalidated');
                }

                // Load plans list if depo is selected
                if (currentDepoId) {
                    loadPlansList(currentDepoId).catch(err => {
                        console.error('Error loading plans list in map view:', err);
                    });
                }

                // Check if detail panel should be visible
                const detailPanel = document.getElementById('plan-detail-panel');
                if (detailPanel && currentPlanId && globalData.length > 0) {
                    // Panel should be visible if we have an active plan
                    if (detailPanel.classList.contains('hidden')) {
                        // Re-fetch and show plan detail
                        refreshDetailPanel();
                    }
                }

                // Render immediately after map initialization (reduced delay for better responsiveness)
                // Use requestAnimationFrame for smoother rendering
                requestAnimationFrame(async () => {
                    if (map) {
                        map.invalidateSize();
                        updateMapSlicers();

                        // Check if we have data to render
                        if (window.globalData && window.globalData.length > 0) {
                            console.log('[SWITCH-TAB] Rendering map with', window.globalData.length, 'stores');
                            await renderMap();
                        } else {
                            console.log('[SWITCH-TAB] No plan data loaded yet. Map initialized but empty.');
                            // At least ensure map is visible even without data
                            if (map) {
                                map.setView([-6.9, 107.6], 10); // Default view for Indonesia
                            }
                        }
                        renderMatrix();
                    } else {
                        console.warn('[SWITCH-TAB] Map not initialized yet');
                    }
                });
            } catch (error) {
                console.error('[SWITCH-TAB] Error initializing map:', error);
            }
        })();
    }
    if (id === 'bulk') {
        updateBulkSelectors();
        renderMatrix();
    }
    if (id === 'matrix') {
        switchMatrixView('sales');
    }
    if (id === 'salesman') {
        // Load salesman list when switching to salesman tab
        // Function is defined in dashboard.html as window.loadSalesmanList
        if (typeof window.loadSalesmanList === 'function') {
            window.loadSalesmanList();
        } else {
            // Fallback: try to call directly (might be defined later)
            setTimeout(() => {
                if (typeof window.loadSalesmanList === 'function') {
                    window.loadSalesmanList();
                } else {
                    console.error('[DASHBOARD] loadSalesmanList function not found');
                }
            }, 100);
        }
    }
    if (id === 'customer') {
        // Load customer list when switching to customer tab
        if (typeof window.loadCustomerList === 'function') {
            window.loadCustomerList();
        } else {
            setTimeout(() => {
                if (typeof window.loadCustomerList === 'function') {
                    window.loadCustomerList();
                } else {
                    console.error('[DASHBOARD] loadCustomerList function not found');
                }
            }, 100);
        }
    }
    if (id === 'config') {
        // Load planning summaries when switching to planning tab
        // Use setTimeout to ensure DOM is ready and tab is visible
        setTimeout(() => {
            const depoId = auth.getUserDepo();
            if (depoId && depoId !== 'ALL') {
                console.log('[PLANNING] Loading summaries for depo:', depoId);
                // Load both summaries
                if (typeof window.loadPlanningCustomerSummary === 'function') {
                    window.loadPlanningCustomerSummary(depoId);
                } else {
                    console.warn('[PLANNING] loadPlanningCustomerSummary function not found');
                }
                if (typeof window.loadPlanningDivisionTopSummary === 'function') {
                    // Pass currentPlanId if available
                    window.loadPlanningDivisionTopSummary(depoId, currentPlanId || null);
                } else {
                    console.warn('[PLANNING] loadPlanningDivisionTopSummary function not found');
                }
            } else {
                console.log('[PLANNING] No valid depo ID, skipping summary load. Current depoId:', depoId);
            }
        }, 300);
    }
}


async function refreshDetailPanel() {
    if (!currentPlanId || !currentDepoId) return;

    try {
        const plansRes = await authenticatedFetch(`${API_URL}/api/plans?depo_id=${currentDepoId}`);
        const plansJson = await plansRes.json();
        const planDetail = plansJson.plans.find(p => p.id === currentPlanId);
        if (planDetail) {
            showDetailPanel(planDetail);
        }
    } catch (err) {
        console.error('Failed to refresh detail panel:', err);
    }
}

// =======================================================
// --- DATA LOADING --------------------------------------
// =======================================================

async function loadMetadata() {
    try {
        const res = await authenticatedFetch(`${API_URL}/api/get-metadata`);
        if (!res.ok) throw new Error(`Status: ${res.status}`);
        const data = await res.json();
        allDepots = data.depots || [];

        // All users now use header switcher for filters
        const user = auth.getUser();
        if (user) {
            handleSuperAdminFilters();
        }
    } catch (e) {
        console.error("Metadata Error:", e);
        // Silent fail - don't show popup modal
    }
}

// =======================================================
// --- ROLE-BASED FILTER HANDLER -------------------------
// =======================================================
function handleSuperAdminFilters() {
    const user = auth.getUser();
    if (!user) {
        // Retry jika user belum ready (optimized: reduced from 500ms to 200ms)
        setTimeout(() => handleSuperAdminFilters(), 200);
        return;
    }

    console.log('[FILTER] Setting up filters for role:', user.role);
    console.log('[FILTER] All filters now use header switcher only');

    // Wait for header switcher to be populated, then load data
    // Use retry mechanism untuk memastikan header switcher sudah ready
    let retryCount = 0;
    const maxRetries = 5;
    const checkAndLoad = () => {
        const currentDepo = auth.getUserDepo();
        console.log(`[FILTER] Header switcher check - Depo: ${currentDepo} (Attempt ${retryCount + 1})`);

        if (currentDepo && currentDepo !== 'ALL') {
            console.log('[FILTER] Calling onDepoChange with depo:', currentDepo);
            onDepoChange(currentDepo).catch(err => {
                console.error('[FILTER] Error in onDepoChange:', err);
            });
        } else if (retryCount < maxRetries) {
            retryCount++;
            setTimeout(checkAndLoad, 300); // Optimized: reduced from 500ms to 300ms
        } else {
            console.log('[FILTER] Depo is ALL or not ready after retries, waiting for user to select specific depo');
            // Ensure generate button is disabled if no valid depo is selected
            const btn = document.getElementById('btn-generate');
            if (btn) {
                btn.disabled = true;
                btn.classList.add('opacity-50', 'cursor-not-allowed');
                btn.title = 'Pilih Depo terlebih dahulu';
            }
        }
    };

    setTimeout(checkAndLoad, 500);

    // Listen for header switcher changes
    // Only attach once to prevent duplicate listeners
    if (!eventListenersInitialized) {
        window.addEventListener('depo-changed', (e) => {
            console.log('[FILTER] Depo changed via header switcher:', e.detail);
            const newDepo = e.detail.depoId;

            if (newDepo && newDepo !== 'ALL') {
                onDepoChange(newDepo);
            } else {
                currentDepoId = null;
                globalData = [];
                window.globalData = []; // CRITICAL: Clear window.globalData too
                updateDataStatusBadge(0);
            }
        });

        window.addEventListener('region-changed', (e) => {
            console.log('[FILTER] Region changed via header switcher:', e.detail);
            // Clear depo selection when region changes
            currentDepoId = null;
            globalData = [];
            window.globalData = []; // CRITICAL: Clear window.globalData too
            updateDataStatusBadge(0);

            // load_plan_selector removed - plan loading now only in map view
        });

        eventListenersInitialized = true;
        console.log('[FILTER] Event listeners initialized');
    }
}

// REMOVED: populateRegions() and filterDepotList() functions
// All filters now use header switcher only (auth.getUserDepo(), auth.getUserRegion())

function updateDataStatusBadge(storeCount) {
    const badge = document.getElementById('data-status-badge');
    const btn = document.getElementById('btn-generate');
    if (!badge) return;
    if (storeCount === 0 || storeCount == null) {
        badge.className = "rounded-xl border border-zinc-300 bg-white px-3 py-1.5 text-zinc-500 text-xs font-semibold flex items-center gap-2";
        badge.innerHTML = '<i class="fas fa-circle text-[8px]"></i> Menunggu Depo...';
        if (btn) {
            btn.disabled = true;
            btn.classList.add('opacity-50', 'cursor-not-allowed');
        }
    } else {
        badge.className = "rounded-xl border border-green-200 bg-green-50 px-3 py-1.5 text-green-700 text-xs font-semibold flex items-center gap-2";
        badge.innerHTML = `<i class="fas fa-check-circle"></i> Ready (${storeCount} Toko)`;
        if (btn) {
            btn.disabled = false;
            btn.classList.remove('opacity-50', 'cursor-not-allowed');
        }
    }
}
window.updateDataStatusBadge = updateDataStatusBadge;

async function onDepoChange(depoIdOverride = null) {
    // Selalu ambil dari header switcher (auth.getUserDepo())
    // depoIdOverride hanya untuk backward compatibility
    let depoId = depoIdOverride || auth.getUserDepo();

    // Validasi: depo_id harus spesifik
    if (!depoId || depoId === '' || depoId === 'ALL') {
        console.log('[onDepoChange] Depo belum dipilih atau masih ALL');
        currentDepoId = null;

        const badge = document.getElementById('data-status-badge');
        const btn = document.getElementById('btn-generate');

        if (badge) {
            badge.className = "px-3 py-1 bg-gray-100 text-gray-500 rounded text-xs font-bold";
            badge.innerText = "Belum Pilih Depo";
        }
        if (btn) {
            btn.disabled = true;
            btn.classList.add('opacity-50');
        }

        // Clear data
        globalData = [];
        window.globalData = []; // CRITICAL: Clear window.globalData too
        updateDataStatusBadge(0);

        // load_plan_selector removed - plan loading now only in map view
        return;
    }

    // Reset team config refresh tracking if depo actually changed
    if (currentDepoId !== depoId) {
        lastRefreshedDepoId = null;
    }

    currentDepoId = depoId;
    console.log('[onDepoChange] Current depo ID:', currentDepoId);

    const badge = document.getElementById('data-status-badge');
    const teamBox = document.getElementById('team-container');
    const btn = document.getElementById('btn-generate');

    // 1. Reset State jika tidak ada Depo dipilih atau depo = "ALL"
    if (!currentDepoId || currentDepoId === 'ALL') {
        badge.className = "px-3 py-1 bg-gray-100 text-gray-500 rounded text-xs font-bold";
        badge.innerText = "Belum Pilih Depo";
        btn.disabled = true;
        btn.classList.add('opacity-50');

        // Reset Koordinat Global
        window.currentDepoLat = null;
        window.currentDepoLon = null;

        // load_plan_selector removed - plan loading now only in map view
        return;
    }

    // 2. STRICT COORDINATE LOOKUP
    // Kita cari object depo dari list yang sudah di-load sebelumnya
    const selectedDepo = allDepots.find(d => d.depo_id == currentDepoId);

    if (selectedDepo) {
        // MODE GALAK: Kita hanya mau baca kolom 'latitude' dan 'longitude'.
        // Tidak ada fallback ke 'lat', 'Lat', dll. Database harus benar!
        window.currentDepoLat = selectedDepo.lat;
        window.currentDepoLon = selectedDepo.lon;

        // Validasi Galak
        if (window.currentDepoLat === undefined || window.currentDepoLat === null ||
            window.currentDepoLon === undefined || window.currentDepoLon === null) {

            console.error("🚨 DATA ERROR: Kolom 'latitude' atau 'longitude' TIDAK DITEMUKAN atau NULL di object depo ini:", selectedDepo);
            Swal.fire({
                title: 'Data Error',
                text: `Depo ${selectedDepo.depo_name} tidak memiliki data 'latitude' & 'longitude' yang valid di Database. Peta tidak akan akurat!`,
                icon: 'error'
            });
        } else {
            console.log("✅ Depo Coordinates Locked:", window.currentDepoLat, window.currentDepoLon);
        }
    }

    // 3. Fetch Metadata (Cek jumlah toko & Role)
    try {
        badge.innerHTML = '<i class="fas fa-circle-notch fa-spin"></i> Checking...';

        const res = await authenticatedFetch(`${API_URL}/api/get-metadata?depo_id=${currentDepoId}`);
        if (!res.ok) throw new Error("Gagal mengambil metadata depo");

        const data = await res.json();
        availableRoles = data.roles;

        if (data.store_count > 0) {
            badge.className = "px-3 py-1 bg-green-100 text-green-700 rounded text-xs font-bold border border-green-200";
            badge.innerHTML = `<i class="fas fa-check-circle"></i> Ready (${data.store_count} Toko)`;
            btn.disabled = false;
            btn.classList.remove('opacity-50');

            // Auto-load team config from active salesman
            refreshTeamConfig();

        } else {
            badge.className = "px-3 py-1 bg-red-100 text-red-700 rounded text-xs font-bold border border-red-200";
            badge.innerHTML = `<i class="fas fa-exclamation-triangle"></i> Data Kosong`;
            btn.disabled = true;
            btn.classList.add('opacity-50');
            teamBox.innerHTML = `<div class="text-center p-4 text-red-500 bg-red-50 rounded text-sm">Data Toko Kosong. Harap Upload Excel.</div>`;
            document.getElementById('upload-panel').classList.remove('hidden');
        }

        // 3.5 Check permissions - disable generate button for read-only users
        const user = auth.getUser();
        if (btn && user && user.permissions) {
            const canCreate =
                user.permissions.includes('plan.create') ||
                user.permissions.includes('create') || // legacy
                user.permissions.includes('*');

            if (!canCreate) {
                btn.disabled = true;
                btn.classList.add('opacity-50', 'cursor-not-allowed');
                btn.title = 'Anda hanya memiliki akses read-only. Tidak dapat membuat plan baru.';
                console.log('[PERMISSION] Generate button disabled - user has no create permission');
            } else if (data.store_count > 0) {
                // Only enable if user has permission AND data exists
                btn.disabled = false;
                btn.classList.remove('opacity-50', 'cursor-not-allowed');
                btn.title = '';
            }
        }

        // 4. Load daftar Plans untuk depo ini
        await loadPlansList(currentDepoId);

    } catch (e) {
        console.error(e);
        badge.className = "px-3 py-1 bg-red-100 text-red-700 rounded text-xs font-bold";
        badge.innerText = "Error Check";
        // Silent fail - don't show popup modal
    }
}

async function loadPlansList(depoId) {
    if (!depoId) {
        console.warn('[loadPlansList] No depoId provided, skipping');
        return;
    }

    try {
        console.log(`[loadPlansList] Loading plans for depo: ${depoId}`);
        const res = await authenticatedFetch(`${API_URL}/api/plans?depo_id=${depoId}`);
        const json = await res.json();

        console.log(`[loadPlansList] API response:`, { ok: res.ok, plansCount: json.plans?.length || 0 });

        // Update all plan selectors (map, matrix, bulk)
        const selectors = [
            document.getElementById('map_plan_selector'),      // Map view
            document.getElementById('matrix_plan_selector'),   // Matrix view
            document.getElementById('bulk_plan_selector')      // Bulk view
        ];

        selectors.forEach((selector, index) => {
            if (!selector) {
                console.warn(`[loadPlansList] Selector ${index} not found`);
                return;
            }

            // All view selectors use same empty text
            const emptyText = '-- No Plan Loaded --';

            selector.innerHTML = `<option value="">${emptyText}</option>`;

            if (res.ok && json.plans && json.plans.length > 0) {
                // Filter out archived plans (defense in depth - backend should already filter)
                const activePlans = json.plans.filter(p => p.status !== 'archived');

                console.log(`[loadPlansList] Active plans (non-archived): ${activePlans.length}`);

                // Group by status
                const drafts = activePlans.filter(p => p.status === 'draft');
                const submitted = activePlans.filter(p => p.status === 'submitted');
                const optimized = activePlans.filter(p => p.status === 'optimized');

                // Add drafts group
                if (drafts.length > 0) {
                    const draftGroup = document.createElement('optgroup');
                    draftGroup.label = '📝 DRAFTS';
                    drafts.forEach(p => {
                        const optionText = `${p.plan_name} (${p.teams?.length || 0} teams, ${p.store_count || 0} toko)`;
                        const option = new Option(optionText, p.id);
                        draftGroup.appendChild(option);
                    });
                    selector.appendChild(draftGroup);
                }

                // Add optimized group
                if (optimized.length > 0) {
                    const optimizedGroup = document.createElement('optgroup');
                    optimizedGroup.label = '⚡ OPTIMIZED';
                    optimized.forEach(p => {
                        const optionText = `${p.plan_name} (${p.teams?.length || 0} teams, ${p.store_count || 0} toko)`;
                        const option = new Option(optionText, p.id);
                        optimizedGroup.appendChild(option);
                    });
                    selector.appendChild(optimizedGroup);
                }

                // Add submitted group
                if (submitted.length > 0) {
                    const submittedGroup = document.createElement('optgroup');
                    submittedGroup.label = '✅ SUBMITTED';
                    submitted.forEach(p => {
                        const optionText = `${p.plan_name} [PRODUCTION]`;
                        const option = new Option(optionText, p.id);
                        submittedGroup.appendChild(option);
                    });
                    selector.appendChild(submittedGroup);
                }

                console.log(`[loadPlansList] Populated selector ${index} with ${drafts.length} drafts, ${optimized.length} optimized, ${submitted.length} submitted`);
            } else {
                console.log(`[loadPlansList] No plans found or API error`);
            }
        });

        console.log(`✅ Loaded ${json.plans?.length || 0} plans for all selectors`);
    } catch (err) {
        console.error('[loadPlansList] Error loading plans list:', err);
    }
}

// Sync all plan selectors to same value
function syncPlanSelectors(planId) {
    const selectors = [
        document.getElementById('load_plan_selector'),
        document.getElementById('map_plan_selector'),
        document.getElementById('matrix_plan_selector'),
        document.getElementById('bulk_plan_selector')
    ];

    selectors.forEach(sel => {
        if (sel) sel.value = planId || '';
    });
}

// Quick load plan from any view
async function quickLoadPlan(planIdParam) {
    // Get plan ID from parameter (passed explicitly from onchange handler)
    // Tujuan: Mendukung 3 selector berbeda (map/matrix/bulk) yang bisa memicu load plan
    // Solusi: HTML mengirim this.value sebagai parameter, bukan bergantung pada event global
    const planId = planIdParam || '';

    // Sync all other selectors
    syncPlanSelectors(planId);

    // Show/hide delete button in map view
    const mapDeleteBtn = document.getElementById('map-delete-plan-btn');
    if (mapDeleteBtn) {
        if (planId) {
            mapDeleteBtn.classList.remove('hidden');
        } else {
            mapDeleteBtn.classList.add('hidden');
        }
    }

    if (!planId) {
        // Reset
        globalData = [];
        window.globalData = []; // CRITICAL: Clear window.globalData too
        currentPlanId = null;
        window.currentPlanId = null;
        localStorage.removeItem('lastPlanId');
        hideDetailPanel();
        console.log('Plan cleared');
        return;
    }

    // Load plan (same as onLoadPlanSelect but without switching tab)
    Swal.fire({ title: 'Loading Plan...', didOpen: () => Swal.showLoading() });

    try {
        // Get plan details
        const plansRes = await authenticatedFetch(`${API_URL}/api/plans?depo_id=${currentDepoId}`);
        const plansJson = await plansRes.json();
        const planDetail = plansJson.plans.find(p => p.id === planId);

        // Load route data
        const res = await authenticatedFetch(`${API_URL}/api/get-plan-data/${planId}`);
        const json = await res.json();

        if (res.ok && json.data) {
            globalData = json.data;
            window.globalData = json.data; // CRITICAL: Expose to window for map-view.js
            currentPlanId = planId;
            window.currentPlanId = planId; // Also expose currentPlanId

            localStorage.setItem('lastPlanId', planId);
            localStorage.setItem('lastDepoId', currentDepoId);

            // Load slot assignments for visualization
            // Load slot assignments for visualization (optional - fails gracefully if table doesn't exist)
            try {
                if (typeof loadSlotAssignments === 'function') {
                    await loadSlotAssignments(planId);
                }
            } catch (err) {
                console.warn('Failed to load slot assignments:', err);
                // Continue anyway - assignments are optional
            }

            Swal.close();

            // Show detail panel
            if (planDetail) {
                showDetailPanel(planDetail);
            }

            // Reload Division Summary with plan_id (if in planning tab)
            if (typeof window.loadPlanningDivisionTopSummary === 'function') {
                const configSection = document.getElementById('view-config');
                if (configSection && !configSection.classList.contains('hidden')) {
                    window.loadPlanningDivisionTopSummary(currentDepoId, planId);
                }
            }

            // Show delete button in map view
            const mapDeleteBtn = document.getElementById('map-delete-plan-btn');
            if (mapDeleteBtn) {
                mapDeleteBtn.classList.remove('hidden');
            }

            // Re-render current view
            const currentView = document.querySelector('section:not(.hidden)');
            if (currentView) {
                if (currentView.id === 'view-map') {
                    updateMapSlicers();
                    renderMap();
                    renderMatrix();
                } else if (currentView.id === 'view-matrix') {
                    renderMatrix();
                } else if (currentView.id === 'view-bulk') {
                    updateBulkSelectors();
                    renderMatrix();
                }
            }

            window.mapDataMode = 'plan';
            window.globalDataNotInPlan = [];
            const dsSelect = document.getElementById('map_data_source');
            if (dsSelect) dsSelect.value = 'plan';
            const notInPlanWrap = document.getElementById('map_show_not_in_plan_wrapper');
            if (notInPlanWrap) notInPlanWrap.classList.remove('hidden');

            console.log(`✅ Quick loaded plan ${planId} with ${globalData.length} stores`);
        } else {
            throw new Error('Failed to load plan data');
        }
    } catch (err) {
        Swal.fire('Error', 'Gagal memuat plan: ' + err.message, 'error');
        console.error('Load plan error:', err);
    }
}

/** Load all master stores for depo (untuk Map: opsi Master / toko tidak masuk plan). */
async function loadStoresMaster(depoId) {
    if (!depoId) return [];
    const res = await authenticatedFetch(`${API_URL}/api/stores-master?depo_id=${encodeURIComponent(depoId)}`);
    const json = await res.json();
    if (!res.ok || !json.data) return [];
    return json.data;
}

/** Normalize master store row ke bentuk mirip plan data agar map bisa render. */
function normalizeMasterRowForMap(r) {
    return {
        customer_code: r.customer_code,
        customer_name: r.customer_name || r.customer_code,
        latitude: r.latitude,
        longitude: r.longitude,
        role_type: r.div_sls,
        kelurahan: r.kelurahan,
        kecamatan: r.kecamatan,
        Sales_Name: '—',
        Hari: '—',
        Visit_Ganjil: true,
        Visit_Genap: true,
        Urutan_Ganjil: 0,
        Urutan_Genap: 0,
        plan_id: null
    };
}

async function onMapDataSourceChange(value) {
    if (!currentDepoId) return;
    window.mapDataMode = value || 'plan';
    if (value === 'master') {
        const rows = await loadStoresMaster(currentDepoId);
        const normalized = rows.map(normalizeMasterRowForMap);
        globalData = normalized;
        window.globalData = normalized;
        window.globalDataNotInPlan = [];
        const cb = document.getElementById('map_show_not_in_plan');
        if (cb) cb.checked = false;
        const notInPlanWrap = document.getElementById('map_show_not_in_plan_wrapper');
        if (notInPlanWrap) notInPlanWrap.classList.add('hidden');
        if (typeof updateMapSlicers === 'function') updateMapSlicers();
        if (typeof renderMap === 'function') renderMap();
        const statsEl = document.getElementById('map-stats');
        if (statsEl) statsEl.innerText = `Total Visit: ${normalized.length} (Master)`;
    } else {
        if (currentPlanId) {
            await quickLoadPlan(currentPlanId);
        } else {
            globalData = [];
            window.globalData = [];
            window.globalDataNotInPlan = [];
            if (typeof renderMap === 'function') renderMap();
        }
        const notInPlanWrap = document.getElementById('map_show_not_in_plan_wrapper');
        if (notInPlanWrap && currentPlanId) notInPlanWrap.classList.remove('hidden');
        else if (notInPlanWrap) notInPlanWrap.classList.add('hidden');
    }
}

async function onMapShowNotInPlanChange(checked) {
    window.globalDataNotInPlan = [];
    if (checked && currentDepoId) {
        const planCodes = new Set((window.globalData || []).map(r => String(r.customer_code)));
        const masterRows = await loadStoresMaster(currentDepoId);
        const notInPlan = masterRows.filter(r => !planCodes.has(String(r.customer_code)));
        window.globalDataNotInPlan = notInPlan.map(normalizeMasterRowForMap);
    }
    if (typeof renderMap === 'function') renderMap();
}

async function refreshPlansList() {
    if (!currentDepoId) {
        return Swal.fire('Info', 'Pilih depo dulu sebelum refresh plans.', 'info');
    }
    await loadPlansList(currentDepoId);
    // Modal removed: User dapat melihat perubahan langsung di dropdown, tidak perlu notifikasi
}

// Function removed: onLoadPlanSelect() - load_plan_selector section has been removed
// Plan loading is now only available in map view (map_plan_selector) via quickLoadPlan()

async function loadSelectedPlan() {
    const selector = document.getElementById('load_plan_selector');
    const planId = selector.value;

    if (!planId) {
        return Swal.fire('Info', 'Pilih plan terlebih dahulu.', 'info');
    }

    // Load plan data
    Swal.fire({ title: 'Loading Plan...', didOpen: () => Swal.showLoading() });

    try {
        // Get plan details including teams
        const plansRes = await authenticatedFetch(`${API_URL}/api/plans?depo_id=${currentDepoId}`);
        const plansJson = await plansRes.json();
        const planDetail = plansJson.plans.find(p => p.id === planId);

        // Load route data
        const res = await authenticatedFetch(`${API_URL}/api/get-plan-data/${planId}`);
        const json = await res.json();

        if (res.ok && json.data) {
            globalData = json.data;
            window.globalData = json.data; // CRITICAL: Expose to window for map-view.js
            currentPlanId = planId;
            window.currentPlanId = planId; // Set window.currentPlanId for getSalesDisplayName

            // Save to localStorage untuk auto-load next time
            localStorage.setItem('lastPlanId', planId);
            localStorage.setItem('lastDepoId', currentDepoId);

            // Load slot assignments for visualization
            // Load slot assignments for visualization (optional - fails gracefully if table doesn't exist)
            try {
                // Use window.loadSlotAssignments from utils.js
                if (typeof window.loadSlotAssignments === 'function') {
                    await window.loadSlotAssignments(planId);
                } else if (typeof loadSlotAssignments === 'function') {
                    await loadSlotAssignments(planId);
                }
            } catch (err) {
                console.warn('Failed to load slot assignments:', err);
                // Continue anyway - assignments are optional
            }

            Swal.close();

            // Show detail panel
            if (planDetail) {
                showDetailPanel(planDetail);
            }

            // Reload Division Summary with plan_id (if in planning tab)
            if (typeof window.loadPlanningDivisionTopSummary === 'function') {
                const configSection = document.getElementById('view-config');
                if (configSection && !configSection.classList.contains('hidden')) {
                    window.loadPlanningDivisionTopSummary(currentDepoId, planId);
                }
            }

            // Optimized: Show success message with shorter timer for better responsiveness
            Swal.fire({
                title: 'Plan Loaded!',
                text: `${globalData.length} toko berhasil dimuat.`,
                icon: 'success',
                timer: 1000, // Reduced from 1500ms to 1000ms
                showConfirmButton: false,
                toast: true, // Use toast style for less intrusive notification
                position: 'top-end'
            });

            // Auto switch ke tab Map
            switchTab('map');

            console.log(`✅ Plan ${planId} loaded with ${globalData.length} stores`);
        } else {
            throw new Error('Failed to load plan data');
        }
    } catch (err) {
        Swal.fire('Error', 'Gagal memuat plan: ' + err.message, 'error');
        console.error('Load plan error:', err);
    }
}

function showDetailPanel(planData) {
    // Update both old detail panel (in map view) and new global info bar

    // 1. Update old detail panel in map view (backward compat)
    const mapPanel = document.getElementById('plan-detail-panel');
    if (mapPanel) {
        mapPanel.classList.remove('hidden');
        document.getElementById('detail-plan-name').textContent = planData.plan_name;

        const mapBadge = document.getElementById('detail-status-badge');

        // Store plan status globally for map rendering
        window.currentPlanStatus = planData.status;

        // Get all buttons from all 3 views (Map, Matrix, Bulk)
        // MAP VIEW buttons
        const mapFinalizeBtn = document.getElementById('btn-finalize-routes');
        const mapAddStoreBtn = document.getElementById('btn-add-store');
        const mapBulkBtn = document.getElementById('btn-bulk-adjustment');
        const mapAssignBtn = document.getElementById('btn-assign-salesman');
        const mapSubmitBtn = document.getElementById('btn-submit-plan');

        // MATRIX VIEW buttons
        const matrixFinalizeBtn = document.getElementById('btn-matrix-finalize-routes');
        const matrixAssignBtn = document.getElementById('btn-matrix-assign-salesman');
        const matrixSubmitBtn = document.getElementById('btn-matrix-submit-plan');

        // BULK VIEW buttons
        const bulkFinalizeBtn = document.getElementById('btn-bulk-finalize-routes');
        const bulkAssignBtn = document.getElementById('btn-bulk-assign-salesman');
        const bulkSubmitBtn = document.getElementById('btn-bulk-submit-plan');

        // GLOBAL info bar button (untuk Matrix dan Bulk)
        const globalSubmitBtn = document.getElementById('global-submit-btn');

        // LOGIKA VISIBILITY - KONSISTEN DI SEMUA VIEW:
        // - Submit button: Muncul di Map, Matrix, Bulk untuk plan DRAFT (di detail panel masing-masing)
        // - Add Store button: Muncul di Map view untuk plan DRAFT atau OPTIMIZED (belum submitted)
        // - Bulk Adjustment button: Muncul di Map view untuk plan DRAFT atau OPTIMIZED (belum submitted)
        // - Assignment button: HANYA muncul di Map view untuk plan SUBMITTED
        // - Finalize button: Muncul di Map, Matrix, Bulk untuk plan OPTIMIZED atau SUBMITTED
        // - Global info bar: TIDAK ada submit button (untuk menghindari double)

        if (planData.status === 'submitted') {
            mapBadge.innerHTML = '<span class="px-3 py-1 bg-green-100 text-green-700 rounded-full text-xs font-bold border border-green-300">✅ PRODUCTION</span>';

            // Sembunyikan submit button di semua view - plan sudah submitted
            if (mapSubmitBtn) mapSubmitBtn.classList.add('hidden');
            if (matrixSubmitBtn) matrixSubmitBtn.classList.add('hidden');
            if (bulkSubmitBtn) bulkSubmitBtn.classList.add('hidden');

            // Tampilkan finalize button di semua view
            if (mapFinalizeBtn) mapFinalizeBtn.classList.remove('hidden');
            if (matrixFinalizeBtn) matrixFinalizeBtn.classList.remove('hidden');
            if (bulkFinalizeBtn) bulkFinalizeBtn.classList.remove('hidden');

            // Sembunyikan add store dan bulk adjustment button - plan sudah submitted, tidak bisa di-edit
            if (mapAddStoreBtn) mapAddStoreBtn.classList.add('hidden');
            if (mapBulkBtn) mapBulkBtn.classList.add('hidden');

            // Tampilkan assignment button HANYA di Map view untuk plan submitted
            if (mapAssignBtn) mapAssignBtn.classList.remove('hidden');
            if (matrixAssignBtn) matrixAssignBtn.classList.add('hidden');
            if (bulkAssignBtn) bulkAssignBtn.classList.add('hidden');

        } else if (planData.status === 'optimized') {
            mapBadge.innerHTML = '<span class="px-3 py-1 bg-blue-100 text-blue-700 rounded-full text-xs font-bold border border-blue-300">⚡ OPTIMIZED</span>';

            // Sembunyikan submit button di semua view - plan sudah optimized
            if (mapSubmitBtn) mapSubmitBtn.classList.add('hidden');
            if (matrixSubmitBtn) matrixSubmitBtn.classList.add('hidden');
            if (bulkSubmitBtn) bulkSubmitBtn.classList.add('hidden');

            // Tampilkan finalize button di semua view
            if (mapFinalizeBtn) mapFinalizeBtn.classList.remove('hidden');
            if (matrixFinalizeBtn) matrixFinalizeBtn.classList.remove('hidden');
            if (bulkFinalizeBtn) bulkFinalizeBtn.classList.remove('hidden');

            // Tampilkan add store dan bulk adjustment button - plan optimized masih bisa di-adjust
            if (mapAddStoreBtn) mapAddStoreBtn.classList.remove('hidden');
            if (mapBulkBtn) mapBulkBtn.classList.remove('hidden');

            // Sembunyikan assignment button - hanya untuk submitted
            if (mapAssignBtn) mapAssignBtn.classList.add('hidden');
            if (matrixAssignBtn) matrixAssignBtn.classList.add('hidden');
            if (bulkAssignBtn) bulkAssignBtn.classList.add('hidden');

        } else {
            // DRAFT - hanya status draft yang bisa di-submit
            mapBadge.innerHTML = '<span class="px-3 py-1 bg-yellow-100 text-yellow-700 rounded-full text-xs font-bold border border-yellow-300">📝 DRAFT</span>';

            // Tampilkan submit button di semua view (Map, Matrix, Bulk) untuk draft
            if (mapSubmitBtn) mapSubmitBtn.classList.remove('hidden');
            if (matrixSubmitBtn) matrixSubmitBtn.classList.remove('hidden');
            if (bulkSubmitBtn) bulkSubmitBtn.classList.remove('hidden');

            // Tampilkan finalize button di semua view
            if (mapFinalizeBtn) mapFinalizeBtn.classList.remove('hidden');
            if (matrixFinalizeBtn) matrixFinalizeBtn.classList.remove('hidden');
            if (bulkFinalizeBtn) bulkFinalizeBtn.classList.remove('hidden');

            // Tampilkan add store dan bulk adjustment button - plan draft bisa di-adjust
            if (mapAddStoreBtn) mapAddStoreBtn.classList.remove('hidden');
            if (mapBulkBtn) mapBulkBtn.classList.remove('hidden');

            // Sembunyikan assignment button - hanya untuk submitted
            if (mapAssignBtn) mapAssignBtn.classList.add('hidden');
            if (matrixAssignBtn) matrixAssignBtn.classList.add('hidden');
            if (bulkAssignBtn) bulkAssignBtn.classList.add('hidden');
        }

        // Update toggle switch default state based on optimization status
        const toggleSwitch = document.getElementById('toggle-route-lines');
        if (toggleSwitch) {
            toggleSwitch.checked = (planData.status === 'optimized' || planData.status === 'submitted');
        }

        const createdDate = new Date(planData.created_at).toLocaleString('id-ID', {
            day: '2-digit',
            month: 'short',
            year: 'numeric',
            hour: '2-digit',
            minute: '2-digit'
        });
        document.getElementById('detail-meta').innerHTML = `
            <strong>Created:</strong> ${createdDate} | 
            <strong>Effective:</strong> ${planData.effective_date} | 
            <strong>Version:</strong> ${planData.version}
        `;

        const teamsHtml = planData.teams.map((team, idx) => {
            const roleNames = Array.isArray(team.flags) ? team.flags.join(', ') : team.flags;
            return `
            <div class="bg-white p-3 rounded-lg border border-gray-200 shadow-sm">
                <div class="flex items-center gap-3">
                    <span class="bg-blue-600 text-white rounded-full w-6 h-6 flex items-center justify-center text-xs font-bold">${idx + 1}</span>
                    <div class="flex-1 grid grid-cols-4 gap-3 text-xs">
                        <div><strong>Role:</strong> ${roleNames}</div>
                        <div><strong>Personnel:</strong> ${team.personnel} orang</div>
                        <div><strong>Strategy:</strong> ${team.strategy}</div>
                        <div><strong>Lock:</strong> ${team.lock_level}</div>
                    </div>
                </div>
            </div>
            `;
        }).join('');
        document.getElementById('detail-teams').innerHTML = teamsHtml;

        const totalPersonnel = planData.teams.reduce((sum, t) => sum + t.personnel, 0);
        const totalStores = planData.store_count || globalData.length;
        document.getElementById('detail-summary').innerHTML = `
            📊 SUMMARY: ${totalStores} toko | ${totalPersonnel} personnel | ${planData.teams.length} team(s)
        `;
    }

    // 2. Update GLOBAL info bar (visible across all views EXCEPT map)
    // Submit button di global info bar muncul di: Matrix (Analisa) dan Bulk (Adjustment)
    // Submit button di detail panel muncul di: Map (Lihat Peta)
    // Assignment button HANYA muncul di: Map (Lihat Peta) detail panel
    const globalInfo = document.getElementById('global-plan-info');
    if (globalInfo) {
        // Don't show global info in map view (sudah ada detail panel lengkap)
        const currentView = document.querySelector('section:not(.hidden)');
        const isMapView = currentView && currentView.id === 'view-map';

        if (!isMapView) {
            globalInfo.classList.remove('hidden');
        }

        document.getElementById('global-plan-name').textContent = planData.plan_name;

        const globalBadge = document.getElementById('global-status-badge');

        // Submit button dihapus dari global info bar - hanya ada di Map view
        if (planData.status === 'submitted') {
            globalBadge.innerHTML = '<span class="px-2 py-1 bg-green-100 text-green-700 rounded text-xs font-bold">✅ PRODUCTION</span>';
        } else if (planData.status === 'optimized') {
            globalBadge.innerHTML = '<span class="px-2 py-1 bg-blue-100 text-blue-700 rounded text-xs font-bold">⚡ OPTIMIZED</span>';
        } else {
            // DRAFT
            globalBadge.innerHTML = '<span class="px-2 py-1 bg-yellow-100 text-yellow-700 rounded text-xs font-bold">📝 DRAFT</span>';
        }

        // Detail content (initially hidden)
        const detailTeams = planData.teams.map((team, idx) => {
            const roleNames = Array.isArray(team.flags) ? team.flags.join(', ') : team.flags;
            return `<strong>${idx + 1}. ${roleNames}:</strong> ${team.personnel} orang | ${team.strategy} | Lock: ${team.lock_level}`;
        }).join(' • ');

        const totalPersonnel = planData.teams.reduce((sum, t) => sum + t.personnel, 0);
        const totalStores = planData.store_count || globalData.length;

        document.getElementById('global-detail-content').innerHTML = `
            <div class="grid grid-cols-3 gap-4">
                <div><strong>Version:</strong> ${planData.version} | <strong>Effective:</strong> ${planData.effective_date}</div>
                <div><strong>Total:</strong> ${totalStores} toko | ${totalPersonnel} personnel</div>
                <div><strong>Teams:</strong> ${detailTeams}</div>
            </div>
        `;
    }
}

function hideDetailPanel() {
    const mapPanel = document.getElementById('plan-detail-panel');
    if (mapPanel) mapPanel.classList.add('hidden');

    const globalInfo = document.getElementById('global-plan-info');
    if (globalInfo) globalInfo.classList.add('hidden');
}

function toggleDetailPanel() {
    const content = document.getElementById('detail-content');
    const chevron = document.getElementById('detail-chevron');

    if (!content || !chevron) return;

    const isHidden = content.classList.contains('hidden');

    if (isHidden) {
        content.classList.remove('hidden');
        chevron.classList.replace('fa-chevron-down', 'fa-chevron-up');
    } else {
        content.classList.add('hidden');
        chevron.classList.replace('fa-chevron-up', 'fa-chevron-down');
    }

    sessionStorage.setItem('detailPanelOpen', isHidden);
}

function toggleGlobalDetailPanel() {
    const content = document.getElementById('global-detail-content');
    const toggleText = document.getElementById('toggle-detail-text');

    if (!content) return;

    const isHidden = content.classList.contains('hidden');

    if (isHidden) {
        content.classList.remove('hidden');
        toggleText.textContent = 'Hide Details';
    } else {
        content.classList.add('hidden');
        toggleText.textContent = 'Show Details';
    }
}

// =======================================================
// --- FINALIZE ROUTES (TSP OPTIMIZATION) ---------------
// =======================================================

async function finalizeRoutes() {
    if (!currentPlanId) {
        Swal.fire('Error', 'Tidak ada plan yang dipilih', 'error');
        return;
    }

    // Confirm (TSP can be expensive)
    const confirm = await Swal.fire({
        icon: 'warning',
        title: 'Optimalkan Urutan Kunjungan?',
        html: 'Ini akan menjalankan TSP per Sales & per Hari untuk memperbaiki urutan kunjungan.<br><br>Proses bisa memakan waktu. Mohon tunggu...',
        showCancelButton: true,
        confirmButtonText: 'Ya, Optimalkan',
        cancelButtonText: 'Batal',
        showLoaderOnConfirm: true,
        allowOutsideClick: () => !Swal.isLoading(),
        preConfirm: async () => {
            try {
                // Backend canonical endpoint: /api/reoptimize-plan/{plan_id}
                const res = await authenticatedFetch(`${API_URL}/api/reoptimize-plan/${currentPlanId}`, {
                    method: 'POST'
                });

                if (!res.ok) {
                    const errorData = await res.json().catch(() => ({ error: 'Unknown error' }));
                    throw new Error(errorData.error || errorData.detail || `HTTP ${res.status}`);
                }

                return await res.json();
            } catch (error) {
                Swal.showValidationMessage(`Gagal: ${error.message || 'Terjadi kesalahan'}`);
                return false;
            }
        }
    });

    if (!confirm.isConfirmed) return;

    // Check if preConfirm returned result (success)
    if (confirm.value) {
        const result = confirm.value;

        // Show success
        await Swal.fire({
            icon: 'success',
            title: 'Optimasi Berhasil!',
            html: `
                <p class="text-sm">${escapeHtml(result.message || 'Rute berhasil dioptimasi')}</p>
                <ul class="text-xs text-left mt-2">
                    <li>Group diproses: <strong>${result.groups || result.groups_processed || 0}</strong></li>
                    <li>Baris di-update: <strong>${result.updated || result.routes_optimized || 0}</strong></li>
                </ul>
            `,
            confirmButtonText: 'OK'
        });

        // Reload plan data to get updated visit_order
        console.log('[FINALIZE] Reloading plan data...');
        await reloadPlanData(currentPlanId);

        // Refresh detail panel
        await refreshDetailPanel();

        // Reload map
        if (map) {
            renderMap();
        }
    }
}

// =======================================================
// --- TERRITORY ASSIGNMENT (SALESMAN) ------------------
// =======================================================

let assignmentData = {
    planId: null,
    slots: [],  // Slot codes dari generated_routes
    availableSlots: [],  // Slots dari master_slots untuk dropdown
    slotInfo: {}  // Info jumlah slot per div_sls
};

async function openAssignSalesmanModal() {
    if (!currentPlanId) {
        Swal.fire('Error', 'Tidak ada plan yang dipilih', 'error');
        return;
    }

    // Validasi: Hanya plan dengan status "submitted" yang bisa di-assign
    try {
        const plansRes = await authenticatedFetch(`${API_URL}/api/plans?depo_id=${currentDepoId}`);
        const plansJson = await plansRes.json();
        const currentPlan = plansJson.plans?.find(p => p.id === currentPlanId);

        if (!currentPlan) {
            Swal.fire('Error', 'Plan tidak ditemukan', 'error');
            return;
        }

        if (currentPlan.status !== 'submitted') {
            Swal.fire({
                icon: 'warning',
                title: 'Assignment Tidak Tersedia',
                html: `Assignment hanya tersedia untuk plan dengan status <strong>SUBMITTED (PRODUCTION)</strong>.<br><br>Plan saat ini: <strong>${currentPlan.status.toUpperCase()}</strong><br><br>Silakan submit plan terlebih dahulu untuk mengelola assignments.`,
                confirmButtonText: 'OK'
            });
            return;
        }
    } catch (err) {
        console.error('[ASSIGNMENT] Failed to validate plan status:', err);
        Swal.fire('Error', 'Gagal memvalidasi status plan', 'error');
        return;
    }

    const modal = document.getElementById('assign-salesman-modal');
    const loading = document.getElementById('assign-salesman-loading');
    const content = document.getElementById('assign-salesman-content');

    if (!modal || !loading || !content) {
        Swal.fire('Error', 'Modal element tidak ditemukan', 'error');
        return;
    }

    modal.classList.remove('hidden');
    modal.style.display = 'flex';
    loading.classList.remove('hidden');
    content.classList.add('hidden');

    try {
        // 1. Load assignments
        const assignmentsRes = await authenticatedFetch(`${API_URL}/api/plan-assignments/${currentPlanId}`);
        const assignmentsJson = await assignmentsRes.json();

        if (!assignmentsRes.ok) {
            throw new Error(assignmentsJson.error || 'Failed to load assignments');
        }

        assignmentData.planId = currentPlanId;
        assignmentData.slots = assignmentsJson.slots || [];

        // 2. Load available slots from master_slots (for dropdown)
        console.log('[ASSIGNMENT] Loading slots for depo:', currentDepoId);
        const slotsParams = new URLSearchParams({
            limit: '1000',
            is_active: 'true'
        });
        if (currentDepoId) {
            slotsParams.append('depo_id', currentDepoId);
        }

        const slotsRes = await authenticatedFetch(`${API_URL}/api/user-management/slots?${slotsParams}`);
        const slotsJson = await slotsRes.json();

        if (!slotsRes.ok) {
            console.error('[ASSIGNMENT] Failed to load slots:', slotsJson);
            throw new Error(slotsJson.error || 'Failed to load slots');
        }

        assignmentData.availableSlots = slotsJson.slots || [];
        console.log('[ASSIGNMENT] Loaded', assignmentData.availableSlots.length, 'available slots');

        // Debug: Check if employee data is available
        const slotsWithEmployee = assignmentData.availableSlots.filter(s => s.assigned_employee_name && s.assigned_nik);
        console.log('[ASSIGNMENT] Slots with employee data:', slotsWithEmployee.length);
        if (slotsWithEmployee.length > 0) {
            console.log('[ASSIGNMENT] Sample slot with employee:', {
                slot_id: slotsWithEmployee[0].slot_id,
                employee_name: slotsWithEmployee[0].assigned_employee_name,
                employee_nik: slotsWithEmployee[0].assigned_nik
            });
        }

        // 3. Load slot info per div_sls (for auto-populate info)
        try {
            const slotInfoRes = await authenticatedFetch(`${API_URL}/api/slot-info?depo_id=${currentDepoId || ''}`);
            const slotInfoJson = await slotInfoRes.json();
            if (slotInfoRes.ok && slotInfoJson.status === 'success') {
                assignmentData.slotInfo = slotInfoJson;
                console.log('[ASSIGNMENT] Slot info loaded:', slotInfoJson);
            }
        } catch (err) {
            console.warn('[ASSIGNMENT] Failed to load slot info:', err);
            assignmentData.slotInfo = {};
        }

        if (assignmentData.availableSlots.length === 0) {
            console.warn('[ASSIGNMENT] No slots found');
            Swal.fire({
                icon: 'warning',
                title: 'Tidak Ada Slot',
                html: `
                    <p>Tidak ada slot aktif ditemukan.</p>
                    <p class="text-sm mt-2">Pastikan:</p>
                    <ul class="text-sm text-left mt-2">
                        <li>• Ada slot dengan status <strong>aktif</strong> di HR Dashboard</li>
                        <li>• Slot tersebut memiliki <code>depo_id</code> yang sesuai</li>
                    </ul>
                `,
                confirmButtonText: 'OK'
            });
        }

        // 3. Render table
        renderAssignmentTable();

        loading.classList.add('hidden');
        content.classList.remove('hidden');

    } catch (err) {
        console.error('Failed to load assignment data:', err);
        Swal.fire('Error', err.message || 'Gagal memuat data assignment', 'error');
        closeAssignSalesmanModal();
    }
}

function closeAssignSalesmanModal() {
    const modal = document.getElementById('assign-salesman-modal');
    if (modal) {
        modal.classList.add('hidden');
        modal.style.display = 'none';
    }
    assignmentData = { planId: null, slots: [], availableSlots: [], slotInfo: {} };
}

function renderAssignmentTable() {
    const tbody = document.getElementById('assign-salesman-table-body');
    if (!tbody) {
        console.error('assign-salesman-table-body not found');
        return;
    }

    tbody.innerHTML = '';

    if (assignmentData.slots.length === 0) {
        tbody.innerHTML = '<tr><td colspan="3" class="px-4 py-8 text-center text-gray-500">Tidak ada slot ditemukan</td></tr>';
        return;
    }

    // Check if we have available slots
    if (assignmentData.availableSlots.length === 0) {
        tbody.innerHTML = '<tr><td colspan="3" class="px-4 py-8 text-center text-yellow-600">⚠️ Tidak ada slot tersedia untuk depo ini</td></tr>';
        return;
    }

    // Group available slots by div_sls for filtering
    const slotsByDiv = {};
    assignmentData.availableSlots.forEach(slot => {
        const div = slot.div_sls || 'UNKNOWN';
        if (!slotsByDiv[div]) {
            slotsByDiv[div] = [];
        }
        slotsByDiv[div].push(slot);
    });

    // Display slot info if available
    let infoHtml = '';
    if (assignmentData.slotInfo && assignmentData.slotInfo.slots_by_div) {
        const info = assignmentData.slotInfo;
        infoHtml = `
            <div class="mb-4 p-3 bg-blue-50 border border-blue-200 rounded-lg">
                <p class="text-sm font-semibold text-blue-800 mb-2">📊 Info Slot per Div SLS:</p>
                <div class="text-xs text-blue-700">
                    ${Object.entries(info.slots_by_div).map(([div, data]) =>
            `<span class="inline-block mr-3">${div}: <strong>${data.count}</strong> slot</span>`
        ).join('')}
                </div>
            </div>
        `;
    }

    console.log('[ASSIGNMENT] Rendering table with', assignmentData.slots.length, 'slot codes and', assignmentData.availableSlots.length, 'available slots');

    // Add filter dropdown for div_sls
    const filterRow = document.createElement('tr');
    filterRow.className = 'bg-gray-50 border-b';
    filterRow.innerHTML = `
        <td colspan="3" class="px-4 py-2">
            ${infoHtml}
            <div class="flex items-center gap-2">
                <label class="text-sm font-semibold text-gray-700">Filter Div SLS:</label>
                <select id="filter-div-sls" class="border border-gray-300 rounded px-2 py-1 text-sm" onchange="filterSlotsByDiv()">
                    <option value="">All Divisions</option>
                    ${Object.keys(slotsByDiv).sort().map(div =>
        `<option value="${div}">${div} (${slotsByDiv[div].length} slots)</option>`
    ).join('')}
                </select>
            </div>
        </td>
    `;
    tbody.appendChild(filterRow);

    // ✅ Helper function: Get selected slot IDs before current index (to prevent duplicates)
    const getSelectedSlotIdsBeforeIndex = (currentIndex) => {
        const selectedIds = [];
        for (let i = 0; i < currentIndex; i++) {
            const select = document.getElementById(`slot-select-${i}`);
            if (select && select.value) {
                selectedIds.push(select.value);
            }
        }
        return selectedIds;
    };

    assignmentData.slots.forEach((slot, index) => {
        const row = document.createElement('tr');
        row.className = 'border-b hover:bg-gray-50';
        row.setAttribute('data-slot-code', slot.slot_code);

        // Get current assignment
        const currentSlotId = slot.slot_id || '';
        const currentNik = slot.nik || '';
        const currentName = slot.salesman_name || '';

        // ✅ Get employee info from availableSlots if slot is assigned
        let currentEmployeeName = currentName;
        let currentEmployeeNik = currentNik;
        if (currentSlotId) {
            const assignedSlot = assignmentData.availableSlots.find(s => s.slot_id === currentSlotId);
            if (assignedSlot && assignedSlot.assigned_employee_name && assignedSlot.assigned_nik) {
                // Use data from availableSlots (more reliable)
                currentEmployeeName = assignedSlot.assigned_employee_name;
                currentEmployeeNik = assignedSlot.assigned_nik;
            }
        }

        // ✅ PERBAIKAN: Get already selected slots (before current index) to prevent duplicates
        const alreadySelectedIds = getSelectedSlotIdsBeforeIndex(index);

        // Build slot options (filtered by div_sls if selected AND exclude already selected)
        const selectedDiv = document.getElementById('filter-div-sls')?.value || '';
        let filteredSlots = selectedDiv
            ? assignmentData.availableSlots.filter(s => (s.div_sls || 'UNKNOWN') === selectedDiv)
            : assignmentData.availableSlots;

        // ✅ Filter out already selected slots (except current slot)
        filteredSlots = filteredSlots.filter(s => {
            const slotId = s.slot_id || '';
            // Include if: not selected yet OR it's the current slot (to show current assignment)
            return !alreadySelectedIds.includes(slotId) || slotId === currentSlotId;
        });

        const slotOptions = filteredSlots.map(s => {
            const slotId = s.slot_id || '';
            const divSls = s.div_sls || '';
            const jobTitle = s.job_title || '';
            const assignedEmployeeName = s.assigned_employee_name || '';
            const assignedNik = s.assigned_nik || '';
            const isSelected = currentSlotId === slotId ? 'selected' : '';

            // Build display text dengan nama sales jika sudah assigned
            let displayText = `${slotId}`;
            if (divSls) displayText += ` - ${divSls}`;
            if (jobTitle) displayText += ` (${jobTitle})`;

            // ✅ TAMBAHKAN NAMA SALES jika sudah assigned
            if (assignedEmployeeName && assignedNik) {
                displayText += ` → ${assignedEmployeeName} (${assignedNik})`;
            }

            return `
                <option value="${slotId}" ${isSelected} data-div-sls="${divSls}" data-employee-name="${escapeHtml(assignedEmployeeName)}" data-employee-nik="${escapeHtml(assignedNik)}">
                    ${escapeHtml(displayText)}
                </option>
            `;
        }).join('');

        row.innerHTML = `
            <td class="px-4 py-3">
                <span class="font-semibold text-gray-800">${slot.slot_code}</span>
            </td>
            <td class="px-4 py-3">
                <select 
                    id="slot-select-${index}" 
                    class="slot-select w-full border border-gray-300 rounded-lg px-3 py-2 text-sm focus:ring-2 focus:ring-purple-500 focus:border-purple-500"
                    data-slot-code="${slot.slot_code}"
                    onchange="updateSlotAssignment(${index})"
                >
                    <option value="">-- Pilih Slot --</option>
                    ${slotOptions}
                </select>
            </td>
            <td class="px-4 py-3">
                <div id="slot-info-${index}" class="text-sm">
                    ${currentEmployeeName && currentEmployeeNik ? `
                        <div class="text-gray-700 font-medium">${escapeHtml(currentEmployeeName)}</div>
                        <div class="text-xs text-gray-500">NIK: ${escapeHtml(currentEmployeeNik)}</div>
                    ` : '<span class="text-gray-400 italic">Slot Kosong</span>'}
                </div>
            </td>
        `;
        tbody.appendChild(row);
    });
}

async function saveAssignments() {
    if (!assignmentData.planId) {
        Swal.fire('Error', 'Plan ID tidak valid', 'error');
        return;
    }

    // Collect assignments from table
    const assignments = [];
    const selects = document.querySelectorAll('.slot-select');

    selects.forEach(select => {
        const slotCode = select.getAttribute('data-slot-code');
        const slotId = select.value || null;

        if (slotId) {
            // Employee info will be fetched by backend from master_assignment
            // We just send slot_id, backend will get nik and salesman_name
            assignments.push({
                slot_code: slotCode,
                slot_id: slotId,
                nik: null,  // Will be filled by backend
                salesman_name: null  // Will be filled by backend
            });
        } else {
            // Unassigned
            assignments.push({
                slot_code: slotCode,
                slot_id: null,
                nik: null,
                salesman_name: null
            });
        }
    });

    // Debug: Log assignments before sending
    console.log('[ASSIGNMENT] Saving assignments:', {
        plan_id: assignmentData.planId,
        assignments_count: assignments.length,
        assignments: assignments
    });

    // Show loading
    Swal.fire({
        title: 'Menyimpan Assignment...',
        allowOutsideClick: false,
        allowEscapeKey: false,
        showConfirmButton: false,
        didOpen: () => {
            Swal.showLoading();
        }
    });

    try {
        const requestBody = {
            plan_id: assignmentData.planId,
            assignments: assignments
        };

        const res = await authenticatedFetch(`/api/assign-salesman`, {
            method: 'POST',
            headers: {
                'Content-Type': 'application/json'
            },
            body: JSON.stringify(requestBody)
        });

        if (!res.ok) {
            throw new Error(await res.text());
        }

        const result = await res.json();

        // Populate call_plan setelah assignment berhasil
        try {
            await authenticatedFetch(`/api/populate-call-plan/${assignmentData.planId}`, {
                method: 'POST'
            });
        } catch (err) {
            console.warn('[ASSIGNMENT] Error populating call_plan:', err);
        }

        Swal.fire({
            icon: 'success',
            title: 'Assignment Berhasil!',
            text: result.message || 'Assignment berhasil disimpan',
            confirmButtonText: 'OK'
        });

        // Reload plan data to refresh display
        await reloadPlanData(assignmentData.planId);

        // Reload slot assignments for visualization
        try {
            if (typeof window.loadSlotAssignments === 'function') {
                await window.loadSlotAssignments(assignmentData.planId);
            } else if (typeof loadSlotAssignments === 'function') {
                await loadSlotAssignments(assignmentData.planId);
            }
        } catch (err) {
            console.warn('Failed to reload slot assignments:', err);
        }

        // Wait a bit for assignment data to load (optimized: reduced from 500ms to 200ms)
        await new Promise(resolve => setTimeout(resolve, 200));

        // Refresh map and matrix
        if (typeof renderMap === 'function' && map) {
            renderMap();
        }
        if (typeof renderMatrix === 'function') {
            renderMatrix();
        }

        closeAssignSalesmanModal();

    } catch (err) {
        console.error('Failed to save assignments:', err);
        Swal.fire({
            icon: 'error',
            title: 'Gagal Menyimpan',
            text: err.message || 'Terjadi kesalahan saat menyimpan assignment',
            confirmButtonText: 'OK'
        });
    }
}

// ✅ Helper: Get selected slot IDs from all dropdowns (except current index)
const getSelectedSlotIdsExcept = (excludeIndex) => {
    const selectedIds = [];
    const rows = document.querySelectorAll('[data-slot-code]');
    rows.forEach((row, idx) => {
        if (idx === excludeIndex) return; // Skip current row
        const select = row.querySelector('.slot-select');
        if (select && select.value) {
            selectedIds.push(select.value);
        }
    });
    return selectedIds;
};

// ✅ Refresh all slot dropdowns to prevent duplicates
function refreshAllSlotDropdowns() {
    const selectedDiv = document.getElementById('filter-div-sls')?.value || '';
    const rows = document.querySelectorAll('[data-slot-code]');

    rows.forEach((row, index) => {
        const select = row.querySelector('.slot-select');
        if (!select) return;

        const currentValue = select.value;

        // Get already selected slots (from other dropdowns)
        const alreadySelectedIds = getSelectedSlotIdsExcept(index);

        // Filter slots by div_sls
        let filteredSlots = selectedDiv
            ? assignmentData.availableSlots.filter(s => (s.div_sls || 'UNKNOWN') === selectedDiv)
            : assignmentData.availableSlots;

        // ✅ Filter out already selected slots (except current value)
        filteredSlots = filteredSlots.filter(s => {
            const slotId = s.slot_id || '';
            return !alreadySelectedIds.includes(slotId) || slotId === currentValue;
        });

        // Rebuild options
        select.innerHTML = '<option value="">-- Pilih Slot --</option>';

        filteredSlots.forEach(s => {
            const slotId = s.slot_id || '';
            const divSls = s.div_sls || '';
            const jobTitle = s.job_title || '';
            const assignedEmployeeName = s.assigned_employee_name || '';
            const assignedNik = s.assigned_nik || '';
            const isSelected = currentValue === slotId ? 'selected' : '';

            // Build display text dengan nama sales jika sudah assigned
            let displayText = `${slotId}`;
            if (divSls) displayText += ` - ${divSls}`;
            if (jobTitle) displayText += ` (${jobTitle})`;

            // ✅ TAMBAHKAN NAMA SALES jika sudah assigned
            if (assignedEmployeeName && assignedNik) {
                displayText += ` → ${assignedEmployeeName} (${assignedNik})`;
            }

            const option = document.createElement('option');
            option.value = slotId;
            option.textContent = displayText;
            option.setAttribute('data-div-sls', divSls);
            option.setAttribute('data-employee-name', assignedEmployeeName);
            option.setAttribute('data-employee-nik', assignedNik);
            if (isSelected) option.selected = true;
            select.appendChild(option);
        });
    });
}

// Filter slots by div_sls
function filterSlotsByDiv() {
    refreshAllSlotDropdowns();
}

async function updateSlotAssignment(index) {
    const select = document.getElementById(`slot-select-${index}`);
    const infoDiv = document.getElementById(`slot-info-${index}`);

    if (!select || !infoDiv) return;

    const slotId = select.value;
    if (slotId) {
        // ✅ OPTIMIZED: Get employee info dari option yang dipilih (lebih cepat)
        const selectedOption = select.options[select.selectedIndex];
        const employeeName = selectedOption.getAttribute('data-employee-name') || '';
        const employeeNik = selectedOption.getAttribute('data-employee-nik') || '';

        if (employeeName && employeeNik) {
            // Slot sudah di-assign
            infoDiv.innerHTML = `
                <div class="text-gray-700 font-medium">${escapeHtml(employeeName)}</div>
                <div class="text-xs text-gray-500">NIK: ${escapeHtml(employeeNik)}</div>
            `;
        } else {
            // Slot kosong - ambil info dari availableSlots
            const selectedSlot = assignmentData.availableSlots.find(s => s.slot_id === slotId);
            if (selectedSlot) {
                const divSls = escapeHtml(selectedSlot.div_sls || '');
                const jobTitle = escapeHtml(selectedSlot.job_title || '');
                infoDiv.innerHTML = `
                    <span class="text-gray-400 italic">Slot Kosong</span>
                    ${divSls || jobTitle ? `<div class="text-xs text-gray-500 mt-1">${divSls}${jobTitle ? ' • ' + jobTitle : ''}</div>` : ''}
                `;
            } else {
                infoDiv.innerHTML = '<span class="text-gray-400 italic">Slot Kosong</span>';
            }
        }

        // ✅ Refresh all dropdowns to remove selected slot from other dropdowns
        refreshAllSlotDropdowns();
    } else {
        infoDiv.innerHTML = '<span class="text-gray-400 italic">Slot Kosong</span>';
        // ✅ Refresh all dropdowns when slot is cleared
        refreshAllSlotDropdowns();
    }
}

// =======================================================
// --- TOGGLE ROUTE LINES -------------------------------
// =======================================================

function toggleRouteLines() {
    const toggle = document.getElementById('toggle-route-lines');
    if (toggle) {
        window.showRouteLines = toggle.checked;
        console.log('[TOGGLE] Route lines toggled:', window.showRouteLines);

        // CRITICAL: Clear all layers first to remove existing polylines
        if (window.mainMarkersLayer) {
            window.mainMarkersLayer.clearLayers();
            console.log('[TOGGLE] Cleared mainMarkersLayer before re-render');
        }

        // Re-render map with new setting
        if (map) {
            renderMap();
        }
    }
}

async function submitPlan() {
    if (!currentPlanId) {
        return Swal.fire('Error', 'Load plan dulu sebelum submit.', 'error');
    }

    // Validasi: Hanya plan dengan status "draft" yang bisa di-submit
    try {
        const plansRes = await authenticatedFetch(`/api/plans?depo_id=${currentDepoId}`);
        const plansJson = await plansRes.json();
        const currentPlan = plansJson.plans?.find(p => p.id === currentPlanId);

        if (!currentPlan) {
            Swal.fire('Error', 'Plan tidak ditemukan', 'error');
            return;
        }

        if (currentPlan.status !== 'draft') {
            Swal.fire({
                icon: 'warning',
                title: 'Submit Tidak Tersedia',
                html: `Submit hanya tersedia untuk plan dengan status <strong>DRAFT</strong>.<br><br>Plan saat ini: <strong>${currentPlan.status.toUpperCase()}</strong>`,
                confirmButtonText: 'OK'
            });
            return;
        }
    } catch (err) {
        console.error('[SUBMIT] Failed to validate plan status:', err);
        Swal.fire('Error', 'Gagal memvalidasi status plan', 'error');
        return;
    }

    // Get plan name from current plan or map selector
    const mapSelector = document.getElementById('map_plan_selector');
    const planName = mapSelector?.options[mapSelector.selectedIndex]?.text || 'Plan ini';

    // Confirm
    const result = await Swal.fire({
        title: 'Submit Plan?',
        html: `Plan <strong>${planName}</strong> akan menjadi <span class="text-green-600 font-bold">PRODUCTION</span>.<br><br>Semua draft lain untuk depo ini akan dihapus.<br><br>Yakin?`,
        icon: 'warning',
        showCancelButton: true,
        confirmButtonColor: '#10b981',
        cancelButtonColor: '#6b7280',
        confirmButtonText: 'Ya, Submit!',
        cancelButtonText: 'Batal'
    });

    if (!result.isConfirmed) return;

    Swal.fire({ title: 'Submitting...', didOpen: () => Swal.showLoading() });

    try {
        const res = await authenticatedFetch(`/api/submit-plan/${currentPlanId}`, {
            method: 'POST'
        });
        const json = await res.json();

        if (res.ok) {
            await loadPlansList(currentDepoId);

            Swal.fire({
                title: 'Submitted!',
                html: `<p>${json.message}</p>`,
                icon: 'success',
                timer: 2000
            });

            // Update status plan lokal tanpa reload seluruh data (lebih efisien)
            // Fetch plan detail untuk update status badge dan tombol
            try {
                const plansRes = await authenticatedFetch(`/api/plans?depo_id=${currentDepoId}`);
                const plansJson = await plansRes.json();
                const updatedPlan = plansJson.plans?.find(p => p.id === currentPlanId);

                if (updatedPlan) {
                    // Update status badge dan tombol tanpa reload seluruh data
                    showDetailPanel(updatedPlan);

                    // Sync selector value
                    const mapSelector = document.getElementById('map_plan_selector');
                    if (mapSelector && currentPlanId) {
                        mapSelector.value = currentPlanId;
                    }
                }
            } catch (err) {
                console.warn('Failed to update plan status after submit:', err);
                // Fallback: reload plan jika update status gagal
                const mapSelector = document.getElementById('map_plan_selector');
                if (mapSelector && currentPlanId) {
                    mapSelector.value = currentPlanId;
                    await quickLoadPlan(currentPlanId);
                }
            }
        } else {
            throw new Error(json.detail || 'Failed to submit');
        }
    } catch (err) {
        Swal.fire('Error', err.message, 'error');
    }
}

async function deletePlan() {
    // Get plan ID from current plan or map selector
    const planId = currentPlanId || document.getElementById('map_plan_selector')?.value;

    if (!planId) {
        return Swal.fire('Info', 'Pilih plan yang akan dihapus terlebih dahulu.', 'info');
    }

    // Get plan name from map selector or current plan
    const mapSelector = document.getElementById('map_plan_selector');
    const planName = mapSelector?.options[mapSelector.selectedIndex]?.text || 'Plan ini';

    // Konfirmasi delete
    const result = await Swal.fire({
        title: 'Hapus Plan?',
        html: `Yakin ingin menghapus plan ini?<br><br><strong>${planName}</strong><br><br>Data tidak bisa dikembalikan!`,
        icon: 'warning',
        showCancelButton: true,
        confirmButtonColor: '#ef4444',
        cancelButtonColor: '#6b7280',
        confirmButtonText: 'Ya, Hapus!',
        cancelButtonText: 'Batal'
    });

    if (!result.isConfirmed) return;

    Swal.fire({ title: 'Menghapus...', didOpen: () => Swal.showLoading() });

    try {
        const res = await authenticatedFetch(`/api/delete-plan/${planId}`, {
            method: 'DELETE'
        });
        const json = await res.json();

        if (res.ok) {
            // Clear current data if deleted plan is loaded
            if (currentPlanId === planId) {
                globalData = [];
                window.globalData = []; // CRITICAL: Clear window.globalData too
                currentPlanId = null;
                window.currentPlanId = null;
                localStorage.removeItem('lastPlanId');
            }

            // Refresh plans list
            await loadPlansList(currentDepoId);
            syncPlanSelectors('');

            // Update delete button visibility in map view
            const mapDeleteBtn = document.getElementById('map-delete-plan-btn');
            if (mapDeleteBtn) mapDeleteBtn.classList.add('hidden');

            // Clear map if deleted plan was loaded
            if (currentPlanId === planId) {
                globalData = [];
                window.globalData = []; // CRITICAL: Clear window.globalData too
                renderMap();
                renderMatrix();
            }

            Swal.fire({
                title: 'Terhapus!',
                text: 'Plan berhasil dihapus.',
                icon: 'success',
                timer: 1500,
                showConfirmButton: false
            });
        } else {
            throw new Error(json.detail || 'Gagal menghapus plan');
        }
    } catch (err) {
        Swal.fire('Error', err.message, 'error');
    }
}

async function tryAutoLoadLastPlan() {
    const lastPlanId = localStorage.getItem('lastPlanId');
    const lastDepoId = localStorage.getItem('lastDepoId');

    if (!lastPlanId || !lastDepoId) {
        console.log('No last plan to auto-load.');
        return;
    }

    // Tunggu metadata selesai load dulu (optimized: reduced from 1000ms to 300ms)
    await new Promise(resolve => setTimeout(resolve, 300));

    // Set depo dari header switcher (jika ada lastDepoId)
    if (lastDepoId && lastDepoId !== 'ALL') {
        await onDepoChange(lastDepoId);

        // Set plan selector (optimized: reduced from 500ms to 150ms)
        await new Promise(resolve => setTimeout(resolve, 150));
        const planSelector = document.getElementById('load_plan_selector');
        if (planSelector) {
            planSelector.value = lastPlanId;
            // Refresh plan selectors after submit
            syncPlanSelectors(currentPlanId);
            const mapDeleteBtn = document.getElementById('map-delete-plan-btn');
            if (mapDeleteBtn && currentPlanId) {
                mapDeleteBtn.classList.remove('hidden');
            }
        }
    } else {
        // Jika tidak ada lastDepoId, gunakan depo dari header switcher
        const currentDepo = auth.getUserDepo();
        if (currentDepo && currentDepo !== 'ALL') {
            await onDepoChange(currentDepo);
        }
    }
}

async function reloadPlanData(planId) {
    try {
        console.log('[RELOAD] Starting reload for plan:', planId);

        // Add cache-busting parameter to prevent browser cache
        const cacheBuster = Date.now();
        const res = await authenticatedFetch(`${API_URL}/api/get-plan-data/${planId}?_t=${cacheBuster}`);

        // Parse JSON response
        let json = {};
        const contentType = res.headers.get('content-type');
        if (contentType && contentType.includes('application/json')) {
            const text = await res.text();
            if (text) {
                try {
                    json = JSON.parse(text);
                } catch (e) {
                    console.error('[RELOAD] Failed to parse JSON:', e);
                    return false;
                }
            }
        } else {
            const text = await res.text();
            console.error('[RELOAD] Non-JSON response:', text.substring(0, 100));
            return false;
        }

        if (res.ok && json.data) {
            console.log('[RELOAD] Data received, rows:', json.data.length);

            // Update data di memori browser - CRITICAL: Clear old data first
            globalData = [];
            window.globalData = []; // CRITICAL: Clear window.globalData too
            await new Promise(resolve => setTimeout(resolve, 50)); // Small delay to ensure clear

            globalData = json.data;
            window.globalData = json.data; // CRITICAL: Expose to window for map-view.js
            window.currentPlanId = planId;
            currentPlanId = planId; // Update currentPlanId juga

            // Load slot assignments for visualization (optional)
            try {
                if (typeof window.loadSlotAssignments === 'function') {
                    await window.loadSlotAssignments(planId);
                } else if (typeof loadSlotAssignments === 'function') {
                    await loadSlotAssignments(planId);
                }
            } catch (err) {
                console.warn('[RELOAD] Failed to load slot assignments:', err);
                // Continue anyway - assignments are optional
            }

            // Small delay to ensure DOM is ready and data is fully set (optimized: reduced from 150ms to 50ms)
            await new Promise(resolve => setTimeout(resolve, 50));

            // Render ulang semua tampilan - CRITICAL: Force re-render
            console.log('[RELOAD] Updating slicers and selectors...');
            try {
                if (typeof updateMapSlicers === 'function') {
                    updateMapSlicers();
                }
                if (typeof updateBulkSelectors === 'function') {
                    updateBulkSelectors();
                }
            } catch (err) {
                console.error('[RELOAD] Error updating slicers:', err);
            }

            console.log('[RELOAD] Rendering map and matrix...');
            try {
                // Force clear map markers first
                if (window.mainMarkersLayer) {
                    window.mainMarkersLayer.clearLayers();
                }

                if (typeof renderMap === 'function') {
                    renderMap();
                }
                if (typeof renderMatrix === 'function') {
                    renderMatrix();
                }
            } catch (err) {
                console.error('[RELOAD] Error rendering views:', err);
            }

            // Update counter bulk filter (agar angka tidak hilang)
            try {
                if (typeof applyBulkFilterToMap === 'function') {
                    applyBulkFilterToMap();
                }
            } catch (err) {
                console.warn('[RELOAD] Error applying bulk filter:', err);
            }

            // Reload Division Summary with plan_id (if in planning tab)
            try {
                if (typeof window.loadPlanningDivisionTopSummary === 'function') {
                    const configSection = document.getElementById('view-config');
                    if (configSection && !configSection.classList.contains('hidden')) {
                        window.loadPlanningDivisionTopSummary(currentDepoId, planId);
                    }
                }
            } catch (err) {
                console.warn('[RELOAD] Error loading division summary:', err);
            }

            // Final delay to ensure all rendering is complete (optimized: reduced from 100ms to 50ms)
            await new Promise(resolve => setTimeout(resolve, 50));

            console.log('[RELOAD] ✅ Plan reloaded successfully. Total rows:', globalData.length);
            return true;
        } else {
            console.error('[RELOAD] ❌ Failed to load plan data. Response:', json);
            return false;
        }
    } catch (err) {
        console.error('[RELOAD] ❌ Reload error:', err);
        return false;
    }
}

// =======================================================
// --- TEAM MANAGEMENT -----------------------------------
// =======================================================

// ========================================
// TEAM CONFIG - FIXED LIST (NO ADD/REMOVE)
// ========================================

// Prevent multiple simultaneous refresh calls
let isRefreshingTeamConfig = false;
let lastRefreshedDepoId = null; // Track last depo ID that triggered refresh
let lastRefreshedEffectiveDate = null; // ✅ Track last effective_date that triggered refresh

// ✅ Helper function untuk reset cache team config (agar bisa dipanggil dari dashboard.html setelah update)
window.resetTeamConfigCache = function () {
    lastRefreshedDepoId = null;
    lastRefreshedEffectiveDate = null;
    console.log('[TEAM-CONFIG] Cache reset for force refresh');
};

async function refreshTeamConfig() {
    if (!currentDepoId || currentDepoId === 'ALL') {
        Swal.fire({
            icon: 'warning',
            title: 'Select Depo First',
            text: 'Please select a specific depo to load team configuration.'
        });
        return;
    }

    // Prevent multiple simultaneous calls
    if (isRefreshingTeamConfig) {
        console.log('[TEAM-CONFIG] Refresh already in progress, skipping...');
        return;
    }

    // ✅ Get current effective_date
    const effectiveDateInput = document.getElementById('inp_date');
    const currentEffectiveDate = effectiveDateInput ? effectiveDateInput.value : null;

    // ✅ Prevent duplicate refresh for same depo ID AND same effective_date
    if (lastRefreshedDepoId === currentDepoId && lastRefreshedEffectiveDate === currentEffectiveDate) {
        console.log('[TEAM-CONFIG] Already refreshed for this depo and effective_date, skipping duplicate call...');
        return;
    }

    isRefreshingTeamConfig = true;
    lastRefreshedDepoId = currentDepoId;
    lastRefreshedEffectiveDate = currentEffectiveDate; // ✅ Track effective_date

    // Only show loading modal if not already loading (avoid duplicate modals)
    const existingModal = Swal.isVisible();
    if (!existingModal) {
        Swal.fire({
            title: 'Loading...',
            text: 'Fetching team config...',
            didOpen: () => Swal.showLoading(),
            allowOutsideClick: false,
            allowEscapeKey: false
        });
    }

    try {
        // ✅ Get effective_date dari input inp_date (jika ada) untuk melihat kondisi di tanggal tersebut
        const effectiveDateInput = document.getElementById('inp_date');
        const effectiveDate = effectiveDateInput ? effectiveDateInput.value : null;
        const effectiveDateParam = effectiveDate ? `&effective_date=${effectiveDate}` : '';

        console.log('[TEAM-CONFIG] Using effective_date:', effectiveDate || 'today (current)');

        const response = await authenticatedFetch(`${API_URL}/api/team-strategy-config?depo_id=${currentDepoId}${effectiveDateParam}`);
        const data = await response.json();

        if (!response.ok) {
            throw new Error(data.detail || 'Failed to load team config');
        }

        console.log('[TEAM-CONFIG] Data:', data);

        let teamConfigs = data.team_configs || [];
        // Angka atas (MPP) mengikuti angka bawah (Jml Sales): ambil dari Division Summary
        try {
            const divRes = await authenticatedFetch(`${API_URL}/api/divisions/summary?depo_id=${currentDepoId}`);
            const divData = await divRes.json();
            if (divRes.ok && divData.status === 'success' && Array.isArray(divData.divisions)) {
                const divByDivision = {};
                (divData.divisions || []).forEach(d => { divByDivision[String(d.division || '').trim()] = Number(d.sales_count || 0); });
                teamConfigs = teamConfigs.map(t => {
                    const division = String(t.team_type || '').trim();
                    const salesCount = divByDivision[division];
                    if (salesCount !== undefined) {
                        return { ...t, personnel: salesCount };
                    }
                    return t;
                });
            }
        } catch (e) {
            console.warn('[TEAM-CONFIG] Division summary not available, using team-strategy-config personnel:', e);
        }

        // Render only team types with personnel > 0 (atau active_slots > 0)
        renderTeamConfigList(teamConfigs);

        // Close modal only if we opened it
        if (!existingModal) {
            Swal.close();
        }

        // Modal removed: User tidak perlu notifikasi setiap kali load team config
        // Info team config sudah terlihat di UI (team-container)

    } catch (error) {
        console.error('[TEAM-CONFIG] Error:', error);
        // Reset cache on error so it can retry
        lastRefreshedDepoId = null;
        lastRefreshedEffectiveDate = null; // ✅ Reset effective_date cache too
        Swal.fire({
            icon: 'error',
            title: 'Failed to Load',
            text: error.message
        });
    } finally {
        isRefreshingTeamConfig = false;
    }
}

function renderTeamConfigList(teamConfigs) {
    const container = document.getElementById('team-container');

    if (!teamConfigs || teamConfigs.length === 0) {
        container.innerHTML = `
            <div class="text-center p-8 text-gray-500 italic bg-gray-50 border border-dashed rounded">
                Tidak ada salesman aktif. Silakan tambah salesman terlebih dahulu.
            </div>
        `;
        return;
    }

    // Filter: Tampilkan tim yang punya slot aktif (assigned atau vacant); MPP default = assigned, bisa diedit
    const activeTeams = teamConfigs.filter(team => (team.active_slots ?? team.personnel ?? team.total_slots ?? 0) > 0);

    if (activeTeams.length === 0) {
        container.innerHTML = `
            <div class="text-center p-8 text-gray-500 italic bg-gray-50 border border-dashed rounded">
                Tidak ada salesman slot aktif. Silakan cek master slots & assignment.
            </div>
        `;
        return;
    }

    // Build fixed rows for each team type (only those with personnel)
    let html = '';
    activeTeams.forEach(team => {
        const teamType = team.team_type || 'UNKNOWN';
        const personnel = team.personnel || 0;
        const rawStrategy = (team.strategy || 'NATURAL');
        // Normalize strategy: backward compatibility dengan istilah lama
        let strategy = rawStrategy;
        let sectorMode = 'SEQUENTIAL'; // Default untuk SECTOR

        if (strategy === 'PIZZA WIPER' || strategy === 'PIZZA_WIPER' || strategy === 'SECTOR SEQUENTIAL' || strategy === 'SECTOR_SEQUENTIAL') {
            strategy = 'SECTOR';
            sectorMode = 'SEQUENTIAL';
        } else if (strategy === 'PIZZA BELANG' || strategy === 'PIZZA_BELANG' || strategy === 'SECTOR ALTERNATING' || strategy === 'SECTOR_ALTERNATING') {
            strategy = 'SECTOR';
            sectorMode = 'ALTERNATING';
        } else if (strategy === 'DONUT' || strategy === 'CROSSDOCK') {
            // Legacy: tidak ada implementasi, fallback ke NATURAL
            strategy = 'NATURAL';
        } else if (strategy === 'TRAFFIC' || strategy.includes('TRAFFIC')) {
            strategy = 'TRAFFIC';
        } else if (strategy === 'FLEET_HILBERT' || strategy.includes('FLEET_HILBERT')) {
            strategy = 'FLEET_PARTITION';  // FLEET_HILBERT dihapus, fallback ke FLEET (NATURAL)
        } else if (strategy === 'HILBERT' || strategy.includes('HILBERT')) {
            strategy = 'NATURAL';  // HILBERT dihapus, fallback ke NATURAL
        } else if (strategy.includes('FLEET')) {
            // Keep FLEET strategy name as-is (FLEET_HILBERT, FLEET_TRAFFIC, FLEET_PARTITION, etc.)
            // Engine will parse it and extract inner strategy
            strategy = strategy; // No normalization needed
        }

        const cycle = team.cycle || 'WEEKLY';

        // Normalize admin_lock: backward compatibility (NONE -> TOKO)
        let lockLevel = team.admin_lock || team.lock_level || 'TOKO';
        if (lockLevel === 'NONE') {
            lockLevel = 'TOKO';
        }

        // Normalize split_direction: backward compatibility
        let splitDirection = team.split_direction || team.split_dir || 'VERTICAL';
        if (splitDirection === 'NORTH_SOUTH' || splitDirection === 'N_S' || splitDirection === 'Utara-Selatan') {
            splitDirection = 'VERTICAL';
        } else if (splitDirection === 'EAST_WEST' || splitDirection === 'E_W' || splitDirection === 'Timur-Barat') {
            splitDirection = 'HORIZONTAL';
        }
        const balancePercent = Math.round(((team.balance_ratio ?? 0.8) * 100));
        // NOTE:
        // - Generate-time TSP is removed (per requirement: optimize only after plan is created).
        // - Smoothing uses user-friendly presets; raw neighbor counts are not exposed in UI.
        const smoothingEnabled = !!team.enable_smoothing;
        const smoothingNeighbors = team.smoothing_neighbors ?? 15;
        const smoothLevel = !smoothingEnabled
            ? 'OFF'
            : (Number(smoothingNeighbors) <= 10 ? 'LIGHT' : (Number(smoothingNeighbors) <= 20 ? 'NORMAL' : 'STRONG'));

        // Map cycle to M1/M2
        let cycleValue = 'M1';
        if (cycle.toUpperCase().includes('BI')) {
            cycleValue = 'M2';
        }

        html += `
        <div class="team-grid-18 bg-gray-50 p-2 rounded border" data-team-type="${teamType}">
            <!-- Team Type (Read-Only Badge) -->
            <div class="col-span-2">
                <div class="font-bold text-sm text-gray-800 bg-blue-100 px-2 py-1 rounded text-center">
                    ${teamType}
                </div>
            </div>
            
            <!-- MPP (Editable) - default = assigned, max = active_slots; sama dengan Jml Sales di Division Summary -->
            <div class="col-span-2">
                <input type="number" class="t-count w-full font-bold text-lg text-center text-green-700 bg-green-50 px-2 py-1 rounded border border-green-200 focus:ring-2 focus:ring-green-400 focus:border-green-500"
                     min="0" max="${team.active_slots != null ? team.active_slots : team.total_slots || 99}" value="${personnel}"
                     title="MPP (bisa diedit). Max: ${team.active_slots != null ? team.active_slots : team.total_slots || ''} slot aktif. Sama dengan Jml Sales jika = assigned." />
            </div>
            
            <!-- Strategi (Dropdown) - dengan varian di dropdown terpisah -->
            <div class="col-span-3">
                <select class="t-strat w-full p-1.5 border rounded text-xs bg-white font-semibold">
                    <option value="NATURAL" ${(strategy == 'NATURAL') ? 'selected' : ''}>NATURAL</option>
                    <option value="SECTOR" ${(strategy.includes('SECTOR')) ? 'selected' : ''}>SECTOR</option>
                    <option value="TRAFFIC" ${(strategy == 'TRAFFIC') ? 'selected' : ''}>TRAFFIC</option>
                    <option value="ROAD" ${(strategy == 'ROAD') ? 'selected' : ''}>ROAD (Jalan Raya)</option>
                    <option value="FLEET_PARTITION" ${(strategy == 'FLEET_PARTITION' || (strategy.includes('FLEET') && !strategy.includes('TRAFFIC') && !strategy.includes('SECTOR') && !strategy.includes('ROAD'))) ? 'selected' : ''}>FLEET (NATURAL)</option>
                    <option value="FLEET_TRAFFIC" ${(strategy == 'FLEET_TRAFFIC' || strategy.includes('FLEET_TRAFFIC')) ? 'selected' : ''}>FLEET (TRAFFIC)</option>
                    <option value="FLEET_ROAD" ${(strategy == 'FLEET_ROAD' || strategy.includes('FLEET_ROAD')) ? 'selected' : ''}>FLEET (ROAD)</option>
                    <option value="FLEET_SECTOR_SEQUENTIAL" ${(strategy == 'FLEET_SECTOR_SEQUENTIAL' || (strategy.includes('FLEET') && strategy.includes('SECTOR') && (strategy.includes('SEQUENTIAL') || !strategy.includes('ALTERNATING')))) ? 'selected' : ''}>FLEET (SECTOR SEQUENTIAL)</option>
                    <option value="FLEET_SECTOR_ALTERNATING" ${(strategy == 'FLEET_SECTOR_ALTERNATING' || (strategy.includes('FLEET') && strategy.includes('SECTOR') && strategy.includes('ALTERNATING'))) ? 'selected' : ''}>FLEET (SECTOR ALTERNATING)</option>
                </select>
                <!-- Mode SECTOR (Dropdown) - hanya muncul saat SECTOR dipilih -->
                <select class="t-sector-mode w-full p-1.5 border rounded text-xs bg-white mt-1 ${strategy === 'SECTOR' ? '' : 'hidden'}" style="${strategy === 'SECTOR' ? '' : 'display: none;'}" title="Mode SECTOR">
                    <option value="SEQUENTIAL" ${(sectorMode === 'SEQUENTIAL') ? 'selected' : ''}>SEQUENTIAL</option>
                    <option value="ALTERNATING" ${(sectorMode === 'ALTERNATING') ? 'selected' : ''}>ALTERNATING</option>
                </select>
                <!-- Input n_fleets (Number) - muncul saat FLEET strategy dipilih -->
                <div class="t-fleet-partition mt-1 ${(strategy.includes('FLEET')) ? '' : 'hidden'}" style="${(strategy.includes('FLEET')) ? '' : 'display: none;'}">
                    <label class="text-[10px] text-gray-600 font-semibold block mb-0.5">Jumlah Fleet:</label>
                    <input type="number" class="t-n-fleets w-full p-1.5 border rounded text-xs bg-white font-semibold" 
                           min="2" max="10" value="${team.n_fleets || 2}" 
                           title="Jumlah delivery fleet (2-10). Fleet akan membagi wilayah secara geografis. Inner strategy akan dijalankan di setiap fleet." />
                </div>
                <!-- Split Direction untuk FLEET (Linear Slicing Fallback) - muncul saat FLEET strategy dipilih -->
                <select class="t-fleet-split w-full p-1.5 border rounded text-xs bg-white mt-1 ${(strategy.includes('FLEET')) ? '' : 'hidden'}" 
                        style="${(strategy.includes('FLEET')) ? '' : 'display: none;'}" 
                        title="Arah potongan untuk Linear Slicing (jika admin_lock = TOKO)">
                    <option value="VERTICAL" ${(splitDirection == 'VERTICAL' || splitDirection == 'NORTH_SOUTH' || splitDirection == 'Utara-Selatan' || splitDirection == 'N_S') ? 'selected' : ''}>VERTICAL (Utara-Selatan)</option>
                    <option value="HORIZONTAL" ${(splitDirection == 'HORIZONTAL' || splitDirection == 'EAST_WEST' || splitDirection == 'Timur-Barat' || splitDirection == 'E_W') ? 'selected' : ''}>HORIZONTAL (Timur-Barat)</option>
                </select>
            </div>
            
            <!-- Cycle (Dropdown) -->
            <div class="col-span-2">
                <select class="t-cycle w-full p-1.5 border rounded text-xs font-bold bg-white">
                    <option value="M1" ${cycleValue == 'M1' ? 'selected' : ''}>M1 (Wk)</option>
                    <option value="M2" ${cycleValue == 'M2' ? 'selected' : ''}>M2 (Bi-Wk)</option>
                </select>
            </div>
            
            <!-- Kunci Wilayah (Dropdown) -->
            <!-- Untuk FLEET: Ini adalah "Kunci Armada" (Outer Lock) -->
            <!-- Untuk Non-FLEET: Ini adalah "Kunci Wilayah" biasa -->
            <div class="col-span-2">
                <label class="text-[10px] text-gray-600 font-semibold block mb-0.5 t-lock-label">
                    ${(strategy.includes('FLEET')) ? '🔷 ARMADA (Outer Lock):' : 'Kunci Wilayah:'}
                </label>
                <select class="t-lock w-full p-1.5 border rounded text-xs bg-white font-semibold" 
                        title="${(strategy.includes('FLEET')) ? '🔷 ARMADA: Kunci wilayah untuk MEMBAGI ARMADA menjadi beberapa fleet. Contoh: KECAMATAN = setiap fleet mendapat beberapa kecamatan penuh (tidak split kecamatan antar fleet)' : 'Kunci wilayah untuk clustering'}">
                    <option value="TOKO" ${(lockLevel == 'TOKO' || lockLevel == 'NONE') ? 'selected' : ''}>TOKO</option>
                    <option value="KELURAHAN" ${lockLevel == 'KELURAHAN' ? 'selected' : ''}>KELURAHAN</option>
                    <option value="KECAMATAN" ${lockLevel == 'KECAMATAN' ? 'selected' : ''}>KECAMATAN</option>
                </select>
                <!-- Kunci Sales (Inner Lock) - Hanya muncul saat FLEET strategy dipilih -->
                <label class="text-[10px] text-gray-600 font-semibold block mt-2 mb-0.5 t-sales-lock-label ${(strategy.includes('FLEET')) ? '' : 'hidden'}" 
                       style="${(strategy.includes('FLEET')) ? '' : 'display: none;'}">
                    🔹 SALES (Inner Lock):
                </label>
                <select class="t-sales-lock w-full p-1.5 border rounded text-xs bg-white mt-1 font-semibold ${(strategy.includes('FLEET')) ? '' : 'hidden'}" 
                        style="${(strategy.includes('FLEET')) ? '' : 'display: none;'}" 
                        title="🔹 SALES: Kunci wilayah untuk SALES di DALAM setiap fleet. Contoh: KELURAHAN = setiap sales mendapat beberapa kelurahan penuh (tidak split kelurahan antar sales dalam fleet yang sama)">
                    <option value="TOKO" ${(team.sales_lock == 'TOKO' || !team.sales_lock || team.sales_lock == 'NONE') ? 'selected' : ''}>TOKO</option>
                    <option value="KELURAHAN" ${team.sales_lock == 'KELURAHAN' ? 'selected' : ''}>KELURAHAN</option>
                    <option value="KECAMATAN" ${team.sales_lock == 'KECAMATAN' ? 'selected' : ''}>KECAMATAN</option>
                </select>
            </div>

            <!-- Keseimbangan Beban (Slider) -->
            <div class="col-span-5">
                <div class="flex items-center gap-2">
                    <input class="t-balance w-full" type="range" min="0" max="100" step="5" value="${isNaN(balancePercent) ? 80 : balancePercent}"
                           title="Toleransi Target Sales (0% - 100%). 0% = Natural (Tanpa Batasan)." />
                    <span class="t-balance-label text-[11px] font-bold text-zinc-700 whitespace-nowrap">${isNaN(balancePercent) ? 80 : balancePercent}%</span>
                </div>
            </div>

            <!-- Rapikan (Presets) -->
            <div class="col-span-2">
                <select class="t-smooth-level w-full p-1.5 border rounded text-xs bg-white"
                        title="Rapikan wilayah (anti-confetti). OFF lebih cepat; Ringan/Normal/Kuat makin agresif.">
                    <option value="OFF" ${smoothLevel === 'OFF' ? 'selected' : ''}>OFF</option>
                    <option value="LIGHT" ${smoothLevel === 'LIGHT' ? 'selected' : ''}>Ringan</option>
                    <option value="NORMAL" ${smoothLevel === 'NORMAL' ? 'selected' : ''}>Normal</option>
                    <option value="STRONG" ${smoothLevel === 'STRONG' ? 'selected' : ''}>Kuat</option>
                </select>
            </div>
        </div>
        `;
    });

    container.innerHTML = html;
    // Initialize visibility/labels after render
    initializeTeamConfigRowInteractions();
}

function initializeTeamConfigRowInteractions() {
    const rows = document.querySelectorAll('#team-container > div[data-team-type]');
    rows.forEach(row => {
        const stratEl = row.querySelector('.t-strat');
        if (stratEl) {
            // Remove any inline handler
            stratEl.removeAttribute('onchange');
            // Use event listener instead
            stratEl.addEventListener('change', function () {
                const handler = window.onTeamStrategyChange || onTeamStrategyChange;
                if (typeof handler === 'function') {
                    handler(this);
                } else {
                    console.error('[TEAM-CONFIG] onTeamStrategyChange not available');
                }
            });
            // Initialize visibility - use safe call
            const handler = window.onTeamStrategyChange || onTeamStrategyChange;
            if (typeof handler === 'function') {
                handler(stratEl);
            }
        }
        const balEl = row.querySelector('.t-balance');
        if (balEl) {
            // Force min to 0 to ensure unconstrained strategy is possible
            balEl.setAttribute('min', '0');
            balEl.min = "0";
            console.log('[DEBUG] Force min=0 applied to balance slider. Current min:', balEl.min);

            // Remove any inline handler
            balEl.removeAttribute('oninput');
            // Use event listener instead
            balEl.addEventListener('input', function () {
                const handler = window.onTeamBalanceChange || onTeamBalanceChange;
                if (typeof handler === 'function') {
                    handler(this);
                }
            });
            // Initialize - use safe call
            const handler = window.onTeamBalanceChange || onTeamBalanceChange;
            if (typeof handler === 'function') {
                handler(balEl);
            }
        }
    });
    applyEngineCapabilitiesToTeamRows();
}

async function loadEngineVersionAndSetupUI() {
    try {
        // Satu engine saja (CURRENT); UI sudah menampilkan teks CURRENT
        const engineInput = document.getElementById('inp_engine');
        if (engineInput) engineInput.value = 'CURRENT';
        applyEngineCapabilitiesToTeamRows();
    } catch (e) {
        console.warn('[ENGINE] loadEngineVersionAndSetupUI:', e);
    }
}

async function saveDefaultEngine() {
    // Engine sudah satu (CURRENT); tidak ada pengaturan default
    Swal.fire('Info', 'Engine saat ini: CURRENT (satu engine).', 'info');
}

function applyEngineCapabilitiesToTeamRows() {
    try {
        const rows = document.querySelectorAll('#team-container > div[data-team-type]');
        rows.forEach(row => {
            const smoothLevel = row.querySelector('.t-smooth-level');
            const balance = row.querySelector('.t-balance');
            if (smoothLevel) smoothLevel.disabled = false;
            if (balance) balance.disabled = false;
        });
    } catch (e) {
        console.warn('[ENGINE] applyEngineCapabilities failed:', e);
    }
}

function onTeamStrategyChange(selectEl) {
    // CRITICAL: Expose to window immediately for event handlers
    if (typeof window !== 'undefined') {
        window.onTeamStrategyChange = onTeamStrategyChange;
    }

    try {
        const row = selectEl.closest('div[data-team-type]');
        if (!row) return;
        const strategy = (selectEl.value || '').toUpperCase();
        const sectorModeSelect = row.querySelector('.t-sector-mode');
        const fleetPartitionDiv = row.querySelector('.t-fleet-partition');

        // Tampilkan/sembunyikan dropdown varian berdasarkan strategi
        if (strategy === 'SECTOR') {
            // Tampilkan dropdown SEQUENTIAL/ALTERNATING
            if (sectorModeSelect) {
                sectorModeSelect.style.display = 'block';
                sectorModeSelect.classList.remove('hidden');
            }
            // Sembunyikan input n_fleets
            if (fleetPartitionDiv) {
                fleetPartitionDiv.style.display = 'none';
                fleetPartitionDiv.classList.add('hidden');
            }
        } else if (strategy.includes('FLEET')) {
            // Tampilkan input n_fleets dan split direction untuk FLEET
            if (fleetPartitionDiv) {
                fleetPartitionDiv.style.display = 'block';
                fleetPartitionDiv.classList.remove('hidden');
            }
            // Tampilkan split direction untuk FLEET (untuk linear slicing fallback)
            const fleetSplitSelect = row.querySelector('.t-fleet-split');
            if (fleetSplitSelect) {
                fleetSplitSelect.style.display = 'block';
                fleetSplitSelect.classList.remove('hidden');
            }
            // Tampilkan sales_lock dropdown (Inner Lock) untuk FLEET
            const salesLockSelect = row.querySelector('.t-sales-lock');
            const salesLockLabel = row.querySelector('.t-sales-lock-label');
            if (salesLockSelect) {
                salesLockSelect.style.display = 'block';
                salesLockSelect.classList.remove('hidden');
            }
            if (salesLockLabel) {
                salesLockLabel.style.display = 'block';
                salesLockLabel.classList.remove('hidden');
            }
            // Update label untuk admin_lock menjadi "ARMADA (Outer Lock)"
            const lockLabel = row.querySelector('.t-lock-label');
            if (lockLabel) {
                lockLabel.innerHTML = '🔷 ARMADA (Outer Lock):';
            }
            // Sembunyikan dropdown SECTOR mode
            if (sectorModeSelect) {
                sectorModeSelect.style.display = 'none';
                sectorModeSelect.classList.add('hidden');
            }
        } else {
            // NATURAL, TRAFFIC - sembunyikan dropdown varian
            if (sectorModeSelect) {
                sectorModeSelect.style.display = 'none';
                sectorModeSelect.classList.add('hidden');
            }
            // Sembunyikan input n_fleets dan fleet split direction
            if (fleetPartitionDiv) {
                fleetPartitionDiv.style.display = 'none';
                fleetPartitionDiv.classList.add('hidden');
            }
            const fleetSplitSelect = row.querySelector('.t-fleet-split');
            if (fleetSplitSelect) {
                fleetSplitSelect.style.display = 'none';
                fleetSplitSelect.classList.add('hidden');
            }
            // Sembunyikan sales_lock dropdown (hanya untuk FLEET)
            const salesLockSelect = row.querySelector('.t-sales-lock');
            const salesLockLabel = row.querySelector('.t-sales-lock-label');
            if (salesLockSelect) {
                salesLockSelect.style.display = 'none';
                salesLockSelect.classList.add('hidden');
            }
            if (salesLockLabel) {
                salesLockLabel.style.display = 'none';
                salesLockLabel.classList.add('hidden');
            }
            // Update label untuk admin_lock kembali ke "Kunci Wilayah"
            const lockLabel = row.querySelector('.t-lock-label');
            if (lockLabel) {
                lockLabel.innerHTML = 'Kunci Wilayah:';
            }
        }
    } catch (e) {
        console.warn('[TEAM-CONFIG] Strategy change failed:', e);
    }
}

// CRITICAL: Expose to window for inline event handlers
if (typeof window !== 'undefined') {
    window.onTeamStrategyChange = onTeamStrategyChange;
}

function onBufferChange(inputEl) {
    try {
        const v = parseInt(inputEl.value || '15', 10);
        const label = document.getElementById('inp_buffer_label');
        if (label) label.textContent = `${isNaN(v) ? 15 : v}%`;
    } catch (e) {
        console.warn('[PLAN] Buffer change failed:', e);
    }
}

function onTeamBalanceChange(inputEl) {
    try {
        const row = inputEl.closest('div[data-team-type]');
        if (!row) return;
        const label = row.querySelector('.t-balance-label');
        if (label) label.textContent = `${parseInt(inputEl.value || '80', 10)}%`;
    } catch (e) {
        console.warn('[TEAM-CONFIG] Balance change failed:', e);
    }
}

// CRITICAL: Expose to window for event handlers
if (typeof window !== 'undefined') {
    window.onTeamBalanceChange = onTeamBalanceChange;
}

function toggleUploadPanel() {
    try {
        const uploadPanel = document.getElementById('upload-panel');
        if (!uploadPanel) {
            console.error('[UPLOAD] upload-panel element not found');
            Swal.fire('Error', 'Panel upload tidak ditemukan', 'error');
            return;
        }
        // Toggle visibility
        const isHidden = uploadPanel.classList.contains('hidden');
        if (isHidden) {
            uploadPanel.classList.remove('hidden');
            console.log('[UPLOAD] Panel shown');
        } else {
            uploadPanel.classList.add('hidden');
            console.log('[UPLOAD] Panel hidden');
        }
    } catch (e) {
        console.error('[UPLOAD] Error toggling upload panel:', e);
        Swal.fire('Error', 'Gagal menampilkan panel upload', 'error');
    }
}

// =======================================================
// --- ACTIONS -------------------------------------------
// =======================================================

// =======================================================
// --- UPLOAD DATA WITH STAGING & PREVIEW ----------------
// =======================================================

async function uploadData() {
    const fileInput = document.getElementById('file_upload');
    if (!fileInput.files[0] || !currentDepoId) {
        Swal.fire('Warning', 'Pilih File & Depo', 'warning');
        return;
    }

    const fd = new FormData();
    fd.append('file', fileInput.files[0]);

    Swal.fire({
        title: 'Uploading & Validating...',
        html: 'Sedang melakukan reverse geocoding via GADM...',
        didOpen: () => Swal.showLoading()
    });

    try {
        const res = await authenticatedFetch(`/api/upload-preview?depo_id=${currentDepoId}`, {
            method: 'POST',
            body: fd
        });

        const data = await res.json();

        if (!res.ok) {
            // Extract error message from different possible formats
            let errorMsg = 'Upload failed';
            if (data.detail) {
                errorMsg = typeof data.detail === 'string' ? data.detail : JSON.stringify(data.detail);
            } else if (data.message) {
                errorMsg = data.message;
            } else if (data.error) {
                errorMsg = data.error;
            }
            console.error('[UPLOAD] Error response:', data);
            throw new Error(errorMsg);
        }

        console.log('[UPLOAD] Preview data received:', data);

        // Close loading dialog
        Swal.close();

        // Show preview modal
        showStagingPreview(data);

    } catch (e) {
        console.error('[UPLOAD] Upload error:', e);
        Swal.fire({
            icon: 'error',
            title: 'Gagal Upload',
            text: e.message || 'Terjadi kesalahan saat upload file',
            footer: 'Pastikan file Excel memiliki format yang benar'
        });
    }
}

// ✅ CRITICAL: Define showKecamatanDetail IMMEDIATELY and expose to window
// This MUST be available before generateGroupingSummary is called
// because generateGroupingSummary generates HTML that may reference this function
if (typeof window !== 'undefined') {
    window.showKecamatanDetail = function showKecamatanDetail(kota, kecamatan, index) {
        const validRecords = window.stagingValidRecords || [];

        // Filter stores for this kota + kecamatan
        const stores = validRecords.filter(row => {
            return row.kota === kota && row.kecamatan === kecamatan;
        });

        console.log('[DETAIL] Showing detail for:', kota, kecamatan, stores.length);

        if (stores.length === 0) {
            Swal.fire('Info', 'Tidak ada data toko untuk ditampilkan', 'info');
            return;
        }

        // Build table HTML
        let tableHTML = `
        <div class="max-h-96 overflow-auto border rounded">
            <table class="w-full text-xs border-collapse">
                <thead class="bg-slate-100 sticky top-0">
                    <tr>
                        <th class="border px-2 py-2 text-left font-bold">Customer Code</th>
                        <th class="border px-2 py-2 text-left font-bold">Customer Name</th>
                        <th class="border px-2 py-2 text-center font-bold">Latitude</th>
                        <th class="border px-2 py-2 text-center font-bold">Longitude</th>
                        <th class="border px-2 py-2 text-left font-bold">Role</th>
                        <th class="border px-2 py-2 text-left font-bold">Type</th>
                        <th class="border px-2 py-2 text-left font-bold bg-green-50">Kelurahan</th>
                    </tr>
                </thead>
                <tbody>
    `;

        stores.forEach(store => {
            tableHTML += `
            <tr class="hover:bg-slate-50">
                <td class="border px-2 py-2 font-mono text-xs">${escapeHtml(store.customer_code || '-')}</td>
                <td class="border px-2 py-2">${escapeHtml(store.customer_name || '-')}</td>
                <td class="border px-2 py-2 text-center font-mono text-xs">${store.latitude?.toFixed(4) || '-'}</td>
                <td class="border px-2 py-2 text-center font-mono text-xs">${store.longitude?.toFixed(4) || '-'}</td>
                <td class="border px-2 py-2">${store.div_sls || '-'}</td>
                <td class="border px-2 py-2">${store.type || '-'}</td>
                <td class="border px-2 py-2 bg-green-50">${store.kelurahan || '-'}</td>
            </tr>
        `;
        });

        tableHTML += `
                </tbody>
            </table>
        </div>
    `;

        // Show modal with SweetAlert2
        Swal.fire({
            title: `<div class="text-left">
            <div class="text-sm font-bold text-slate-600">Detail Toko</div>
            <div class="text-lg font-bold text-blue-700 mt-1">${kota} - ${kecamatan}</div>
            <div class="text-xs text-slate-500 mt-1">${stores.length} toko</div>
        </div>`,
            html: tableHTML,
            width: '900px',
            showCloseButton: true,
            showConfirmButton: false,
            customClass: {
                popup: 'text-left',
                htmlContainer: 'mt-2'
            }
        });
    };
}

function generateGroupingSummary(preview) {
    // Filter only VALID records
    const validRecords = preview.filter(row => row.staging_status === 'VALID');

    if (validRecords.length === 0) {
        return '';
    }

    // Store valid records globally for detail modal
    window.stagingValidRecords = validRecords;

    // Group by Kota -> Kecamatan with store details
    const groupedData = [];
    const kotaKecamatanMap = {};

    validRecords.forEach(row => {
        const kota = row.kota || 'UNKNOWN';
        const kecamatan = row.kecamatan || 'UNKNOWN';
        const key = `${kota}|||${kecamatan}`; // Use ||| as separator

        if (!kotaKecamatanMap[key]) {
            kotaKecamatanMap[key] = {
                kota: kota,
                kecamatan: kecamatan,
                count: 0,
                stores: []
            };
        }

        kotaKecamatanMap[key].count++;
        kotaKecamatanMap[key].stores.push(row);
    });

    // Convert to array for sorting
    Object.keys(kotaKecamatanMap).forEach(key => {
        groupedData.push(kotaKecamatanMap[key]);
    });

    // Sort by kota, then kecamatan
    groupedData.sort((a, b) => {
        if (a.kota !== b.kota) return a.kota.localeCompare(b.kota);
        return a.kecamatan.localeCompare(b.kecamatan);
    });

    console.log('[GROUPING] Grouped data:', groupedData);

    // Detect minority cities (highlight yellow)
    const kotaCounts = {};
    groupedData.forEach(item => {
        if (!kotaCounts[item.kota]) {
            kotaCounts[item.kota] = 0;
        }
        kotaCounts[item.kota] += item.count;
    });

    const totalStores = Object.values(kotaCounts).reduce((a, b) => a + b, 0);
    const avgStoresPerKota = totalStores / Object.keys(kotaCounts).length;

    // Mark kota with < 20% of average as "minority"
    const minorityKotas = Object.keys(kotaCounts).filter(kota => {
        return kotaCounts[kota] < (avgStoresPerKota * 0.2) && Object.keys(kotaCounts).length > 1;
    });

    console.log('[GROUPING] Minority cities:', minorityKotas);

    // Build HTML - Flat Table
    let html = `
        <div class="mb-6">
            <h3 class="text-sm font-bold text-slate-800 mb-3 flex items-center gap-2">
                <i class="fas fa-map-marked-alt text-green-600"></i> 
                Ringkasan Wilayah (Hasil Reverse Geocoding)
            </h3>
            <p class="text-xs text-slate-500 mb-4">
                <i class="fas fa-info-circle"></i> 
                Verifikasi apakah koordinat jatuh di kota/kecamatan yang sesuai. 
                <span class="bg-yellow-100 px-2 py-0.5 rounded">Highlight kuning</span> = Kota minoritas (klik Detail untuk cek!).
            </p>
            
            <div class="border rounded-lg overflow-hidden">
                <table class="w-full text-xs">
                    <thead class="bg-slate-100 sticky top-0">
                        <tr>
                            <th class="border px-3 py-2 text-left font-bold">Kota</th>
                            <th class="border px-3 py-2 text-left font-bold">Kecamatan</th>
                            <th class="border px-3 py-2 text-center font-bold w-24">Jumlah Toko</th>
                            <th class="border px-3 py-2 text-center font-bold w-24">Action</th>
                        </tr>
                    </thead>
                    <tbody>
    `;

    // Render rows
    groupedData.forEach((item, index) => {
        const isMinority = minorityKotas.includes(item.kota);
        const rowClass = isMinority ? 'bg-yellow-50' : '';
        const kotaBadge = isMinority ? '<span class="text-xs bg-yellow-600 text-white px-1.5 py-0.5 rounded font-bold ml-1">⚠️</span>' : '';

        html += `
            <tr class="${rowClass} hover:bg-slate-100 transition">
                <td class="border px-3 py-2 font-bold ${isMinority ? 'text-yellow-900' : 'text-slate-700'}">
                    ${item.kota}${kotaBadge}
                </td>
                <td class="border px-3 py-2">${item.kecamatan}</td>
                <td class="border px-3 py-2 text-center font-bold">${item.count}</td>
                <td class="border px-3 py-2 text-center">
                    <button 
                        data-kota="${escapeHtml(item.kota || '')}"
                        data-kecamatan="${escapeHtml(item.kecamatan || '')}"
                        data-index="${index}"
                        class="btn-show-kecamatan-detail text-blue-600 hover:text-blue-800 hover:underline font-bold text-xs">
                        [Detail]
                    </button>
                </td>
            </tr>
        `;
    });

    html += `
                    </tbody>
                </table>
            </div>
        </div>
    `;

    return html;
}

window.toggleRawDataTable = function toggleRawDataTable() {
    const container = document.getElementById('raw-data-container');
    const chevron = document.getElementById('raw-data-chevron');

    if (container.classList.contains('hidden')) {
        container.classList.remove('hidden');
        chevron.classList.add('rotate-180');
    } else {
        container.classList.add('hidden');
        chevron.classList.remove('rotate-180');
    }
}

function showStagingPreview(data) {
    const modal = document.getElementById('staging-preview-modal');
    const summaryDiv = document.getElementById('staging-summary');
    const contentDiv = document.getElementById('staging-preview-content');
    const commitBtn = document.getElementById('btn-commit-staging');
    const footerMsg = document.getElementById('staging-footer-message');

    // Ensure modal displays correctly when shown
    if (modal) {
        modal.style.display = 'flex';
    }

    const summary = data.summary || {};
    const preview = data.preview || [];
    const previewInfo = data.preview_info || {};

    const totalCount = summary.total || 0;
    const validCount = summary.valid || 0;
    const errorCount = summary.error || 0;

    console.log('[PREVIEW] Summary:', summary);
    console.log('[PREVIEW] Preview rows:', preview.length);
    console.log('[PREVIEW] Preview info:', previewInfo);

    // ✅ NEW: Show warning if there are errors beyond preview limit
    if (previewInfo.has_more_errors) {
        const hiddenErrors = previewInfo.error_rows_count - previewInfo.error_rows_shown;
        Swal.fire({
            icon: 'warning',
            title: '⚠️ Beberapa Error Tidak Terlihat',
            html: `Ada <strong>${hiddenErrors}</strong> error rows yang tidak ditampilkan karena melebihi limit preview (${previewInfo.error_rows_shown} dari ${previewInfo.error_rows_count} error ditampilkan).<br><br>Perbaiki error yang terlihat terlebih dahulu, lalu upload ulang untuk melihat error lainnya.`,
            confirmButtonText: 'OK',
            confirmButtonColor: '#3b82f6'
        });
    }

    // 1. Populate Summary Stats
    summaryDiv.innerHTML = `
        <div class="bg-blue-100 border-l-4 border-blue-600 p-4 rounded">
            <div class="text-xs text-blue-600 font-bold mb-1">Total Upload</div>
            <div class="text-2xl font-bold text-blue-800">${totalCount}</div>
        </div>
        <div class="bg-green-100 border-l-4 border-green-600 p-4 rounded">
            <div class="text-xs text-green-600 font-bold mb-1">✅ Valid</div>
            <div class="text-2xl font-bold text-green-800">${validCount}</div>
        </div>
        <div class="bg-red-100 border-l-4 border-red-600 p-4 rounded">
            <div class="text-xs text-red-600 font-bold mb-1">❌ Error</div>
            <div class="text-2xl font-bold text-red-800">${errorCount}</div>
        </div>
    `;

    // ✅ NEW: Update footer message with preview info
    if (previewInfo.total_rows) {
        const previewInfoEl = document.getElementById('staging-preview-info');
        if (previewInfoEl) {
            let infoText = `(Menampilkan ${preview.length} dari ${previewInfo.total_rows} rows`;
            if (previewInfo.has_more_valid) {
                const hiddenValid = previewInfo.valid_rows_total - previewInfo.valid_rows_shown;
                infoText += ` - ${hiddenValid} valid rows tidak ditampilkan (limit preview)`;
            }
            if (previewInfo.error_rows_count > 0) {
                infoText += ` - ${previewInfo.error_rows_shown} error rows ditampilkan (semua error selalu ditampilkan)`;
            }
            infoText += ')';
            previewInfoEl.textContent = infoText;
        }
    }

    // 2. Generate Grouping Summary (if all VALID)
    let groupingSummaryHTML = '';
    if (validCount > 0 && errorCount === 0) {
        groupingSummaryHTML = generateGroupingSummary(preview);
    }

    // 3. Build full table content (grouping summary + raw data)
    let fullTableHTML = '';

    // Add grouping summary first (if exists)
    if (groupingSummaryHTML) {
        fullTableHTML = groupingSummaryHTML;
    }

    // Add accordion for raw data table
    fullTableHTML += `
        <div class="mt-6 border-t pt-4">
            <button onclick="toggleRawDataTable()" class="w-full text-left px-4 py-2 bg-slate-100 hover:bg-slate-200 rounded flex items-center justify-between transition text-sm font-bold text-slate-700">
                <span><i class="fas fa-list mr-2"></i> Detail Raw Data (${preview.length} rows)</span>
                <i class="fas fa-chevron-down transition-transform" id="raw-data-chevron"></i>
            </button>
            <div id="raw-data-container" class="hidden mt-2 border rounded overflow-auto max-h-96">
    `;

    // 4. Populate Raw Data Table Rows
    if (preview.length === 0) {
        fullTableHTML += `
            <table class="w-full text-xs border-collapse">
                <tbody>
                    <tr>
                        <td colspan="11" class="border px-4 py-8 text-center text-slate-500">
                            <i class="fas fa-inbox text-4xl mb-2"></i>
                            <div>Tidak ada data untuk ditampilkan</div>
                        </td>
                    </tr>
                </tbody>
            </table>
        `;
    } else {
        const rawTableRows = preview.map(row => {
            const isError = row.staging_status === 'ERROR';
            const rowClass = isError ? 'bg-red-50' : 'bg-green-50';
            const statusBadge = isError
                ? '<span class="px-2 py-1 bg-red-600 text-white rounded text-xs font-bold">ERROR</span>'
                : '<span class="px-2 py-1 bg-green-600 text-white rounded text-xs font-bold">VALID</span>';

            // ✅ NEW: Format distance_km
            const distanceDisplay = row.distance_km !== null && row.distance_km !== undefined
                ? `<span class="font-mono font-bold ${row.distance_km > 100 ? 'text-orange-600' : row.distance_km > 50 ? 'text-yellow-600' : 'text-green-600'}">${row.distance_km.toFixed(1)} km</span>`
                : '<span class="text-slate-400">-</span>';

            return `
                <tr class="${rowClass}">
                    <td class="border px-2 py-2">${statusBadge}</td>
                    <td class="border px-2 py-2 font-mono">${escapeHtml(row.customer_code || '-')}</td>
                    <td class="border px-2 py-2">${escapeHtml(row.customer_name || '-')}</td>
                    <td class="border px-2 py-2 text-center font-mono text-xs">${row.latitude?.toFixed(4) || '-'}</td>
                    <td class="border px-2 py-2 text-center font-mono text-xs">${row.longitude?.toFixed(4) || '-'}</td>
                    <td class="border px-2 py-2 text-center font-bold">${distanceDisplay}</td>
                    <td class="border px-2 py-2">${row.div_sls || '-'}</td>
                    <td class="border px-2 py-2">${row.type || '-'}</td>
                    <td class="border px-2 py-2 ${isError ? '' : 'bg-green-100 font-bold'}">${row.kelurahan || '-'}</td>
                    <td class="border px-2 py-2 ${isError ? '' : 'bg-green-100'}">${row.kecamatan || '-'}</td>
                    <td class="border px-2 py-2 ${isError ? '' : 'bg-green-100'}">${row.kota || '-'}</td>
                    <td class="border px-2 py-2 text-xs ${isError ? 'text-red-600 font-bold' : 'text-slate-500'}">
                        ${row.error_message || '-'}
                    </td>
                </tr>
            `;
        }).join('');

        fullTableHTML += `
            <table class="w-full text-xs border-collapse">
                <thead class="bg-slate-100 sticky top-0">
                    <tr>
                        <th class="border px-2 py-2 text-left font-bold">Status</th>
                        <th class="border px-2 py-2 text-left font-bold">Customer Code</th>
                        <th class="border px-2 py-2 text-left font-bold">Customer Name</th>
                        <th class="border px-2 py-2 text-center font-bold">Lat</th>
                        <th class="border px-2 py-2 text-center font-bold">Lon</th>
                        <th class="border px-2 py-2 text-center font-bold">📏 Jarak (km)</th>
                        <th class="border px-2 py-2 text-left font-bold">Role</th>
                        <th class="border px-2 py-2 text-left font-bold">Type</th>
                        <th class="border px-2 py-2 text-left font-bold bg-green-50">🗺️ Kelurahan</th>
                        <th class="border px-2 py-2 text-left font-bold bg-green-50">🗺️ Kecamatan</th>
                        <th class="border px-2 py-2 text-left font-bold bg-green-50">🗺️ Kota</th>
                        <th class="border px-2 py-2 text-left font-bold">Note</th>
                    </tr>
                </thead>
                <tbody>
                    ${rawTableRows}
                </tbody>
            </table>
        `;
    }

    fullTableHTML += `
            </div>
        </div>
    `;

    // Set full HTML to content container
    contentDiv.innerHTML = fullTableHTML;

    // ✅ CRITICAL: Remove any inline onclick handlers that might still exist
    // This is a safety measure in case cached HTML still has old onclick handlers
    const allButtons = contentDiv.querySelectorAll('button[onclick]');
    allButtons.forEach(btn => {
        if (btn.getAttribute('onclick') && btn.getAttribute('onclick').includes('showKecamatanDetail')) {
            console.warn('[CLEANUP] Removing old inline onclick from button:', btn);
            btn.removeAttribute('onclick');
            // Add data attributes if they don't exist
            if (!btn.hasAttribute('data-kota')) {
                // Try to extract from onclick string (fallback)
                const onclickStr = btn.getAttribute('onclick') || '';
                const match = onclickStr.match(/showKecamatanDetail\(['"]([^'"]+)['"],\s*['"]([^'"]+)['"],\s*(\d+)\)/);
                if (match) {
                    btn.setAttribute('data-kota', match[1]);
                    btn.setAttribute('data-kecamatan', match[2]);
                    btn.setAttribute('data-index', match[3]);
                    btn.classList.add('btn-show-kecamatan-detail');
                }
            }
        }
    });

    // ✅ CRITICAL: Add event listeners for dynamically generated buttons
    // Use event delegation to handle clicks on buttons with class 'btn-show-kecamatan-detail'
    // Note: modal already declared at start of showStagingPreview
    if (modal) {
        // Use a named function to allow removal if needed
        function handleKecamatanDetailClick(e) {
            // Check if clicked element or its parent has the class
            const button = e.target.closest('.btn-show-kecamatan-detail');
            if (button) {
                e.preventDefault();
                e.stopPropagation();

                const kota = button.getAttribute('data-kota') || '';
                const kecamatan = button.getAttribute('data-kecamatan') || '';
                const index = parseInt(button.getAttribute('data-index') || '0');

                console.log('[CLICK] Button clicked:', kota, kecamatan, index);
                if (window.showKecamatanDetail && typeof window.showKecamatanDetail === 'function') {
                    window.showKecamatanDetail(kota, kecamatan, index);
                } else {
                    console.error('[ERROR] showKecamatanDetail function not found!', window.showKecamatanDetail);
                    Swal.fire('Error', 'Fungsi showKecamatanDetail tidak ditemukan. Silakan refresh halaman (Ctrl+F5).', 'error');
                }
            }
        }

        // Remove any existing listener first (if we stored a reference)
        if (modal._kecamatanDetailHandler) {
            modal.removeEventListener('click', modal._kecamatanDetailHandler);
        }

        // Add new listener
        modal.addEventListener('click', handleKecamatanDetailClick);
        modal._kecamatanDetailHandler = handleKecamatanDetailClick; // Store reference for cleanup

        console.log('[EVENT] Event listener attached to modal for btn-show-kecamatan-detail');
    } else {
        console.error('[ERROR] staging-preview-modal not found!');
    }

    // 5. Enable/Disable Commit Button
    if (errorCount > 0) {
        commitBtn.disabled = true;
        commitBtn.classList.add('opacity-50', 'cursor-not-allowed');
        footerMsg.innerHTML = `
            <i class="fas fa-exclamation-triangle text-red-600"></i> 
            <span class="text-red-600 font-bold">Ada ${errorCount} data ERROR. Perbaiki Excel dan upload ulang!</span>
        `;
    } else {
        commitBtn.disabled = false;
        commitBtn.classList.remove('opacity-50', 'cursor-not-allowed');
        footerMsg.innerHTML = `
            <i class="fas fa-check-circle text-green-600"></i> 
            <span class="text-green-600 font-bold">Semua data VALID! Klik "PROSES & SIMPAN" untuk melanjutkan.</span>
        `;
    }

    // 4. Show Modal
    if (modal) {
        modal.classList.remove('hidden');
        modal.style.display = 'flex';
    }
}

function closeStagingPreview() {
    const modal = document.getElementById('staging-preview-modal');
    if (modal) {
        modal.classList.add('hidden');
        modal.style.display = 'none';
    }
}

async function commitStagingData() {
    if (!currentDepoId) {
        Swal.fire('Error', 'Depo ID tidak ditemukan', 'error');
        return;
    }

    Swal.fire({
        title: 'Memproses Data...',
        html: 'Menyimpan data VALID ke database...',
        didOpen: () => Swal.showLoading()
    });

    try {
        const res = await authenticatedFetch(`/api/commit-staging?depo_id=${currentDepoId}`, {
            method: 'POST'
        });
        const data = await res.json();

        if (!res.ok) {
            throw new Error(data.detail || data.message || 'Commit failed');
        }

        console.log('[COMMIT] Success:', data);

        // Close modal
        closeStagingPreview();

        // Show success message
        Swal.fire({
            icon: 'success',
            title: 'Berhasil!',
            html: `${data.message}<br><br><strong>${data.inserted}</strong> toko telah disimpan.`,
            confirmButtonText: 'OK'
        });

        // Refresh depo data
        onDepoChange();

        // Refresh planning summaries if we're in planning tab
        const configSection = document.getElementById('view-config');
        if (configSection && !configSection.classList.contains('hidden')) {
            setTimeout(() => {
                if (typeof window.loadPlanningCustomerSummary === 'function') {
                    window.loadPlanningCustomerSummary(currentDepoId);
                }
                if (typeof window.loadPlanningDivisionTopSummary === 'function') {
                    window.loadPlanningDivisionTopSummary(currentDepoId);
                }
            }, 300);
        }

        // Close upload panel
        toggleUploadPanel();

    } catch (e) {
        Swal.fire({
            icon: 'error',
            title: 'Gagal Commit',
            text: e.message
        });
    }
}

// ========================================
// PLAN CREATION HELPER FUNCTIONS (Refactored for Single Responsibility)
// ========================================

function collectTeamConfigs() {
    /**
     * Collect team configurations from DOM elements.
     * @returns {Array} Array of team configuration objects
     */
    const teams = [];
    const teamRows = document.querySelectorAll('#team-container > div[data-team-type]');

    if (teamRows.length === 0) {
        return null; // Signal that team config is not loaded
    }

    teamRows.forEach(el => {
        const teamType = el.getAttribute('data-team-type');
        const countEl = el.querySelector('.t-count');
        // MPP bisa diedit: baca dari value (input) atau fallback data-personnel (legacy)
        const count = countEl && countEl.value !== undefined
            ? (parseInt(countEl.value, 10) || 0)
            : (parseInt(countEl?.getAttribute('data-personnel'), 10) || 0);

        if (count > 0) {
            const baseStrategy = (el.querySelector('.t-strat')?.value || 'NATURAL').toUpperCase();
            let strategy = baseStrategy;

            if (baseStrategy === 'SECTOR') {
                const sectorMode = (el.querySelector('.t-sector-mode')?.value || 'SEQUENTIAL').toUpperCase();
                strategy = `SECTOR ${sectorMode}`;
            }

            const splitDirection = (el.querySelector('.t-fleet-split')?.value || 'VERTICAL');
            const adminLock = (el.querySelector('.t-lock')?.value || 'TOKO');
            const balancePercent = parseInt(el.querySelector('.t-balance')?.value || '80', 10);
            const balanceRatio = Math.max(0.5, Math.min(1.0, (isNaN(balancePercent) ? 80 : balancePercent) / 100));
            const visitOrderMode = 'SORT';
            const smoothLevel = (el.querySelector('.t-smooth-level')?.value || 'OFF').toUpperCase();
            const enableSmoothing = smoothLevel !== 'OFF';
            const smoothingNeighbors = (
                smoothLevel === 'LIGHT' ? 7 :
                    smoothLevel === 'NORMAL' ? 15 :
                        smoothLevel === 'STRONG' ? 25 :
                            15
            );

            // ✅ NEW: Get n_fleets for FLEET strategies
            let nFleets = null;
            if (baseStrategy.includes('FLEET')) {
                const nFleetsInput = el.querySelector('.t-n-fleets');
                if (nFleetsInput) {
                    nFleets = parseInt(nFleetsInput.value || '2', 10);
                    // Validate: must be between 2 and 10 (minimum 2 for partitioning)
                    nFleets = Math.max(2, Math.min(10, isNaN(nFleets) ? 2 : nFleets));
                } else {
                    nFleets = 2; // Default
                }
            }

            // ✅ NEW: Get split_direction for FLEET (for linear slicing fallback)
            if (baseStrategy.includes('FLEET')) {
                const fleetSplitSelect = el.querySelector('.t-fleet-split');
                if (fleetSplitSelect) {
                    splitDirection = fleetSplitSelect.value || 'VERTICAL';
                }
            }

            // ✅ NEW: Get sales_lock for FLEET (Inner Lock for sales within fleet)
            let salesLock = null;
            if (baseStrategy.includes('FLEET')) {
                const salesLockSelect = el.querySelector('.t-sales-lock');
                if (salesLockSelect) {
                    salesLock = salesLockSelect.value || 'TOKO';
                } else {
                    salesLock = 'TOKO'; // Default
                }
            }

            const cycleVal = el.querySelector('.t-cycle')?.value;
            const teamConfig = {
                flags: [teamType],
                personnel: count,
                strategy: strategy,
                cycle: (cycleVal === 'M1' || cycleVal === 'M2') ? cycleVal : 'M1',
                split_direction: splitDirection,
                admin_lock: adminLock,
                balance_ratio: balanceRatio,
                visit_order_mode: visitOrderMode,
                enable_smoothing: enableSmoothing,
                smoothing_neighbors: smoothingNeighbors,
                lock_level: adminLock
            };

            // ✅ NEW: Add n_fleets and sales_lock only if FLEET strategy
            if (nFleets !== null) {
                teamConfig.n_fleets = nFleets;
            }
            if (salesLock !== null) {
                teamConfig.sales_lock = salesLock;
            }

            teams.push(teamConfig);
        }
    });

    return teams.length > 0 ? teams : null;
}

function buildPlanPayload(teams, jobId) {
    /**
     * Build plan creation payload from teams and form inputs.
     * @param {Array} teams - Array of team configurations
     * @param {string} jobId - Job ID for progress tracking
     * @returns {Object} Plan creation payload
     */
    const workDaysRaw = parseInt(document.getElementById('inp_days')?.value, 10);
    const bufferRaw = parseInt(document.getElementById('inp_buffer')?.value || '15', 10);
    return {
        depo_id: String(currentDepoId ?? ''),
        effective_date: document.getElementById('inp_date')?.value || null,
        work_days: (Number.isInteger(workDaysRaw) && workDaysRaw >= 1 && workDaysRaw <= 7) ? workDaysRaw : 6,
        target_buffer_percent: (Number.isInteger(bufferRaw) && bufferRaw >= 0 && bufferRaw <= 100) ? bufferRaw : 15,
        engine_version: (document.getElementById('inp_engine')?.value || 'CURRENT'),
        sales_teams: teams,
        job_id: jobId
    };
}

// REMOVED: Progress modal helper functions
// Progress tracking tetap dilakukan di backend untuk logging, tapi tidak ditampilkan di frontend

async function runEngine() {
    /**
     * Main orchestrator function for plan creation.
     * Simplified: No progress modal, just wait for response.
     */
    if (!currentDepoId || currentDepoId === '') {
        return Swal.fire('Warning', 'Pilih Depo dulu dari header.', 'warning');
    }
    // Collect team configs
    const teams = collectTeamConfigs();
    if (teams === null) {
        return Swal.fire('Warning', 'Team config belum dimuat. Klik Refresh di Step 3.', 'warning');
    }

    if (teams.length === 0) {
        return Swal.fire('Warning', 'Tidak ada team dengan salesman assigned.', 'warning');
    }

    // Generate job ID (untuk backend logging, tidak digunakan di frontend)
    const jobId = `create-plan-${currentDepoId}-${Date.now()}`;

    // Build payload
    const payload = buildPlanPayload(teams, jobId);

    // Show loading indicator via Swal
    Swal.fire({
        title: 'Memproses Plan Routing...',
        text: 'Mohon tunggu, proses bisa memakan waktu.',
        allowOutsideClick: false,
        allowEscapeKey: false,
        showConfirmButton: false,
        didOpen: () => {
            Swal.showLoading();
        }
    });

    try {
        // Call API - wait for response
        const res = await authenticatedFetch(`${API_URL}/api/create-plan`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(payload)
        });
        const json = await res.json();

        // Close loading
        Swal.close();

        if (res.ok) {
            // Update global state
            globalData = json.data;
            window.globalData = json.data; // CRITICAL: Expose to window for map-view.js
            currentPlanId = json.plan_id;
            window.currentPlanId = json.plan_id;
            if (globalData.length) globalData.forEach(r => r.plan_id = json.plan_id);

            // Save to localStorage
            localStorage.setItem('lastPlanId', json.plan_id);
            localStorage.setItem('lastDepoId', currentDepoId);

            // Refresh plans list
            await loadPlansList(currentDepoId);
            syncPlanSelectors(json.plan_id);

            // Get plan details and show detail panel
            const plansRes = await authenticatedFetch(`${API_URL}/api/plans?depo_id=${currentDepoId}`);
            const plansJson = await plansRes.json();
            const planDetail = plansJson.plans.find(p => p.id === json.plan_id);
            if (planDetail) {
                showDetailPanel(planDetail);
            }

            // Show success message (dan peringatan jika ada toko yang tidak ikut)
            const summary = json.summary || {};
            const exclFlags = summary.stores_excluded_by_flags || 0;
            const exclCoords = summary.stores_excluded_by_coords || 0;
            if (exclFlags > 0 || exclCoords > 0) {
                let detail = `${summary.stores_assigned ?? globalData.length} toko ter-assign.`;
                let footer = '';
                if (exclFlags > 0) {
                    const divVals = (summary.excluded_div_sls_values || []).join(', ');
                    const teamFlags = (summary.team_flags || []).join(', ');
                    detail += ` ${exclFlags} toko tidak ikut: div_sls tidak cocok dengan flags tim.`;
                    if (divVals) detail += ` div_sls di toko (tidak cocok): ${divVals}.`;
                    if (teamFlags) detail += ` Flags tim: ${teamFlags}.`;
                    footer = 'Tambah tim dengan flag yang sesuai, atau samakan nilai div_sls di data toko dengan flags tim.';
                }
                if (exclCoords > 0) {
                    const byInvalid = summary.stores_excluded_by_invalid_coords || 0;
                    const byDistance = summary.stores_excluded_by_distance || 0;
                    const maxKm = summary.max_distance_km_used;
                    const sample = (summary.excluded_coords_sample || []).slice(0, 5).join(', ');
                    if (byDistance > 0) {
                        detail += ` ${byDistance} toko tidak ikut: jarak dari depo > ${maxKm} km.`;
                        if (footer) footer += ' ';
                        footer += 'Naikkan max_distance_km di master_depos atau DEFAULT_MAX_DISTANCE_KM di .env.';
                    }
                    if (byInvalid > 0) {
                        detail += ` ${byInvalid} toko tidak ikut: koordinat invalid.${sample ? ' Contoh: ' + sample : ''}`;
                        if (footer) footer += ' ';
                        footer += (footer ? ' ' : '') + 'Cek latitude & longitude di master_stores.';
                    }
                    if (byInvalid === 0 && byDistance === 0 && exclCoords > 0) {
                        detail += ` ${exclCoords} toko tidak ikut (koordinat/jarak).${sample ? ' Contoh: ' + sample : ''}`;
                        footer += (footer ? ' ' : '') + 'Cek koordinat dan batas jarak depo.';
                    }
                }
                Swal.fire({
                    icon: 'success',
                    title: 'Rute Terbentuk',
                    text: detail,
                    footer: footer || undefined
                });
            } else {
                Swal.fire('Sukses', 'Rute Terbentuk.', 'success');
            }
            switchTab('map');
            renderMap();
        } else {
            const msg = (res.status === 422 && json.detail) ? (Array.isArray(json.detail) ? json.detail.map(e => e.loc?.join('.') + ': ' + e.msg).join('\n') : json.detail) : (json.detail || 'Gagal membuat plan');
            Swal.fire('Error', msg, 'error');
        }
    } catch (e) {
        Swal.close();
        Swal.fire('Error', e.message || 'Terjadi kesalahan saat membuat plan', 'error');
    }
}

// =======================================================
// --- PROGRESS MODAL FUNCTIONS (REMOVED) ---------------
// =======================================================
// REMOVED: Progress modal functions sudah dihapus
// Progress tracking tetap dilakukan di backend untuk logging, tapi tidak ditampilkan di frontend
// User hanya melihat loading indicator sederhana dan hasil akhir (success/error)

function downloadTemplate() {
    // NEW: Template WITHOUT wilayah columns (auto-filled by reverse geocoding)
    const ws = XLSX.utils.json_to_sheet([{
        "customer_code": "C001",
        "customer_name": "Toko Contoh A",
        "latitude": -8.1234,
        "longitude": 113.5678,
        "div_sls": "AEPDA",
        "type": "RT-S"
    }]);

    // Add header styling/explanation (optional)
    const headerRow = [
        "customer_code",
        "customer_name",
        "latitude",
        "longitude",
        "div_sls",
        "type"
    ];

    const wb = XLSX.utils.book_new();
    XLSX.utils.book_append_sheet(wb, ws, "Data Toko");

    // Add info sheet
    const infoSheet = XLSX.utils.json_to_sheet([
        {
            "INFO": "Template Upload JKS Engine V2",
            "VALUE": "Reverse Geocoding Otomatis via GADM"
        },
        {
            "INFO": "customer_code",
            "VALUE": "Kode toko (wajib, unique)"
        },
        {
            "INFO": "customer_name",
            "VALUE": "Nama toko (wajib)"
        },
        {
            "INFO": "latitude",
            "VALUE": "Koordinat Lat (wajib, desimal, contoh: -8.1234)"
        },
        {
            "INFO": "longitude",
            "VALUE": "Koordinat Lon (wajib, desimal, contoh: 113.5678)"
        },
        {
            "INFO": "div_sls",
            "VALUE": "Divisi Sales (AEPDA, TX2DA, TX3DA, dst)"
        },
        {
            "INFO": "type",
            "VALUE": "Tipe toko (RT-S, RT-L, dst)"
        },
        {},
        {
            "INFO": "⚠️ PENTING",
            "VALUE": "Kolom Kelurahan, Kecamatan, Kota TIDAK PERLU diisi!"
        },
        {
            "INFO": "✅ Auto-filled",
            "VALUE": "Sistem akan otomatis mencari wilayah berdasarkan Lat/Long"
        }
    ]);
    XLSX.utils.book_append_sheet(wb, infoSheet, "Info");

    XLSX.writeFile(wb, "Template_Upload_JKS.xlsx");

    Swal.fire({
        icon: 'success',
        title: 'Template Downloaded!',
        html: 'Template telah didownload.<br><small class="text-slate-500">Wilayah akan otomatis terisi saat upload (Reverse Geocoding via GADM)</small>',
        confirmButtonText: 'OK'
    });
}

// =======================================================
// --- ADJUSTMENT FUNCTIONS ------------------------------
// =======================================================

window.submitAdjustment = async function (e) {
    e.preventDefault();
    const formData = new FormData(e.target);

    // Ambil plan_id dari data yang sedang aktif
    const planId = globalData.length > 0 ? globalData[0].plan_id : null;
    if (!planId) return Swal.fire('Error', 'Plan ID tidak ditemukan (Generate dulu).', 'error');

    const payload = {
        plan_id: planId,
        customer_code: formData.get('customer_code'),
        target_sales_name: formData.get('target_sales'), // Pastikan name di HTML form sesuai
        target_day: formData.get('target_day'),
        target_pekan: formData.get('target_pekan')
    };

    closeAdjustmentModal();
    Swal.fire({
        title: 'Menyimpan...',
        text: 'Update database...',
        allowOutsideClick: false,
        didOpen: () => Swal.showLoading()
    });

    try {
        const res = await authenticatedFetch(`${API_URL}/api/adjust-store`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(payload)
        });

        // Parse JSON only if response has content
        let json = {};
        const contentType = res.headers.get('content-type');
        if (contentType && contentType.includes('application/json')) {
            const text = await res.text();
            if (text) {
                try {
                    json = JSON.parse(text);
                } catch (e) {
                    console.warn('[ADJUST] Response is not JSON:', text.substring(0, 100));
                    json = { detail: text || 'Gagal memindahkan toko' };
                }
            }
        } else {
            const text = await res.text();
            json = { detail: text || 'Server returned non-JSON response' };
        }

        if (res.ok) {
            console.log('[ADJUST] ✅ API call successful, reloading data...');

            // RELOAD DATA (Bukan Generate Ulang!)
            const reloaded = await reloadPlanData(planId);

            if (reloaded) {
                console.log('[ADJUST] ✅ Data reloaded successfully');
                // Small delay to ensure UI is updated (optimized: reduced from 200ms to 100ms)
                await new Promise(resolve => setTimeout(resolve, 100));

                Swal.fire({
                    title: 'Berhasil!',
                    text: json.message || 'Toko berhasil dipindah.',
                    icon: 'success',
                    timer: 1500,
                    showConfirmButton: false
                });
            } else {
                console.error('[ADJUST] ❌ Failed to reload data');
                Swal.fire('Warning', 'Data tersimpan tapi gagal refresh tampilan. Silakan refresh browser.', 'warning');
            }
        } else {
            const errorMsg = json.detail || json.message || 'Gagal memindahkan toko';
            console.error('[ADJUST] Error response:', json);
            throw new Error(errorMsg);
        }
    } catch (err) {
        console.error('[ADJUST] Error:', err);
        Swal.fire('Gagal', err.message || 'Terjadi kesalahan saat memindahkan toko', 'error');
    }
}

// Make functions available globally for popup marker onclick handlers
window.openAdjustmentModal = function (customerCode) {
    const toko = globalData.find(r => r.customer_code === customerCode);
    if (!toko) return Swal.fire('Error', 'Toko tidak ditemukan.', 'error');

    const cleanCurrentSales = getCleanSalesName(toko.Sales_Name);
    const uniqueSales = Array.from(new Set(globalData.map(r => r.Sales_Name))).sort();

    let salesOptions = '';
    uniqueSales.forEach(fullName => {
        const cleanName = getCleanSalesName(fullName);
        const selected = (fullName === toko.Sales_Name) ? 'selected' : '';
        salesOptions += `<option value="${fullName}" ${selected}>${cleanName}</option>`;
    });

    const days = ['Senin', 'Selasa', 'Rabu', 'Kamis', 'Jumat', 'Sabtu'];
    let dayOptions = '';
    days.forEach(d => {
        const selected = (d === toko.Hari) ? 'selected' : '';
        dayOptions += `<option value="${d}" ${selected}>${d}</option>`;
    });

    // Tentukan pekan saat ini
    let currentPekan = 'weekly';
    if (toko.Visit_Ganjil && toko.Visit_Genap) {
        currentPekan = 'weekly';
    } else if (toko.Visit_Ganjil) {
        currentPekan = 'ganjil';
    } else if (toko.Visit_Genap) {
        currentPekan = 'genap';
    }

    let pekanOptions = '';
    pekanOptions += `<option value="weekly" ${currentPekan === 'weekly' ? 'selected' : ''}>Weekly (Ganjil & Genap)</option>`;
    pekanOptions += `<option value="ganjil" ${currentPekan === 'ganjil' ? 'selected' : ''}>Ganjil</option>`;
    pekanOptions += `<option value="genap" ${currentPekan === 'genap' ? 'selected' : ''}>Genap</option>`;

    const modalHtml = `
        <div class="flex justify-between items-center border-b pb-3 mb-4">
            <h3 class="text-lg font-bold text-slate-800">Adjustment: ${escapeHtml(toko.customer_name || '')}</h3>
            <button onclick="closeAdjustmentModal()" class="text-gray-400 hover:text-red-500"><i class="fas fa-times"></i></button>
        </div>
        <form id="adjustment-form" onsubmit="submitAdjustment(event)">
            <input type="hidden" name="customer_code" value="${escapeHtml(customerCode)}">
            <div class="space-y-4">
                <div><label class="block text-xs font-bold text-gray-500 mb-1">PINDAH KE SALES</label><select name="target_sales" class="w-full p-2 border rounded bg-white text-sm font-bold text-slate-700">${salesOptions}</select></div>
                <div><label class="block text-xs font-bold text-gray-500 mb-1">PINDAH KE HARI</label><select name="target_day" class="w-full p-2 border rounded bg-white text-sm font-bold text-slate-700">${dayOptions}</select></div>
                <div><label class="block text-xs font-bold text-gray-500 mb-1">PINDAH KE PEKAN</label><select name="target_pekan" class="w-full p-2 border rounded bg-white text-sm font-bold text-slate-700">${pekanOptions}</select></div>
                <div class="pt-4 flex justify-end gap-2"><button type="button" onclick="closeAdjustmentModal()" class="px-4 py-2 text-gray-600 hover:bg-gray-100 rounded text-sm font-bold">Batal</button><button type="submit" class="px-4 py-2 bg-blue-600 hover:bg-blue-700 text-white rounded text-sm font-bold shadow">Simpan & Hitung Ulang</button></div>
            </div>
        </form>`;
    document.getElementById('adjustment-modal-content').innerHTML = modalHtml;
    const modal = document.getElementById('adjustment-modal');
    modal.classList.remove('hidden');
    modal.style.display = 'flex';
}

window.closeAdjustmentModal = function () {
    const modal = document.getElementById('adjustment-modal');
    modal.classList.add('hidden');
    modal.style.display = 'none';
    document.getElementById('adjustment-modal-content').innerHTML = '';
}

// =======================================================
// --- ADD STORE FUNCTIONS ------------------------------
// =======================================================

async function openAddStoreModal() {
    if (!globalData || !globalData.length) {
        return Swal.fire('Info', 'Load plan terlebih dahulu untuk menambahkan toko.', 'info');
    }

    const planId = globalData[0].plan_id;
    if (!planId) {
        return Swal.fire('Error', 'Plan ID tidak ditemukan.', 'error');
    }

    // Get unique sales for dropdown
    const uniqueSales = Array.from(new Set(globalData.map(r => r.Sales_Name))).sort();
    let salesOptions = '';
    uniqueSales.forEach(fullName => {
        const cleanName = getCleanSalesName(fullName);
        salesOptions += `<option value="${fullName}">${cleanName}</option>`;
    });

    const days = ['Senin', 'Selasa', 'Rabu', 'Kamis', 'Jumat', 'Sabtu'];
    let dayOptions = '';
    days.forEach(d => {
        dayOptions += `<option value="${d}">${d}</option>`;
    });

    const modalContent = `
        <div class="p-6">
            <div class="flex justify-between items-center border-b pb-4 mb-6">
                <div>
                    <h3 class="text-xl font-bold text-slate-800 flex items-center gap-2">
                        <i class="fas fa-plus-circle text-green-600"></i> Tambah Toko ke Plan
                    </h3>
                    <p class="text-xs text-gray-500 mt-1">Cari toko dari master_stores yang belum ada di plan</p>
                </div>
                <button onclick="closeAddStoreModal()" class="text-gray-400 hover:text-red-500 text-xl">
                    <i class="fas fa-times"></i>
                </button>
            </div>
            
            <form id="add-store-form" onsubmit="submitAddStore(event)">
                <input type="hidden" name="plan_id" value="${planId}">
                
                <div class="space-y-4">
                    <div>
                        <label class="block text-xs font-bold text-gray-500 mb-1">CARI TOKO</label>
                        <div class="flex gap-2">
                            <input type="text" id="store-search-input" 
                                placeholder="Masukkan customer code atau nama toko..." 
                                class="flex-1 p-2 border rounded bg-white text-sm"
                                onkeyup="searchStoresForAdd(event)">
                            <button type="button" onclick="searchStoresForAdd()" 
                                class="px-4 py-2 bg-blue-600 text-white rounded text-sm font-bold hover:bg-blue-700">
                                <i class="fas fa-search"></i> Cari
                            </button>
                        </div>
                        <p class="text-xs text-gray-400 mt-1">Toko yang sudah ada di plan tidak akan muncul</p>
                    </div>
                    
                    <div id="store-search-results" class="max-h-60 overflow-y-auto border rounded p-2 bg-gray-50">
                        <p class="text-xs text-gray-500 text-center py-4">Masukkan keyword untuk mencari toko...</p>
                    </div>
                    
                    <div id="selected-store-info" class="hidden p-4 bg-blue-50 border border-blue-200 rounded">
                        <p class="text-sm font-bold text-blue-800 mb-2">Toko Terpilih:</p>
                        <div id="selected-store-details" class="text-xs text-blue-700"></div>
                    </div>
                    
                    <div class="border-t pt-4 space-y-3">
                        <div>
                            <label class="block text-xs font-bold text-gray-500 mb-1">ASSIGN KE SALES</label>
                            <select name="target_sales" required class="w-full p-2 border rounded bg-white text-sm font-bold text-slate-700">
                                <option value="">-- Pilih Sales --</option>
                                ${salesOptions}
                            </select>
                        </div>
                        <div>
                            <label class="block text-xs font-bold text-gray-500 mb-1">ASSIGN KE HARI</label>
                            <select name="target_day" required class="w-full p-2 border rounded bg-white text-sm font-bold text-slate-700">
                                <option value="">-- Pilih Hari --</option>
                                ${dayOptions}
                            </select>
                        </div>
                        <div>
                            <label class="block text-xs font-bold text-gray-500 mb-1">ASSIGN KE PEKAN</label>
                            <select name="target_pekan" required class="w-full p-2 border rounded bg-white text-sm font-bold text-slate-700">
                                <option value="">-- Pilih Pekan --</option>
                                <option value="weekly">Weekly (Ganjil & Genap)</option>
                                <option value="ganjil">Ganjil</option>
                                <option value="genap">Genap</option>
                            </select>
                        </div>
                    </div>
                    
                    <div class="mt-6 flex justify-end gap-3 border-t pt-4">
                        <button type="button" onclick="closeAddStoreModal()" class="px-4 py-2 text-gray-600 hover:bg-gray-100 rounded text-sm font-bold">
                            Batal
                        </button>
                        <button type="submit" id="btn-submit-add-store" disabled
                            class="px-6 py-2 bg-green-600 hover:bg-green-700 text-white rounded text-sm font-bold shadow disabled:bg-gray-300 disabled:cursor-not-allowed">
                            <i class="fas fa-plus mr-1.5"></i> Tambah ke Plan
                        </button>
                    </div>
                </div>
            </form>
        </div>
    `;

    document.getElementById('add-store-modal-content').innerHTML = modalContent;

    // Show modal
    const modal = document.getElementById('add-store-modal');
    modal.classList.remove('hidden');
    modal.style.display = 'flex';

    // Store selected customer_code globally
    window.selectedStoreForAdd = null;
}

function closeAddStoreModal() {
    const modal = document.getElementById('add-store-modal');
    if (modal) {
        modal.classList.add('hidden');
        modal.style.display = 'none';
    }
    const content = document.getElementById('add-store-modal-content');
    if (content) {
        content.innerHTML = '';
    }
    window.selectedStoreForAdd = null;
}

async function searchStoresForAdd(event) {
    if (event && event.key !== 'Enter' && event.type === 'keyup') {
        return; // Only search on Enter or button click
    }

    const searchInput = document.getElementById('store-search-input');
    const searchTerm = searchInput?.value?.trim() || '';
    const resultsDiv = document.getElementById('store-search-results');

    if (!searchTerm || searchTerm.length < 2) {
        resultsDiv.innerHTML = '<p class="text-xs text-gray-500 text-center py-4">Masukkan minimal 2 karakter untuk mencari...</p>';
        return;
    }

    if (!globalData || !globalData.length) {
        resultsDiv.innerHTML = '<p class="text-xs text-red-500 text-center py-4">Plan belum dimuat</p>';
        return;
    }

    const planId = globalData[0].plan_id;
    const depoId = currentDepoId;

    if (!planId || !depoId) {
        resultsDiv.innerHTML = '<p class="text-xs text-red-500 text-center py-4">Plan atau Depo tidak ditemukan</p>';
        return;
    }

    try {
        resultsDiv.innerHTML = '<p class="text-xs text-gray-500 text-center py-4"><i class="fas fa-spinner fa-spin"></i> Mencari toko...</p>';

        const res = await authenticatedFetch(
            `${API_URL}/api/search-stores-not-in-plan?plan_id=${planId}&depo_id=${depoId}&search=${encodeURIComponent(searchTerm)}&limit=50`
        );
        const json = await res.json();

        if (!res.ok) {
            throw new Error(json.detail || 'Gagal mencari toko');
        }

        const stores = json.stores || [];

        if (stores.length === 0) {
            resultsDiv.innerHTML = '<p class="text-xs text-gray-500 text-center py-4">Toko tidak ditemukan atau sudah ada di plan</p>';
            return;
        }

        let html = '<div class="space-y-2">';
        stores.forEach(store => {
            const invalidBadge = store.has_invalid_coords
                ? '<span class="text-xs text-yellow-600 bg-yellow-100 px-2 py-0.5 rounded"><i class="fas fa-exclamation-triangle"></i> Koordinat invalid</span>'
                : '';
            html += `
                <div onclick="selectStoreForAdd(${JSON.stringify(store.customer_code)}, ${JSON.stringify(store.customer_name)}, ${store.has_invalid_coords})" 
                    class="p-3 border rounded cursor-pointer hover:bg-blue-50 transition">
                    <div class="flex justify-between items-start">
                        <div>
                            <p class="font-bold text-sm text-slate-800">${escapeHtml(store.customer_code || '')}</p>
                            <p class="text-xs text-gray-600">${escapeHtml(store.customer_name || '')}</p>
                            <p class="text-xs text-gray-500 mt-1">${escapeHtml(store.kelurahan || '')} - ${escapeHtml(store.kecamatan || '')}</p>
                        </div>
                        ${invalidBadge}
                    </div>
                </div>
            `;
        });
        html += '</div>';
        resultsDiv.innerHTML = html;

    } catch (err) {
        resultsDiv.innerHTML = `<p class="text-xs text-red-500 text-center py-4">Error: ${escapeHtml(err.message || 'Unknown error')}</p>`;
    }
}

function selectStoreForAdd(customerCode, customerName, hasInvalidCoords) {
    window.selectedStoreForAdd = customerCode;

    const infoDiv = document.getElementById('selected-store-info');
    const detailsDiv = document.getElementById('selected-store-details');
    const submitBtn = document.getElementById('btn-submit-add-store');

    if (hasInvalidCoords) {
        detailsDiv.innerHTML = `
            <p><strong>${escapeHtml(customerCode)}</strong> - ${escapeHtml(customerName)}</p>
            <p class="text-yellow-700 mt-1">
                <i class="fas fa-exclamation-triangle"></i> 
                <strong>Warning:</strong> Koordinat invalid. Toko akan ditambahkan tapi tidak muncul di peta sampai koordinat diperbaiki.
            </p>
        `;
    } else {
        detailsDiv.innerHTML = `<p><strong>${escapeHtml(customerCode)}</strong> - ${escapeHtml(customerName)}</p>`;
    }

    infoDiv.classList.remove('hidden');
    submitBtn.disabled = false;

    // Add hidden input for customer_code
    const form = document.getElementById('add-store-form');
    let hiddenInput = form.querySelector('input[name="customer_code"]');
    if (!hiddenInput) {
        hiddenInput = document.createElement('input');
        hiddenInput.type = 'hidden';
        hiddenInput.name = 'customer_code';
        form.appendChild(hiddenInput);
    }
    hiddenInput.value = customerCode;
}

async function submitAddStore(e) {
    e.preventDefault();
    const formData = new FormData(e.target);

    if (!window.selectedStoreForAdd) {
        return Swal.fire('Error', 'Pilih toko terlebih dahulu.', 'error');
    }

    const planId = formData.get('plan_id');
    const customerCode = formData.get('customer_code') || window.selectedStoreForAdd;

    const payload = {
        plan_id: planId,
        customer_code: customerCode,
        target_sales_name: formData.get('target_sales'),
        target_day: formData.get('target_day'),
        target_pekan: formData.get('target_pekan')
    };

    closeAddStoreModal();
    Swal.fire({
        title: 'Menambahkan...',
        text: 'Menambahkan toko ke plan...',
        allowOutsideClick: false,
        didOpen: () => Swal.showLoading()
    });

    try {
        const res = await authenticatedFetch(`${API_URL}/api/add-store`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(payload)
        });
        const json = await res.json();

        if (res.ok) {
            // RELOAD DATA
            const reloaded = await reloadPlanData(planId);

            if (reloaded) {
                let message = 'Toko berhasil ditambahkan ke plan.';
                if (json.warning) {
                    message += `\n\n⚠️ ${json.warning}`;
                }

                Swal.fire({
                    title: 'Berhasil!',
                    text: message,
                    icon: 'success',
                    timer: 3000
                });
            } else {
                Swal.fire('Warning', 'Data tersimpan tapi gagal refresh tampilan. Silakan refresh browser.', 'warning');
            }
        } else {
            throw new Error(json.detail || 'Gagal menambahkan toko');
        }
    } catch (err) {
        Swal.fire('Gagal', err.message, 'error');
    }
}

// =======================================================
// --- REMOVE STORE FUNCTIONS ---------------------------
// =======================================================

// =======================================================
// --- SWAP STORES FUNCTIONS ----------------------------
// =======================================================

window.openSwapModal = function (customerCode1) {
    const toko1 = globalData.find(r => r.customer_code === customerCode1);
    if (!toko1) return Swal.fire('Error', 'Toko tidak ditemukan.', 'error');

    if (!globalData || !globalData.length) {
        return Swal.fire('Info', 'Load plan terlebih dahulu.', 'info');
    }

    const planId = globalData[0].plan_id;
    if (!planId) {
        return Swal.fire('Error', 'Plan ID tidak ditemukan.', 'error');
    }

    // Get unique sales for dropdown
    const uniqueSales = Array.from(new Set(globalData.map(r => r.Sales_Name))).sort();
    let salesOptions = '';
    uniqueSales.forEach(fullName => {
        const cleanName = getCleanSalesName(fullName);
        salesOptions += `<option value="${fullName}">${cleanName}</option>`;
    });

    const modalContent = `
        <div class="p-6">
            <div class="flex justify-between items-center border-b pb-4 mb-6">
                <div>
                    <h3 class="text-xl font-bold text-slate-800 flex items-center gap-2">
                        <i class="fas fa-sync-alt text-purple-600"></i> Tukar Assignment
                    </h3>
                    <p class="text-xs text-gray-500 mt-1">Pilih 2 toko untuk menukar assignment mereka</p>
                </div>
                <button onclick="closeSwapModal()" class="text-gray-400 hover:text-red-500 text-xl">
                    <i class="fas fa-times"></i>
                </button>
            </div>
            
            <form id="swap-stores-form" onsubmit="submitSwapStores(event)">
                <input type="hidden" name="plan_id" value="${escapeHtml(planId)}">
                <input type="hidden" name="customer_code_1" value="${escapeHtml(customerCode1)}">
                
                <div class="space-y-4">
                    <div class="p-4 bg-blue-50 border border-blue-200 rounded">
                        <p class="text-xs font-bold text-blue-800 mb-2">TOKO PERTAMA (Sudah Dipilih):</p>
                        <p class="text-sm font-bold text-blue-900">${escapeHtml(toko1.customer_code)} - ${escapeHtml(toko1.customer_name)}</p>
                        <p class="text-xs text-blue-700 mt-1">
                            ${escapeHtml(getCleanSalesName(toko1.Sales_Name))} | ${escapeHtml(toko1.Hari)} | 
                            ${(toko1.Visit_Ganjil && toko1.Visit_Genap) ? 'Weekly' : (toko1.Visit_Ganjil ? 'Ganjil' : 'Genap')}
                        </p>
                    </div>
                    
                    <div>
                        <label class="block text-xs font-bold text-gray-500 mb-1">PILIH TOKO KEDUA</label>
                        <select name="customer_code_2" required id="swap-store-2-select" 
                            class="w-full p-2 border rounded bg-white text-sm font-bold text-slate-700"
                            onchange="updateSwapPreview()">
                            <option value="">-- Pilih Toko Kedua --</option>
                        </select>
                    </div>
                    
                    <div id="swap-preview" class="hidden p-4 bg-green-50 border border-green-200 rounded">
                        <p class="text-xs font-bold text-green-800 mb-2">PREVIEW TUKAR:</p>
                        <div id="swap-preview-content" class="text-xs text-green-700"></div>
                    </div>
                    
                    <div class="mt-6 flex justify-end gap-3 border-t pt-4">
                        <button type="button" onclick="closeSwapModal()" class="px-4 py-2 text-gray-600 hover:bg-gray-100 rounded text-sm font-bold">
                            Batal
                        </button>
                        <button type="submit" class="px-6 py-2 bg-purple-600 hover:bg-purple-700 text-white rounded text-sm font-bold shadow">
                            <i class="fas fa-sync-alt mr-1.5"></i> Tukar Assignment
                        </button>
                    </div>
                </div>
            </form>
        </div>
    `;

    document.getElementById('swap-stores-modal-content').innerHTML = modalContent;

    // Populate store options (exclude toko1)
    const select = document.getElementById('swap-store-2-select');
    globalData.forEach(toko => {
        if (toko.customer_code !== customerCode1) {
            const option = document.createElement('option');
            option.value = toko.customer_code;
            option.textContent = `${toko.customer_code} - ${toko.customer_name} (${getCleanSalesName(toko.Sales_Name)} | ${toko.Hari})`;
            select.appendChild(option);
        }
    });

    // Show modal
    const modal = document.getElementById('swap-stores-modal');
    modal.classList.remove('hidden');
    modal.style.display = 'flex';
}

window.closeSwapModal = function () {
    const modal = document.getElementById('swap-stores-modal');
    if (modal) {
        modal.classList.add('hidden');
        modal.style.display = 'none';
    }
    const content = document.getElementById('swap-stores-modal-content');
    if (content) {
        content.innerHTML = '';
    }
}

window.updateSwapPreview = function () {
    const form = document.getElementById('swap-stores-form');
    const customerCode1 = form.querySelector('input[name="customer_code_1"]').value;
    const customerCode2 = form.querySelector('select[name="customer_code_2"]').value;

    const previewDiv = document.getElementById('swap-preview');
    const previewContent = document.getElementById('swap-preview-content');

    if (!customerCode2) {
        previewDiv.classList.add('hidden');
        return;
    }

    const toko1 = globalData.find(r => r.customer_code === customerCode1);
    const toko2 = globalData.find(r => r.customer_code === customerCode2);

    if (!toko1 || !toko2) {
        previewDiv.classList.add('hidden');
        return;
    }

    previewContent.innerHTML = `
        <div class="space-y-2">
            <div>
                <strong>${escapeHtml(toko1.customer_code)}</strong> akan menjadi:<br>
                ${escapeHtml(getCleanSalesName(toko2.Sales_Name))} | ${escapeHtml(toko2.Hari)} | 
                ${(toko2.Visit_Ganjil && toko2.Visit_Genap) ? 'Weekly' : (toko2.Visit_Ganjil ? 'Ganjil' : 'Genap')}
            </div>
            <div>
                <strong>${escapeHtml(toko2.customer_code)}</strong> akan menjadi:<br>
                ${escapeHtml(getCleanSalesName(toko1.Sales_Name))} | ${escapeHtml(toko1.Hari)} | 
                ${(toko1.Visit_Ganjil && toko1.Visit_Genap) ? 'Weekly' : (toko1.Visit_Ganjil ? 'Ganjil' : 'Genap')}
            </div>
        </div>
    `;
    previewDiv.classList.remove('hidden');
}

window.submitSwapStores = async function (e) {
    e.preventDefault();
    const formData = new FormData(e.target);

    const planId = formData.get('plan_id');
    const customerCode1 = formData.get('customer_code_1');
    const customerCode2 = formData.get('customer_code_2');

    if (!customerCode2) {
        return Swal.fire('Error', 'Pilih toko kedua terlebih dahulu.', 'error');
    }

    if (customerCode1 === customerCode2) {
        return Swal.fire('Error', 'Tidak bisa menukar toko dengan dirinya sendiri.', 'error');
    }

    const payload = {
        plan_id: planId,
        customer_code_1: customerCode1,
        customer_code_2: customerCode2
    };

    closeSwapModal();
    Swal.fire({
        title: 'Menukar...',
        text: 'Menukar assignment toko...',
        allowOutsideClick: false,
        didOpen: () => Swal.showLoading()
    });

    try {
        const res = await authenticatedFetch(`${API_URL}/api/swap-stores`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(payload)
        });

        // Parse JSON only if response has content
        let json = {};
        const contentType = res.headers.get('content-type');
        if (contentType && contentType.includes('application/json')) {
            const text = await res.text();
            if (text) {
                try {
                    json = JSON.parse(text);
                } catch (e) {
                    console.warn('[SWAP] Response is not JSON:', text.substring(0, 100));
                    json = { detail: text || 'Gagal menukar assignment' };
                }
            }
        } else {
            const text = await res.text();
            json = { detail: text || 'Server returned non-JSON response' };
        }

        if (res.ok) {
            console.log('[SWAP] ✅ API call successful, reloading data...');

            // RELOAD DATA
            const reloaded = await reloadPlanData(planId);

            if (reloaded) {
                console.log('[SWAP] ✅ Data reloaded successfully');
                // Small delay to ensure UI is updated (optimized: reduced from 200ms to 100ms)
                await new Promise(resolve => setTimeout(resolve, 100));

                Swal.fire({
                    title: 'Berhasil!',
                    text: json.message || 'Assignment toko berhasil ditukar.',
                    icon: 'success',
                    timer: 2000,
                    showConfirmButton: false
                });
            } else {
                console.error('[SWAP] ❌ Failed to reload data');
                Swal.fire('Warning', 'Data tersimpan tapi gagal refresh tampilan. Silakan refresh browser.', 'warning');
            }
        } else {
            const errorMsg = json.detail || json.message || 'Gagal menukar assignment';
            console.error('[SWAP] Error response:', json);
            throw new Error(errorMsg);
        }
    } catch (err) {
        console.error('[SWAP] Error:', err);
        Swal.fire('Gagal', err.message || 'Terjadi kesalahan saat menukar assignment', 'error');
    }
}

// =======================================================
// --- CLONE STORE FUNCTIONS -----------------------------
// =======================================================

window.openCloneModal = function (customerCode) {
    const toko = globalData.find(r => r.customer_code === customerCode);
    if (!toko) return Swal.fire('Error', 'Toko tidak ditemukan.', 'error');

    const cleanCurrentSales = getCleanSalesName(toko.Sales_Name);
    const uniqueSales = Array.from(new Set(globalData.map(r => r.Sales_Name))).sort();

    let salesOptions = '';
    uniqueSales.forEach(fullName => {
        const cleanName = getCleanSalesName(fullName);
        salesOptions += `<option value="${fullName}">${cleanName}</option>`;
    });

    const days = ['Senin', 'Selasa', 'Rabu', 'Kamis', 'Jumat', 'Sabtu'];
    let dayOptions = '';
    days.forEach(d => {
        dayOptions += `<option value="${d}">${d}</option>`;
    });

    let currentPekan = 'weekly';
    if (toko.Visit_Ganjil && toko.Visit_Genap) {
        currentPekan = 'weekly';
    } else if (toko.Visit_Ganjil) {
        currentPekan = 'ganjil';
    } else if (toko.Visit_Genap) {
        currentPekan = 'genap';
    }

    let pekanOptions = '';
    pekanOptions += `<option value="weekly" ${currentPekan === 'weekly' ? 'selected' : ''}>Weekly (Ganjil & Genap)</option>`;
    pekanOptions += `<option value="ganjil" ${currentPekan === 'ganjil' ? 'selected' : ''}>Ganjil</option>`;
    pekanOptions += `<option value="genap" ${currentPekan === 'genap' ? 'selected' : ''}>Genap</option>`;

    const modalHtml = `
        <div class="p-6">
            <div class="flex justify-between items-center border-b pb-3 mb-4">
                <div>
                    <h3 class="text-lg font-bold text-slate-800">Clone: ${escapeHtml(toko.customer_name || '')}</h3>
                    <p class="text-xs text-gray-500 mt-1">Toko asli tetap ada, akan dibuat duplikat dengan assignment baru</p>
                </div>
                <button onclick="closeCloneModal()" class="text-gray-400 hover:text-red-500"><i class="fas fa-times"></i></button>
            </div>
            <form id="clone-form" onsubmit="submitCloneStore(event)">
                <input type="hidden" name="customer_code" value="${escapeHtml(customerCode)}">
                <div class="space-y-4">
                    <div class="p-3 bg-blue-50 border border-blue-200 rounded">
                        <p class="text-xs font-bold text-blue-800 mb-1">TOKO ASLI:</p>
                        <p class="text-sm text-blue-900">${escapeHtml(cleanCurrentSales)} | ${escapeHtml(toko.Hari)} | ${currentPekan === 'weekly' ? 'Weekly' : (currentPekan === 'ganjil' ? 'Ganjil' : 'Genap')}</p>
                    </div>
                    <div><label class="block text-xs font-bold text-gray-500 mb-1">CLONE KE SALES</label><select name="target_sales" required class="w-full p-2 border rounded bg-white text-sm font-bold text-slate-700">${salesOptions}</select></div>
                    <div><label class="block text-xs font-bold text-gray-500 mb-1">CLONE KE HARI</label><select name="target_day" required class="w-full p-2 border rounded bg-white text-sm font-bold text-slate-700">${dayOptions}</select></div>
                    <div><label class="block text-xs font-bold text-gray-500 mb-1">CLONE KE PEKAN</label><select name="target_pekan" required class="w-full p-2 border rounded bg-white text-sm font-bold text-slate-700">${pekanOptions}</select></div>
                    <div class="pt-4 flex justify-end gap-2">
                        <button type="button" onclick="closeCloneModal()" class="px-4 py-2 text-gray-600 hover:bg-gray-100 rounded text-sm font-bold">Batal</button>
                        <button type="submit" class="px-4 py-2 bg-indigo-600 hover:bg-indigo-700 text-white rounded text-sm font-bold shadow">
                            <i class="fas fa-copy mr-1"></i> Clone
                        </button>
                    </div>
                </div>
            </form>
        </div>`;
    document.getElementById('clone-store-modal-content').innerHTML = modalHtml;
    const modal = document.getElementById('clone-store-modal');
    modal.classList.remove('hidden');
    modal.style.display = 'flex';
}

window.closeCloneModal = function () {
    const modal = document.getElementById('clone-store-modal');
    modal.classList.add('hidden');
    modal.style.display = 'none';
    document.getElementById('clone-store-modal-content').innerHTML = '';
}

window.submitCloneStore = async function (e) {
    e.preventDefault();
    const formData = new FormData(e.target);

    const planId = globalData.length > 0 ? globalData[0].plan_id : null;
    if (!planId) return Swal.fire('Error', 'Plan ID tidak ditemukan (Generate dulu).', 'error');

    const payload = {
        plan_id: planId,
        customer_code: formData.get('customer_code'),
        target_sales_name: formData.get('target_sales'),
        target_day: formData.get('target_day'),
        target_pekan: formData.get('target_pekan')
    };

    closeCloneModal();
    Swal.fire({
        title: 'Cloning...',
        text: 'Membuat clone toko...',
        allowOutsideClick: false,
        didOpen: () => Swal.showLoading()
    });

    try {
        const res = await authenticatedFetch(`${API_URL}/api/clone-store`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(payload)
        });

        // Parse JSON only if response has content
        let json = {};
        const contentType = res.headers.get('content-type');
        if (contentType && contentType.includes('application/json')) {
            const text = await res.text();
            if (text) {
                try {
                    json = JSON.parse(text);
                } catch (e) {
                    console.warn('[CLONE] Response is not JSON:', text.substring(0, 100));
                    json = { detail: text || 'Gagal clone toko' };
                }
            }
        } else {
            const text = await res.text();
            json = { detail: text || 'Server returned non-JSON response' };
        }

        if (res.ok) {
            console.log('[CLONE] ✅ API call successful, reloading data...');

            const reloaded = await reloadPlanData(planId);

            if (reloaded) {
                console.log('[CLONE] ✅ Data reloaded successfully');
                // Small delay to ensure UI is updated (optimized: reduced from 200ms to 100ms)
                await new Promise(resolve => setTimeout(resolve, 100));

                let message = json.message || 'Toko berhasil di-clone.';
                if (json.warning) {
                    message += `\n\n⚠️ ${json.warning}`;
                }

                Swal.fire({
                    title: 'Berhasil!',
                    text: message,
                    icon: 'success',
                    timer: 2500
                });
            } else {
                console.error('[CLONE] ❌ Failed to reload data');
                Swal.fire('Warning', 'Data tersimpan tapi gagal refresh tampilan. Silakan refresh browser.', 'warning');
            }
        } else {
            const errorMsg = json.detail || json.message || 'Gagal clone toko';
            console.error('[CLONE] Error response:', json);
            throw new Error(errorMsg);
        }
    } catch (err) {
        console.error('[CLONE] Error:', err);
        Swal.fire('Gagal', err.message || 'Terjadi kesalahan saat clone toko', 'error');
    }
}

window.removeStoreFromPlan = async function (customerCode) {
    if (!globalData || !globalData.length) {
        return Swal.fire('Error', 'Plan belum dimuat.', 'error');
    }

    const planId = globalData[0].plan_id;
    const toko = globalData.find(r => r.customer_code === customerCode);

    if (!toko) {
        return Swal.fire('Error', 'Toko tidak ditemukan.', 'error');
    }

    const result = await Swal.fire({
        title: 'Hapus Toko dari Plan?',
        html: `
            <p class="text-sm mb-2">Toko yang akan dihapus:</p>
            <p class="font-bold text-base">${escapeHtml(toko.customer_code)} - ${escapeHtml(toko.customer_name)}</p>
            <p class="text-xs text-gray-600 mt-2">Sales: ${escapeHtml(getCleanSalesName(toko.Sales_Name))} | Hari: ${escapeHtml(toko.Hari)}</p>
            <p class="text-xs text-red-600 mt-3">
                <i class="fas fa-exclamation-triangle"></i> 
                <strong>Warning:</strong> Toko akan dihapus dari plan. Aksi ini tidak bisa di-undo.
            </p>
        `,
        icon: 'warning',
        showCancelButton: true,
        confirmButtonColor: '#dc2626',
        cancelButtonColor: '#6b7280',
        confirmButtonText: 'Ya, Hapus',
        cancelButtonText: 'Batal'
    });

    if (!result.isConfirmed) return;

    Swal.fire({
        title: 'Menghapus...',
        text: 'Menghapus toko dari plan...',
        allowOutsideClick: false,
        didOpen: () => Swal.showLoading()
    });

    try {
        const res = await authenticatedFetch(`${API_URL}/api/remove-store`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({
                plan_id: planId,
                customer_code: customerCode
            })
        });

        // Parse JSON only if response has content
        let json = {};
        const contentType = res.headers.get('content-type');
        if (contentType && contentType.includes('application/json')) {
            const text = await res.text();
            if (text) {
                try {
                    json = JSON.parse(text);
                } catch (e) {
                    console.warn('[REMOVE] Response is not JSON:', text.substring(0, 100));
                    json = { detail: text || 'Gagal menghapus toko' };
                }
            }
        } else {
            const text = await res.text();
            json = { detail: text || 'Server returned non-JSON response' };
        }

        if (res.ok) {
            console.log('[REMOVE] ✅ API call successful, reloading data...');

            // RELOAD DATA
            const reloaded = await reloadPlanData(planId);

            if (reloaded) {
                console.log('[REMOVE] ✅ Data reloaded successfully');
                // Small delay to ensure UI is updated (optimized: reduced from 200ms to 100ms)
                await new Promise(resolve => setTimeout(resolve, 100));

                Swal.fire({
                    title: 'Berhasil!',
                    text: json.message || 'Toko berhasil dihapus dari plan.',
                    icon: 'success',
                    timer: 2000,
                    showConfirmButton: false
                });
            } else {
                console.error('[REMOVE] ❌ Failed to reload data');
                Swal.fire('Warning', 'Data terhapus tapi gagal refresh tampilan. Silakan refresh browser.', 'warning');
            }
        } else {
            const errorMsg = json.detail || json.message || 'Gagal menghapus toko';
            console.error('[REMOVE] Error response:', json);
            throw new Error(errorMsg);
        }
    } catch (err) {
        console.error('[REMOVE] Error:', err);
        Swal.fire('Gagal', err.message || 'Terjadi kesalahan saat menghapus toko', 'error');
    }
}

// =======================================================
// --- BULK ADJUSTMENT MODAL FUNCTIONS -------------------
// =======================================================

function openBulkAdjustmentModal() {
    if (!globalData || !globalData.length) {
        return Swal.fire('Info', 'Load plan terlebih dahulu untuk menggunakan Bulk Adjustment.', 'info');
    }

    const planId = globalData[0].plan_id;
    if (!planId) {
        return Swal.fire('Error', 'Plan ID tidak ditemukan.', 'error');
    }

    // Create modal content HTML (replicate from bulk view)
    const modalContent = `
        <div class="p-6">
            <div class="flex justify-between items-center border-b pb-4 mb-6">
                <div>
                    <h3 class="text-xl font-bold text-slate-800 flex items-center gap-2">
                        <i class="fas fa-layer-group text-indigo-600"></i> Bulk Adjustment
                    </h3>
                    <p class="text-xs text-gray-500 mt-1">Pindahkan blok toko berdasarkan kelurahan, kecamatan, hari, atau sales</p>
                </div>
                <button onclick="closeBulkAdjustmentModal()" class="text-gray-400 hover:text-red-500 text-xl">
                    <i class="fas fa-times"></i>
                </button>
            </div>
            
            <div class="bg-white p-6 rounded-xl shadow-sm border border-gray-200">
                <div class="grid grid-cols-1 md:grid-cols-2 gap-6">
                    <div class="space-y-4">
                        <h4 class="font-bold text-gray-700 flex items-center gap-2">
                            <i class="fas fa-filter text-orange-500"></i> Filter Sumber (Toko yang akan dipindah)
                        </h4>
                        <div class="space-y-3">
                            <div>
                                <label class="text-xs font-bold text-gray-500 mb-1 block">KELURAHAN</label>
                                <select id="bulk_src_kel" class="w-full p-2 border rounded bg-white text-sm" onchange="applyBulkFilterToMap()" title="Filter sumber berdasarkan kelurahan" aria-label="Filter kelurahan">
                                    <option value="">Semua Kelurahan</option>
                                </select>
                            </div>
                            <div>
                                <label class="text-xs font-bold text-gray-500 mb-1 block">KECAMATAN</label>
                                <select id="bulk_src_kec" class="w-full p-2 border rounded bg-white text-sm" onchange="applyBulkFilterToMap()" title="Filter sumber berdasarkan kecamatan" aria-label="Filter kecamatan">
                                    <option value="">Semua Kecamatan</option>
                                </select>
                            </div>
                            <div>
                                <label class="text-xs font-bold text-gray-500 mb-1 block">HARI</label>
                                <select id="bulk_src_day" class="w-full p-2 border rounded bg-white text-sm" onchange="applyBulkFilterToMap()" title="Filter sumber berdasarkan hari" aria-label="Filter hari">
                                    <option value="">Semua Hari</option>
                                    <option value="Senin">Senin</option>
                                    <option value="Selasa">Selasa</option>
                                    <option value="Rabu">Rabu</option>
                                    <option value="Kamis">Kamis</option>
                                    <option value="Jumat">Jumat</option>
                                    <option value="Sabtu">Sabtu</option>
                                </select>
                            </div>
                            <div>
                                <label class="text-xs font-bold text-gray-500 mb-1 block">PEKAN</label>
                                <select id="bulk_src_pekan" class="w-full p-2 border rounded bg-white text-sm" onchange="applyBulkFilterToMap()" title="Filter sumber berdasarkan pekan" aria-label="Filter pekan">
                                    <option value="">Semua Pekan</option>
                                    <option value="weekly">Weekly (Ganjil & Genap)</option>
                                    <option value="ganjil">Ganjil</option>
                                    <option value="genap">Genap</option>
                                </select>
                            </div>
                            <div>
                                <label class="text-xs font-bold text-gray-500 mb-1 block">SALES</label>
                                <select id="bulk_src_sales" class="w-full p-2 border rounded bg-white text-sm" onchange="applyBulkFilterToMap()" title="Filter sumber berdasarkan sales" aria-label="Filter sales">
                                    <option value="">Semua Sales</option>
                                </select>
                            </div>
                        </div>
                    </div>

                    <div class="space-y-4">
                        <h4 class="font-semibold text-sm text-gray-700 flex items-center gap-1.5">
                            <i class="fas fa-arrow-right text-green-500 text-xs"></i> Target
                        </h4>
                        <div class="space-y-3">
                            <div>
                                <label class="text-xs font-bold text-gray-500 mb-1 block">SALES BARU</label>
                                <select id="bulk_tgt_sales" class="w-full p-2 border rounded bg-white text-sm" title="Target sales baru" aria-label="Target sales">
                                    <option value="">Tidak Ubah</option>
                                </select>
                            </div>
                            <div>
                                <label class="text-xs font-bold text-gray-500 mb-1 block">HARI BARU</label>
                                <select id="bulk_tgt_day" class="w-full p-2 border rounded bg-white text-sm" title="Target hari baru" aria-label="Target hari">
                                    <option value="">Tidak Ubah</option>
                                    <option value="Senin">Senin</option>
                                    <option value="Selasa">Selasa</option>
                                    <option value="Rabu">Rabu</option>
                                    <option value="Kamis">Kamis</option>
                                    <option value="Jumat">Jumat</option>
                                    <option value="Sabtu">Sabtu</option>
                                </select>
                            </div>
                            <div>
                                <label class="text-xs font-bold text-gray-500 mb-1 block">PEKAN BARU</label>
                                <select id="bulk_tgt_pekan" class="w-full p-2 border rounded bg-white text-sm" title="Target pekan baru" aria-label="Target pekan">
                                    <option value="">Tidak Ubah</option>
                                    <option value="weekly">Weekly (Ganjil & Genap)</option>
                                    <option value="ganjil">Ganjil</option>
                                    <option value="genap">Genap</option>
                                </select>
                            </div>
                            <div class="mt-4 p-4 bg-yellow-50 border border-yellow-200 rounded">
                                <p class="text-xs text-yellow-800">
                                    <i class="fas fa-info-circle mr-1"></i>
                                    <strong>Catatan:</strong> Target yang dikosongkan akan mempertahankan nilai lama. Minimal pilih 1 filter sumber dan 1 target.
                                </p>
                            </div>
                        </div>
                    </div>
                </div>

                <div class="mt-6 p-4 bg-blue-50 border border-blue-200 rounded">
                    <div class="flex items-center justify-between">
                        <div>
                            <p class="text-sm text-blue-800">
                                <i class="fas fa-lightbulb mr-2"></i>
                                <strong>Tip:</strong> Pilih filter sumber untuk melihat preview. Setelah eksekusi, sistem akan re-generate rute.
                            </p>
                        </div>
                        <div id="bulk-filter-counter" class="bg-blue-600 text-white px-4 py-2 rounded-lg font-bold text-lg shadow-lg">
                            <i class="fas fa-store mr-2"></i><span id="bulk-count">0</span>
                        </div>
                    </div>
                </div>
                
                <div id="bulk-preview" class="hidden mt-4 p-4 bg-green-50 border border-green-200 rounded">
                    <p class="text-sm text-green-800 font-bold mb-2">
                        <i class="fas fa-eye mr-2"></i>Preview: <span id="preview-count">0</span> toko akan dipindah
                    </p>
                    <div id="preview-details" class="text-xs text-green-700"></div>
                </div>
            </div>
            
            <div class="mt-6 flex justify-end gap-3 border-t pt-4">
                <button onclick="closeBulkAdjustmentModal()" class="px-4 py-2 text-gray-600 hover:bg-gray-100 rounded text-sm font-bold">
                    Batal
                </button>
                <button onclick="submitBulkAdjustmentFromModal(event)" class="px-6 py-2 bg-indigo-600 hover:bg-indigo-700 text-white rounded text-sm font-bold shadow">
                    <i class="fas fa-check mr-1.5"></i> Eksekusi
                </button>
            </div>
        </div>
    `;

    document.getElementById('bulk-adjustment-modal-content').innerHTML = modalContent;

    // Show modal
    const modal = document.getElementById('bulk-adjustment-modal');
    modal.classList.remove('hidden');
    modal.style.display = 'flex';

    // Initialize selectors after content is inserted
    setTimeout(() => {
        updateBulkSelectors();
        applyBulkFilterToMap();
    }, 100);
}

function closeBulkAdjustmentModal() {
    const modal = document.getElementById('bulk-adjustment-modal');
    if (modal) {
        modal.classList.add('hidden');
        modal.style.display = 'none';
    }
    const content = document.getElementById('bulk-adjustment-modal-content');
    if (content) {
        content.innerHTML = '';
    }
}

function submitBulkAdjustmentFromModal(ev) {
    if (ev) ev.preventDefault();

    // Validate before submitting
    if (!globalData || !globalData.length) {
        Swal.fire('Error', 'Data belum tersedia.', 'error');
        return;
    }

    // Call the existing submitBulkAdjustment function
    try {
        submitBulkAdjustment(ev);

        // Close modal after a short delay (function will show Swal notification)
        // User can see the result in Swal, then modal closes
        setTimeout(() => {
            closeBulkAdjustmentModal();
            // Refresh map after adjustment
            if (map && globalData.length > 0) {
                renderMap();
            }
        }, 1500);
    } catch (error) {
        console.error('Error in submitBulkAdjustmentFromModal:', error);
        Swal.fire('Error', 'Gagal melakukan bulk adjustment. Silakan coba lagi.', 'error');
    }
}

// =======================================================
// --- BULK ADJUSTMENT -----------------------------------
// =======================================================

function updateBulkSelectors() {
    if (!globalData || !globalData.length) return;

    const sales = Array.from(new Set(globalData.map(r => r.Sales_Name))).sort();
    const kelurahan = Array.from(new Set(globalData.map(r => r.kelurahan).filter(k => k))).sort();
    const kecamatan = Array.from(new Set(globalData.map(r => r.kecamatan).filter(k => k))).sort();

    const srcSel = document.getElementById('bulk_src_sales');
    const tgtSel = document.getElementById('bulk_tgt_sales');
    const kelSel = document.getElementById('bulk_src_kel');
    const kecSel = document.getElementById('bulk_src_kec');

    if (srcSel) {
        srcSel.innerHTML = '<option value="">Semua Sales</option>';
        sales.forEach(full => srcSel.add(new Option(getCleanSalesName(full), full)));
    }
    if (tgtSel) {
        tgtSel.innerHTML = '<option value="">Tidak Ubah</option>';
        sales.forEach(full => tgtSel.add(new Option(getCleanSalesName(full), full)));
    }
    if (kelSel) {
        kelSel.innerHTML = '<option value="">Semua Kelurahan</option>';
        kelurahan.forEach(k => kelSel.add(new Option(k, k)));
    }
    if (kecSel) {
        kecSel.innerHTML = '<option value="">Semua Kecamatan</option>';
        kecamatan.forEach(k => kecSel.add(new Option(k, k)));
    }
}

function applyBulkFilterToMap() {
    const kelurahan = document.getElementById('bulk_src_kel')?.value || '';
    const kecamatan = document.getElementById('bulk_src_kec')?.value || '';
    const hari = document.getElementById('bulk_src_day')?.value || '';
    const pekan = document.getElementById('bulk_src_pekan')?.value || '';
    const sales = document.getElementById('bulk_src_sales')?.value || '';

    if (!globalData || !globalData.length) {
        updateBulkCounter(0, []);
        return;
    }

    let filtered = globalData.filter(r => {
        if (kelurahan && r.kelurahan !== kelurahan) return false;
        if (kecamatan && r.kecamatan !== kecamatan) return false;
        if (hari && r.Hari !== hari) return false;
        if (sales && r.Sales_Name !== sales) return false;
        if (pekan === 'weekly' && !(r.Visit_Ganjil && r.Visit_Genap)) return false;
        if (pekan === 'ganjil' && !r.Visit_Ganjil) return false;
        if (pekan === 'genap' && !r.Visit_Genap) return false;
        return true;
    });

    updateBulkCounter(filtered.length, filtered);
    console.log(`Bulk Filter: ${filtered.length} toko dari ${globalData.length}`);
}

function updateBulkCounter(count, filteredData) {
    const counterEl = document.getElementById('bulk-count');
    const previewEl = document.getElementById('bulk-preview');
    const previewCount = document.getElementById('preview-count');
    const previewDetails = document.getElementById('preview-details');

    if (counterEl) {
        counterEl.textContent = count;
        counterEl.parentElement.classList.remove('bg-blue-600', 'bg-green-600', 'bg-gray-400');
        if (count > 0) {
            counterEl.parentElement.classList.add('bg-green-600');
        } else {
            counterEl.parentElement.classList.add('bg-gray-400');
        }
    }

    if (previewEl && previewCount && previewDetails) {
        if (count > 0) {
            previewEl.classList.remove('hidden');
            previewCount.textContent = count;

            // Tampilkan sample max 10 toko
            const sample = filteredData.slice(0, 10);
            let detailHtml = '<ul class="list-disc list-inside space-y-1">';
            sample.forEach(r => {
                const cycle = (r.Visit_Ganjil && r.Visit_Genap) ? 'Weekly' : (r.Visit_Ganjil ? 'Ganjil' : 'Genap');
                detailHtml += `<li>${r.customer_name} - ${getCleanSalesName(r.Sales_Name)} (${r.Hari}, ${cycle})</li>`;
            });
            if (filteredData.length > 10) {
                detailHtml += `<li class="text-gray-500 italic">... dan ${filteredData.length - 10} toko lainnya</li>`;
            }
            detailHtml += '</ul>';
            previewDetails.innerHTML = detailHtml;
        } else {
            previewEl.classList.add('hidden');
        }
    }
}

function submitBulkAdjustment(ev) {
    if (ev) ev.preventDefault();

    if (!globalData.length) return Swal.fire('Error', 'Data belum tersedia.', 'error');
    const planId = globalData[0].plan_id;

    const source = {
        kelurahan: valOrNull('bulk_src_kel'),
        kecamatan: valOrNull('bulk_src_kec'),
        day: valOrNull('bulk_src_day'),
        sales: valOrNull('bulk_src_sales'),
        pekan: valOrNull('bulk_src_pekan')
    };

    const target = {
        sales: valOrNull('bulk_tgt_sales'),
        day: valOrNull('bulk_tgt_day'),
        pekan: valOrNull('bulk_tgt_pekan')
    };

    // Validasi minimal ada target
    if (!target.sales && !target.day && !target.pekan) {
        return Swal.fire('Info', 'Pilih minimal satu target perubahan (Sales/Hari/Pekan).', 'info');
    }

    // Apply adjustment IN-MEMORY (no database call!)
    let affectedCount = 0;

    globalData.forEach(row => {
        // Check if row matches source filter
        if (source.kelurahan && (row.kelurahan || '').toUpperCase() !== source.kelurahan.toUpperCase()) return;
        if (source.kecamatan && (row.kecamatan || '').toUpperCase() !== source.kecamatan.toUpperCase()) return;
        if (source.day && row.Hari !== source.day) return;
        if (source.sales && row.Sales_Name !== source.sales) return;

        // Check pekan matching
        if (source.pekan) {
            const isGanjil = row.Visit_Ganjil;
            const isGenap = row.Visit_Genap;
            if (source.pekan === 'weekly' && !(isGanjil && isGenap)) return;
            if (source.pekan === 'ganjil' && !isGanjil) return;
            if (source.pekan === 'genap' && !isGenap) return;
        }

        // Apply target changes
        if (target.sales) row.Sales_Name = target.sales;
        if (target.day) row.Hari = target.day;

        if (target.pekan) {
            if (target.pekan === 'weekly') {
                row.Visit_Ganjil = true;
                row.Visit_Genap = true;
            } else if (target.pekan === 'ganjil') {
                row.Visit_Ganjil = true;
                row.Visit_Genap = false;
            } else if (target.pekan === 'genap') {
                row.Visit_Ganjil = false;
                row.Visit_Genap = true;
            }
        }

        // Track change
        adjustmentChanges.push({
            customer_code: row.customer_code,
            sales_name: row.Sales_Name,
            day: row.Hari,
            visit_ganjil: row.Visit_Ganjil,
            visit_genap: row.Visit_Genap
        });

        affectedCount++;
    });

    if (affectedCount === 0) {
        return Swal.fire('Info', 'Tidak ada toko yang cocok dengan kriteria filter.', 'info');
    }

    // Mark as unsaved
    hasUnsavedChanges = true;

    // Instant refresh all views (no HTTP call!)
    renderMap();
    renderMatrix();
    renderKelurahanMatrix();

    // Show unsaved banner
    showUnsavedBanner();

    // Success message
    Swal.fire({
        title: 'Preview Ready!',
        text: `${affectedCount} toko adjusted. Review di Map/Matrix, lalu klik SAVE untuk commit ke database.`,
        icon: 'success',
        timer: 3000
    });
}

// =======================================================
// --- UNIVERSAL APP PORTAL (LAUNCHER) ------------------
// =======================================================

let appLauncherData = [];
let appLauncherOpen = false;

/**
 * Initialize App Launcher - Load apps from API
 */
async function initAppLauncher() {
    try {
        const response = await authenticatedFetch('/api/portal/apps');
        const data = await response.json();

        if (data.status === 'success' && data.apps) {
            appLauncherData = data.apps;
            renderAppLauncher();
            updateAppLauncherBadge();
        } else {
            showAppLauncherEmpty();
        }
    } catch (error) {
        console.error('[APP LAUNCHER] Failed to load apps:', error);
        showAppLauncherError();
    }
}

/**
 * Render App Launcher Grid
 */
function renderAppLauncher() {
    const content = document.getElementById('app-launcher-content');
    if (!content) return;

    if (!appLauncherData || appLauncherData.length === 0) {
        showAppLauncherEmpty();
        return;
    }

    // Create grid of app icons
    const gridHtml = appLauncherData.map(app => {
        const isExternal = isExternalUrl(app.url);
        const targetAttr = isExternal ? 'target="_blank" rel="noopener noreferrer"' : '';

        return `
            <a href="${app.url}" ${targetAttr} 
               class="flex flex-col items-center justify-center p-4 rounded-lg hover:bg-blue-50 transition group cursor-pointer"
               onclick="${isExternal ? '' : 'event.preventDefault(); navigateToApp(\'' + app.url + '\');'}"
               title="${app.description || app.name}">
                <div class="w-12 h-12 rounded-lg bg-gradient-to-br from-blue-500 to-blue-600 flex items-center justify-center mb-2 group-hover:scale-110 transition-transform shadow-sm">
                    <i class="${app.icon} text-white text-lg"></i>
                </div>
                <span class="text-xs font-medium text-gray-700 text-center leading-tight">${app.name}</span>
            </a>
        `;
    }).join('');

    content.innerHTML = `
        <div class="grid grid-cols-3 gap-3">
            ${gridHtml}
        </div>
    `;
}

/**
 * Show empty state
 */
function showAppLauncherEmpty() {
    const content = document.getElementById('app-launcher-content');
    if (!content) return;

    content.innerHTML = `
        <div class="text-center py-8 text-gray-400">
            <i class="fas fa-th text-3xl mb-3 opacity-50"></i>
            <p class="text-xs font-medium">Tidak ada aplikasi lain yang tersedia</p>
            <p class="text-[10px] mt-1 text-gray-400">Hubungi administrator untuk akses aplikasi tambahan</p>
        </div>
    `;
}

/**
 * Show error state
 */
function showAppLauncherError() {
    const content = document.getElementById('app-launcher-content');
    if (!content) return;

    content.innerHTML = `
        <div class="text-center py-8 text-gray-400">
            <i class="fas fa-exclamation-circle text-2xl mb-3 text-red-400"></i>
            <p class="text-xs font-medium text-red-600">Gagal memuat aplikasi</p>
            <button onclick="initAppLauncher()" class="mt-2 text-xs text-blue-600 hover:underline">Coba lagi</button>
        </div>
    `;
}

/**
 * Toggle App Launcher Modal
 */
function toggleAppLauncher() {
    const modal = document.getElementById('app-launcher-modal');
    if (!modal) return;

    appLauncherOpen = !appLauncherOpen;

    if (appLauncherOpen) {
        modal.classList.remove('hidden');
        // Close on outside click
        setTimeout(() => {
            document.addEventListener('click', closeAppLauncherOnOutsideClick, true);
        }, 100);
    } else {
        modal.classList.add('hidden');
        document.removeEventListener('click', closeAppLauncherOnOutsideClick, true);
    }
}

/**
 * Close launcher when clicking outside
 */
function closeAppLauncherOnOutsideClick(event) {
    const modal = document.getElementById('app-launcher-modal');
    const button = document.getElementById('app-launcher-btn');

    if (modal && button &&
        !modal.contains(event.target) &&
        !button.contains(event.target)) {
        toggleAppLauncher();
    }
}

/**
 * Update badge count
 */
function updateAppLauncherBadge() {
    const badge = document.getElementById('app-launcher-badge');
    if (!badge) return;

    const count = appLauncherData.length;
    if (count > 0) {
        badge.textContent = count > 9 ? '9+' : count;
        badge.classList.remove('hidden');
    } else {
        badge.classList.add('hidden');
    }
}

/**
 * Check if URL is external (different domain)
 */
function isExternalUrl(url) {
    if (!url || url === '/') return false;

    try {
        const currentOrigin = window.location.origin;
        const urlObj = new URL(url, window.location.href);
        return urlObj.origin !== currentOrigin;
    } catch (e) {
        // If URL parsing fails, assume it's relative
        return false;
    }
}

/**
 * Navigate to app (for same-domain apps)
 */
function navigateToApp(url) {
    if (url === '/') {
        // Self reference - stay on current page
        toggleAppLauncher();
        return;
    }

    // For same-domain apps, use normal navigation
    // For same-domain apps, use normal navigation
    window.location.href = url;
}

// ===========================================
// EXPOSE FUNCTIONS TO WINDOW (MODULE MIGRATION)
// ===========================================
window.toggleMapMenu = toggleMapMenu;
window.switchTab = switchTab;
window.showUnsavedBanner = showUnsavedBanner;
window.hideUnsavedBanner = hideUnsavedBanner;
window.discardAdjustments = discardAdjustments;
window.saveAdjustments = saveAdjustments;
window.refreshPlansList = refreshPlansList;
window.quickLoadPlan = quickLoadPlan; // Important for map selectors
window.onMapDataSourceChange = onMapDataSourceChange;
window.onMapShowNotInPlanChange = onMapShowNotInPlanChange;
window.loadSelectedPlan = loadSelectedPlan;
window.refreshTeamConfig = refreshTeamConfig;
window.handleEffectiveDateChange = handleEffectiveDateChange;
window.applyEngineCapabilitiesToTeamRows = applyEngineCapabilitiesToTeamRows;
window.onBufferChange = onBufferChange;
window.onTeamStrategyChange = onTeamStrategyChange;
window.onTeamBalanceChange = onTeamBalanceChange;
window.runEngine = runEngine;
window.saveDefaultEngine = saveDefaultEngine;
window.uploadData = uploadData;
window.downloadTemplate = downloadTemplate;
window.exportToExcel = exportToExcel;
window.toggleAppLauncher = toggleAppLauncher;
window.initAppLauncher = initAppLauncher;
window.navigateToApp = navigateToApp;
window.refreshDetailPanel = refreshDetailPanel;

// Map View related
if (typeof toggleDetailPanel !== 'undefined') window.toggleDetailPanel = toggleDetailPanel;
if (typeof toggleGlobalDetailPanel !== 'undefined') window.toggleGlobalDetailPanel = toggleGlobalDetailPanel;
if (typeof finalizeRoutes !== 'undefined') window.finalizeRoutes = finalizeRoutes;
if (typeof openAddStoreModal !== 'undefined') window.openAddStoreModal = openAddStoreModal;
if (typeof closeAddStoreModal !== 'undefined') window.closeAddStoreModal = closeAddStoreModal;
// Single Store Adjustment (already defined as window.*, but ensure they're available)
// Note: openAdjustmentModal, closeAdjustmentModal, submitAdjustment are already defined as window.* in their definitions

// Bulk Adjustment
if (typeof openBulkAdjustmentModal !== 'undefined') window.openBulkAdjustmentModal = openBulkAdjustmentModal;
if (typeof closeBulkAdjustmentModal !== 'undefined') window.closeBulkAdjustmentModal = closeBulkAdjustmentModal;
if (typeof submitBulkAdjustment !== 'undefined') window.submitBulkAdjustment = submitBulkAdjustment;

// Other modals
if (typeof openAssignSalesmanModal !== 'undefined') window.openAssignSalesmanModal = openAssignSalesmanModal;
if (typeof closeAssignSalesmanModal !== 'undefined') window.closeAssignSalesmanModal = closeAssignSalesmanModal;
if (typeof submitPlan !== 'undefined') window.submitPlan = submitPlan;
if (typeof deletePlan !== 'undefined') window.deletePlan = deletePlan;
if (typeof toggleUploadPanel !== 'undefined') window.toggleUploadPanel = toggleUploadPanel;
if (typeof closeStagingPreview !== 'undefined') window.closeStagingPreview = closeStagingPreview;
if (typeof commitStagingData !== 'undefined') window.commitStagingData = commitStagingData;

// Note: closeSwapModal and closeCloneModal are already exposed as window.closeSwapModal and window.closeCloneModal
// Note: openAdjustmentModal, closeAdjustmentModal, submitAdjustment are already exposed as window.* in their definitions

// Map/Matrix functions (from views)
// Note: renderMatrix, switchMatrixView are exposed by matrix-view.js
// Note: toggleBoundaries, toggleGapAnalysisMode, toggleFilterDropdown, updateMapFilter, highlightStore are exposed by map-view.js

// Other functions from main.js
if (typeof toggleRouteLines !== 'undefined') window.toggleRouteLines = toggleRouteLines;
if (typeof applyBulkFilterToMap !== 'undefined') window.applyBulkFilterToMap = applyBulkFilterToMap;
// Note: renderMatrix and switchMatrixView are already exposed by matrix-view.js, but we check here for safety
// if (typeof renderMatrix !== 'undefined') window.renderMatrix = renderMatrix;
// if (typeof switchMatrixView !== 'undefined') window.switchMatrixView = switchMatrixView;

// Salesman/Customer Helper (if defined in this file)
if (typeof loadSalesmanList !== 'undefined') window.loadSalesmanList = loadSalesmanList;
if (typeof loadCustomerList !== 'undefined') window.loadCustomerList = loadCustomerList;
if (typeof loadSalesmanListWithDepo !== 'undefined') window.loadSalesmanListWithDepo = loadSalesmanListWithDepo;
if (typeof loadPlanningCustomerSummary !== 'undefined') window.loadPlanningCustomerSummary = loadPlanningCustomerSummary;
if (typeof loadPlanningDivisionTopSummary !== 'undefined') window.loadPlanningDivisionTopSummary = loadPlanningDivisionTopSummary;

console.log('[MAIN] Module loaded. Global functions exposed.');
