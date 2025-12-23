// Display user information from view_auth_session
async function displayUserInfo() {
    try {
        // Get user info from API (from view_auth_session)
        const token = auth.getToken();
        if (!token) {
            console.error('[DASHBOARD] No token found');
            auth.logout();
            return;
        }

        const response = await fetch('/api/auth/me', {
            headers: {
                'Authorization': `Bearer ${token}`
            }
        });

        if (!response.ok) {
            // Get error message from response
            let errorMessage = 'Failed to get user info';
            try {
                const errorData = await response.json();
                errorMessage = errorData.detail || errorData.message || errorMessage;
                console.error('[DASHBOARD] API Error:', errorData);
            } catch (e) {
                console.error('[DASHBOARD] Response status:', response.status, response.statusText);
            }
            throw new Error(errorMessage);
        }

        const data = await response.json();
        const user = data.user;

        if (!user) {
            console.error('[DASHBOARD] No user data in response');
            return;
        }

        // Welcome name (di header)
        const welcomeName = document.getElementById('welcome-name');
        welcomeName.textContent = user.full_name || 'User';

        // Welcome role (di header)
        const welcomeRole = document.getElementById('welcome-role');
        welcomeRole.textContent = `(${user.role_level || user.role || 'User'})`;

        // Update localStorage with fresh data
        auth.setUser(user);
        
        // Store user profile globally for permission checks
        window.userProfile = user;
        
        // Show/hide Mass Migration button based on role_level
        const massMigrationBtn = document.getElementById('btn-mass-migration-header');
        if (massMigrationBtn) {
            if (user.role_level === 'ADMIN_HQ') {
                massMigrationBtn.classList.remove('hidden');
            } else {
                massMigrationBtn.classList.add('hidden');
            }
        }

        // HR statistics will be loaded separately via loadHRStatistics()

    } catch (error) {
        console.error('[DASHBOARD] Error loading user info:', error);
        
        // Fallback to localStorage if API fails
        const user = auth.getUser();
        if (user) {
            // Welcome name (di header)
            document.getElementById('welcome-name').textContent = user.full_name || 'User';
            document.getElementById('welcome-role').textContent = `(${user.role_level || user.role || 'User'})`;
            
            // Store user profile globally for permission checks
            window.userProfile = user;
            
            // Show/hide Mass Migration button based on role_level
            const massMigrationBtn = document.getElementById('btn-mass-migration-header');
            if (massMigrationBtn) {
                // Cek role_level bukan role
                if (user.role_level === 'ADMIN_HQ') {
                    massMigrationBtn.classList.remove('hidden');
                } else {
                    massMigrationBtn.classList.add('hidden');
                }
            }
            
            // HR statistics will be loaded separately via loadHRStatistics()
        } else {
            // If no user data at all, redirect to login
            auth.logout();
        }
    }
}

// Load HR-relevant statistics (optimized - lazy load after page ready)
async function loadHRStatistics() {
    try {
        // Show loading state
        document.getElementById('stat-total-employees').textContent = '...';
        document.getElementById('stat-active-slots').textContent = '...';
        document.getElementById('stat-active-assignments').textContent = '...';
        document.getElementById('stat-position-history').textContent = '...';
        
        // Load HR-relevant statistics in parallel (optimized - only get count)
        const [employeesRes, slotsRes, assignmentsRes, positionHistoryRes] = await Promise.all([
            authenticatedFetch('/api/user-management/employees?limit=1'),
            authenticatedFetch('/api/user-management/slots?limit=1&is_active=true'),
            authenticatedFetch('/api/user-management/assignments?limit=1&is_active=true'),
            authenticatedFetch('/api/user-management/position-history?limit=1')
        ]);
        
        // Total Employees
        const employeesData = await employeesRes.json();
        const totalEmployees = employeesData.pagination?.total || 0;
        document.getElementById('stat-total-employees').textContent = totalEmployees.toLocaleString('id-ID');
        
        // Active Slots
        const slotsData = await slotsRes.json();
        const activeSlots = slotsData.pagination?.total || 0;
        document.getElementById('stat-active-slots').textContent = activeSlots.toLocaleString('id-ID');
        
        // Active Assignments
        const assignmentsData = await assignmentsRes.json();
        const activeAssignments = assignmentsData.pagination?.total || 0;
        document.getElementById('stat-active-assignments').textContent = activeAssignments.toLocaleString('id-ID');
        
        // Position History
        const positionHistoryData = await positionHistoryRes.json();
        const totalPositionHistory = positionHistoryData.pagination?.total || 0;
        document.getElementById('stat-position-history').textContent = totalPositionHistory.toLocaleString('id-ID');
        
    } catch (error) {
        console.error('[HR-DASHBOARD] Error loading HR statistics:', error);
        // Set defaults on error
        document.getElementById('stat-total-employees').textContent = '-';
        document.getElementById('stat-active-slots').textContent = '-';
        document.getElementById('stat-active-assignments').textContent = '-';
        document.getElementById('stat-position-history').textContent = '-';
    }
}

// Check if user has multiple apps and show Back to Portal button
async function checkPortalAccess() {
    try {
        const response = await authenticatedFetch('/api/portal/apps');
        const data = await response.json();
        
        if (data.apps && data.apps.length > 1) {
            // User has multiple apps, show Back to Portal button
            const backBtn = document.getElementById('btn-back-to-portal');
            if (backBtn) {
                backBtn.classList.remove('hidden');
            } else {
                // Button not present on this page/template
                console.warn('[HR-DASHBOARD] btn-back-to-portal not found in DOM; skipping show');
            }
        }
    } catch (error) {
        console.error('[HR-DASHBOARD] Error checking portal access:', error);
    }
}

// User Management Functions
let currentUserMgmtTab = 'slots';
let roleLevelsCache = null;

async function loadRoleLevels() {
    if (roleLevelsCache) return roleLevelsCache;
    
    try {
        const response = await authenticatedFetch('/api/user-management/role-levels');
        const data = await response.json();
        
        if (data.status === 'success' && data.role_levels) {
            roleLevelsCache = data.role_levels;
            return roleLevelsCache;
        }
    } catch (error) {
        console.error('[USER-MGMT] Error loading role levels:', error);
    }
    
    // Fallback to common values if API fails
    return ['ADMIN', 'MANAGER', 'SPV', 'SALESMAN'];
}

async function populateJobTitleFilter() {
    const select = document.getElementById('filter-slot-job-title');
    if (!select) return;
    
    try {
        const response = await authenticatedFetch('/api/user-management/job-titles');
        const data = await response.json();
    
        // Clear existing options except "All Job Titles"
        select.innerHTML = '<option value="">All Job Titles</option>';
    
    // Add options from database
        if (data.status === 'success' && data.job_titles) {
            data.job_titles.forEach(jt => {
        const option = document.createElement('option');
                option.value = jt.code;
                option.textContent = `${jt.name} (${jt.code})`;
        select.appendChild(option);
    });
        }
    } catch (error) {
        console.error('[USER-MGMT] Error loading job titles for filter:', error);
    }
}

async function populateJobTitleFilterForAssignments() {
    const select = document.getElementById('filter-assign-job-title');
    if (!select) return;
    
    try {
        const response = await authenticatedFetch('/api/user-management/job-titles');
        const data = await response.json();
    
        if (data.status === 'success' && data.job_titles) {
            // Clear existing options except "All Job Titles"
            select.innerHTML = '<option value="">All Job Titles</option>';
    
    // Add options from database
            data.job_titles.forEach(jt => {
        const option = document.createElement('option');
                option.value = jt.code;
                option.textContent = `${jt.name} (${jt.code})`;
        select.appendChild(option);
    });
        }
    } catch (error) {
        console.error('[USER-MGMT] Error loading job titles for assignment filter:', error);
    }
}

async function populateRegionFilter() {
    const select = document.getElementById('filter-slot-region');
    if (!select) return;
    
    try {
        const response = await authenticatedFetch('/api/auth/regions');
        const data = await response.json();
        
        select.innerHTML = '<option value="">All Regions</option>';
        
        if (data.status === 'success' && data.regions) {
            data.regions.forEach(region => {
                const option = document.createElement('option');
                option.value = region.region_name;
                option.textContent = region.region_name;
                option.dataset.regionId = region.region_id; // Store region_id
                select.appendChild(option);
            });
        }
    } catch (error) {
        console.error('[USER-MGMT] Error loading regions:', error);
    }
    
    // Add event listener untuk update depo/branch saat region berubah
    select.addEventListener('change', async function() {
        const selectedOption = this.options[this.selectedIndex];
        const regionName = this.value;
        const regionId = selectedOption.dataset.regionId;
        
        // Reset filters
        document.getElementById('filter-slot-depo').value = '';
        document.getElementById('filter-slot-branch').value = '';
        
        // Reload filters berdasarkan region
        if (regionName) {
            await populateDepoFilter(regionName);
            await populateBranchFilter(regionId || null, null);
        } else {
            await populateDepoFilter();
            await populateBranchFilter();
        }
        
        // Reload slots
        loadSlots(1, getSlotFilters());
    });
}

async function handleSlotRegionChange() {
    const regionSelect = document.getElementById('filter-slot-region');
    const selectedOption = regionSelect.options[regionSelect.selectedIndex];
    const regionName = selectedOption.value;
    const regionId = selectedOption.dataset.regionId;
    
    // Reset branch and depo filters
    document.getElementById('filter-slot-branch').value = '';
    document.getElementById('filter-slot-depo').value = '';
    
    // Reload branches based on region
    if (regionId) {
        await populateBranchFilter(regionId, null);
    } else {
        await populateBranchFilter();
    }
    
    // Clear depo filter (will be populated when branch is selected)
    document.getElementById('filter-slot-depo').innerHTML = '<option value="">All Depots</option>';
    
    // Reload slots
    loadSlots(1, getSlotFilters());
}

async function handleSlotBranchChange() {
    const branchSelect = document.getElementById('filter-slot-branch');
    const branchId = branchSelect.value;
    
    // Reset depo filter
    document.getElementById('filter-slot-depo').value = '';
    
    // Reload depos based on branch
    if (branchId) {
        await populateDepoFilterByBranch(branchId);
    } else {
        // If no branch selected, load depos based on region
        const regionSelect = document.getElementById('filter-slot-region');
        const regionName = regionSelect.value;
        if (regionName) {
            await populateDepoFilter(regionName);
        } else {
            await populateDepoFilter();
        }
    }
    
    // Reload slots
    loadSlots(1, getSlotFilters());
}

async function populateDepoFilter(regionName = null) {
    const select = document.getElementById('filter-slot-depo');
    if (!select) return;
    
    try {
        let response;
        if (regionName) {
            // Filter by region melalui endpoint yang sudah ada
            response = await authenticatedFetch(`/api/auth/depos?region=${encodeURIComponent(regionName)}`);
            const data = await response.json();
            
            select.innerHTML = '<option value="">All Depots</option>';
            
            if (data.status === 'success' && data.depos) {
                data.depos.forEach(depo => {
                    const option = document.createElement('option');
                    option.value = depo.depo_name;
                    option.textContent = `${depo.depo_id}-${depo.depo_name}`;
                    select.appendChild(option);
                });
            }
        } else {
            // Load all depos
            response = await authenticatedFetch('/api/depots');
            const data = await response.json();
            
            select.innerHTML = '<option value="">All Depots</option>';
            
            if (Array.isArray(data)) {
                const sortedDepos = data.sort((a, b) => {
                    const regionCompare = (a.region_name || '').localeCompare(b.region_name || '');
                    if (regionCompare !== 0) return regionCompare;
                    return (a.depo_name || '').localeCompare(b.depo_name || '');
                });
                
                sortedDepos.forEach(depo => {
                    const option = document.createElement('option');
                    option.value = depo.depo_name;
                    option.textContent = `${depo.depo_id}-${depo.depo_name}`;
                    select.appendChild(option);
                });
            }
        }
    } catch (error) {
        console.error('[USER-MGMT] Error loading depos:', error);
    }
}

async function populateDepoFilterByBranch(branchId) {
    const select = document.getElementById('filter-slot-depo');
    if (!select) return;
    
    try {
        const response = await authenticatedFetch(`/api/auth/depos?branch_id=${encodeURIComponent(branchId)}`);
        const data = await response.json();
        
        select.innerHTML = '<option value="">All Depots</option>';
        
        if (Array.isArray(data)) {
            data.forEach(depo => {
                const option = document.createElement('option');
                option.value = depo.depo_name;
                option.textContent = `${depo.depo_id}-${depo.depo_name}`;
                select.appendChild(option);
            });
        } else if (data.status === 'success' && data.depos) {
            data.depos.forEach(depo => {
                const option = document.createElement('option');
                option.value = depo.depo_name;
                option.textContent = `${depo.depo_id}-${depo.depo_name}`;
                select.appendChild(option);
            });
        }
    } catch (error) {
        console.error('[USER-MGMT] Error loading depos by branch:', error);
    }
}

async function populateBranchFilter(regionId = null, depoId = null) {
    const select = document.getElementById('filter-slot-branch');
    if (!select) return;
    
    try {
        let url = '/api/auth/branches';
        const params = new URLSearchParams();
        if (regionId) params.append('region_id', regionId);
        if (depoId) params.append('depo_id', depoId);
        if (params.toString()) url += '?' + params.toString();
        
        const response = await authenticatedFetch(url);
        const data = await response.json();
        
        select.innerHTML = '<option value="">All Branches</option>';
        
        if (data.status === 'success' && data.branches) {
            data.branches.forEach(branch => {
                const option = document.createElement('option');
                option.value = branch.branch_id;
                option.textContent = branch.branch_name ? `${branch.branch_id}-${branch.branch_name}` : branch.branch_id;
                select.appendChild(option);
            });
        }
    } catch (error) {
        console.error('[USER-MGMT] Error loading branches:', error);
    }
}

// User Management is now always visible, no need for show/hide functions
// Load User Management data on page load
async function loadUserManagementOnInit() {
    loadUserManagementData();
    populateJobTitleFilter();
    populateRegionFilter();
    populateDepoFilter();
    populateBranchFilter();
}

function switchUserMgmtTab(tab) {
    currentUserMgmtTab = tab;
    
    // Update tab buttons
    document.querySelectorAll('[id^="tab-"]').forEach(btn => {
        btn.classList.remove('text-zinc-900', 'border-b-2', 'border-zinc-900');
        btn.classList.add('text-zinc-600');
    });
    const activeTab = document.getElementById(`tab-${tab}`);
    if (activeTab) {
        activeTab.classList.remove('text-zinc-600');
        activeTab.classList.add('text-zinc-900', 'border-b-2', 'border-zinc-900');
    }
    
    // Update panels
    document.querySelectorAll('.user-mgmt-panel').forEach(panel => {
        panel.classList.add('hidden');
    });
    document.getElementById(`panel-${tab}`).classList.remove('hidden');
    
    // Load data for active tab
    if (tab === 'slots') loadSlots(1, getSlotFilters());
    else if (tab === 'employees') {
        // Load employees with server-side pagination
        loadEmployees(1, getEmployeeFilters());
    }
    else if (tab === 'position-history') {
        // Load position history with server-side pagination
        window.positionHistoryDataNeedsRefresh = true; // For filter population on first load
        loadPositionHistory(1, getPositionHistoryFilters());
    }
}

async function loadUserManagementData() {
    await loadSlots();
}

// Pagination state
let slotsPage = 1;
let employeesPage = 1;
let assignmentsPage = 1;
const itemsPerPage = 20;

async function loadSlots(page = 1, filters = {}) {
    try {
        slotsPage = page;
        const params = new URLSearchParams({
            page: page.toString(),
            limit: itemsPerPage.toString(),
            ...filters
        });
        
        const response = await authenticatedFetch(`/api/user-management/slots?${params}`);
        const data = await response.json();
        
        const tbody = document.getElementById('slots-table-body');
        if (data.status === 'success' && data.slots) {
            if (data.slots.length === 0) {
                tbody.innerHTML = '<tr><td colspan="8" class="px-2 py-3 text-center text-gray-500 text-xs">No slots found</td></tr>';
                updateSlotsPagination(data.pagination);
                return;
            }
            
            tbody.innerHTML = data.slots.map(slot => {
                const regionDisplay = slot.region_name || slot.region_id || '-';
                const depoDisplay = slot.depo_id && slot.depo_name 
                    ? `${slot.depo_id}-${slot.depo_name}` 
                    : (slot.depo_id || '-');
                const branchDisplay = slot.branch_name || slot.branch_id || '-';
                const assignedDisplay = slot.assigned_employee_name 
                    ? slot.assigned_employee_name
                    : '<span class="text-gray-400">Vacant</span>';
                
                return `
                <tr class="hover:bg-gray-50 transition-colors">
                    <td class="px-2 py-1.5 text-gray-700 whitespace-nowrap">${regionDisplay}</td>
                    <td class="px-2 py-1.5 text-gray-700 whitespace-nowrap">${branchDisplay}</td>
                    <td class="px-2 py-1.5 text-gray-700 whitespace-nowrap">${depoDisplay}</td>
                    <td class="px-2 py-1.5 font-medium text-gray-900 whitespace-nowrap">${slot.slot_id || '-'}</td>
                    <td class="px-2 py-1.5 text-gray-700 whitespace-nowrap">${slot.div_sls || '-'}</td>
                    <td class="px-2 py-1.5 text-gray-700 whitespace-nowrap">${assignedDisplay}</td>
                    <td class="px-2 py-1.5 whitespace-nowrap">
                        ${slot.is_active ? 
                            '<span class="inline-flex items-center px-1.5 py-0.5 rounded text-xs font-medium bg-green-50 text-green-700 border border-green-200">Active</span>' :
                            '<span class="inline-flex items-center px-1.5 py-0.5 rounded text-xs font-medium bg-gray-50 text-gray-600 border border-gray-200">Inactive</span>'
                        }
                    </td>
                    <td class="px-2 py-1.5 whitespace-nowrap">
                        <div class="flex gap-1">
                            <button onclick="showEditSlotModal('${slot.slot_id}')" class="px-1.5 py-0.5 bg-blue-500 text-white rounded text-xs hover:bg-blue-600 transition-colors" title="Edit">
                                <i class="fas fa-edit"></i>
                            </button>
                            ${slot.is_active ? 
                                `<button onclick="toggleSlotActive('${slot.slot_id}', false)" class="px-1.5 py-0.5 bg-orange-500 text-white rounded text-xs hover:bg-orange-600 transition-colors" title="Set Inactive">
                                    <i class="fas fa-ban"></i>
                                </button>` :
                                `<button onclick="toggleSlotActive('${slot.slot_id}', true)" class="px-1.5 py-0.5 bg-green-500 text-white rounded text-xs hover:bg-green-600 transition-colors" title="Activate">
                                    <i class="fas fa-check"></i>
                                </button>`
                            }
                        </div>
                    </td>
                </tr>
            `;
            }).join('');
            
            updateSlotsPagination(data.pagination);
        } else {
            tbody.innerHTML = '<tr><td colspan="8" class="px-2 py-3 text-center text-red-500 text-xs">Failed to load slots</td></tr>';
        }
    } catch (error) {
        console.error('[USER-MGMT] Error loading slots:', error);
        document.getElementById('slots-table-body').innerHTML = '<tr><td colspan="8" class="px-2 py-3 text-center text-red-500 text-xs">Error loading slots</td></tr>';
    }
}

function updateSlotsPagination(pagination) {
    const paginationDiv = document.getElementById('slots-pagination');
    if (!paginationDiv) return;
    
    if (pagination.total_pages <= 1) {
        paginationDiv.innerHTML = '';
        return;
    }
    
    paginationDiv.innerHTML = `
        <div class="flex items-center justify-between mt-4">
            <div class="text-sm text-gray-600">
                Showing ${((pagination.page - 1) * pagination.limit) + 1} to ${Math.min(pagination.page * pagination.limit, pagination.total)} of ${pagination.total} slots
            </div>
            <div class="flex gap-2">
                <button onclick="loadSlots(${pagination.page - 1})" ${!pagination.has_prev ? 'disabled' : ''} 
                    class="px-3 py-1 border rounded ${pagination.has_prev ? 'hover:bg-gray-50' : 'opacity-50 cursor-not-allowed'}">
                    Previous
                </button>
                <span class="px-3 py-1">Page ${pagination.page} of ${pagination.total_pages}</span>
                <button onclick="loadSlots(${pagination.page + 1})" ${!pagination.has_next ? 'disabled' : ''} 
                    class="px-3 py-1 border rounded ${pagination.has_next ? 'hover:bg-gray-50' : 'opacity-50 cursor-not-allowed'}">
                    Next
                </button>
            </div>
        </div>
    `;
}

// Store all employee data for client-side filtering
// No longer needed - using server-side pagination
// window.allEmployeesData = [];

async function loadEmployees(page = 1, filters = {}) {
    try {
        employeesPage = page;
        
        // Get filter values from UI
        const searchTerm = document.getElementById('filter-emp-search')?.value || '';
        const assignmentFilter = document.getElementById('filter-emp-assignment')?.value || '';
        const authStatusFilter = document.getElementById('filter-emp-auth-status')?.value || '';
        const costCentreFilter = document.getElementById('filter-emp-cost-centre')?.value || '';
        
        // Build query parameters for server-side filtering and pagination
        const params = new URLSearchParams();
        params.append('page', page.toString());
        params.append('limit', itemsPerPage.toString());
        
        if (searchTerm) {
            params.append('search', searchTerm);
        }
        
        if (assignmentFilter) {
            params.append('has_assignment', assignmentFilter === 'true' ? 'true' : 'false');
        }
        
        if (authStatusFilter) {
            params.append('auth_migrated', authStatusFilter === 'migrated' ? 'true' : 'false');
        }
        
        if (costCentreFilter) {
            params.append('cost_centre', costCentreFilter);
        }
        
        // Fetch data from server with filters and pagination
        const res = await authenticatedFetch(`/api/user-management/employees?${params.toString()}`);
        const data = await res.json();
        
        if (data.status !== 'success' || !data.employees) {
            throw new Error(data.message || 'Failed to load employees');
        }
        
        const paginatedData = data.employees;
        const pagination = data.pagination || {
            page: page,
            limit: itemsPerPage,
            total: paginatedData.length,
            total_pages: 1,
            has_next: false,
            has_prev: false
        };
        
        const tbody = document.getElementById('employees-table-body');
        if (paginatedData.length === 0) {
            tbody.innerHTML = '<tr><td colspan="9" class="px-2 py-3 text-center text-gray-500 text-xs">No employees found</td></tr>';
            updateEmployeesPagination(pagination);
            updateBatchActionsBar();
            return;
        }
            
        tbody.innerHTML = paginatedData.map(emp => {
                const authStatus = emp.auth_migrated 
                    ? '<span class="inline-flex items-center px-1.5 py-0.5 rounded text-xs font-medium bg-green-50 text-green-700 border border-green-200">Migrated</span>'
                    : '<span class="inline-flex items-center px-1.5 py-0.5 rounded text-xs font-medium bg-gray-50 text-gray-600 border border-gray-200">Not Migrated</span>';
                
                const assignedDisplay = emp.assigned_slot_id 
                    ? `${emp.assigned_slot_id}`
                    : '<span class="text-gray-400">Vacant</span>';
                
                return `
                <tr class="hover:bg-gray-50 transition-colors employee-row" data-nik="${emp.nik}">
                    <td class="px-2 py-1.5">
                        <input type="checkbox" 
                               class="employee-checkbox cursor-pointer w-4 h-4" 
                               data-nik="${emp.nik}"
                               onchange="updateBatchActionsBar()">
                    </td>
                    <td class="px-2 py-1.5 font-medium text-gray-900">${emp.nik || '-'}</td>
                    <td class="px-2 py-1.5 text-gray-700">${emp.full_name || '-'}</td>
                    <td class="px-2 py-1.5 text-gray-700">${emp.email || '-'}</td>
                    <td class="px-2 py-1.5 text-gray-700">${emp.phone || '-'}</td>
                    <td class="px-2 py-1.5 text-gray-600 text-xs">${emp.join_date || '<span class="text-gray-400">-</span>'}</td>
                    <td class="px-2 py-1.5 text-gray-700">${assignedDisplay}</td>
                    <td class="px-2 py-1.5">${authStatus}</td>
                    <td class="px-2 py-1.5">
                        <div class="flex gap-1">
                            <button onclick="showEditEmployeeModal('${emp.nik}')" class="px-1.5 py-0.5 bg-blue-500 text-white rounded text-xs hover:bg-blue-600 transition-colors" title="Edit">
                                <i class="fas fa-edit"></i>
                            </button>
                            ${window.userProfile && window.userProfile.role_level === 'ADMIN_HQ' ? `
                            <button onclick="showResetPasswordModal('${emp.nik}')" 
                                    class="px-1.5 py-0.5 bg-orange-500 text-white rounded text-xs hover:bg-orange-600 transition-colors" title="Reset Password">
                                <i class="fas fa-key"></i>
                            </button>
                            ` : ''}
                            <button onclick="deleteEmployee('${emp.nik}')" class="px-1.5 py-0.5 bg-red-500 text-white rounded text-xs hover:bg-red-600 transition-colors" title="Delete">
                                <i class="fas fa-trash"></i>
                            </button>
                        </div>
                    </td>
                </tr>
                `;
            }).join('');
            
        updateEmployeesPagination(pagination);
        updateBatchActionsBar();
    } catch (error) {
        console.error('[USER-MGMT] Error loading employees:', error);
        document.getElementById('employees-table-body').innerHTML = '<tr><td colspan="9" class="px-2 py-3 text-center text-red-500 text-xs">Error loading employees</td></tr>';
        updateBatchActionsBar();
    }
}

// Populate filter dropdowns from loaded data
// NOTE: No longer needed since we use server-side filtering
// Filter dropdowns are static (assignment, auth status) or text inputs (cost centre)
function populateEmployeeFilters() {
    // This function is kept for backward compatibility but does nothing
    // All filtering is now done server-side
}

function updateEmployeesPagination(pagination) {
    const paginationDiv = document.getElementById('employees-pagination');
    if (!paginationDiv) return;
    
    if (pagination.total_pages <= 1) {
        paginationDiv.innerHTML = '';
        return;
    }
    
    paginationDiv.innerHTML = `
        <div class="flex items-center justify-between mt-4">
            <div class="text-sm text-gray-600">
                Showing ${((pagination.page - 1) * pagination.limit) + 1} to ${Math.min(pagination.page * pagination.limit, pagination.total)} of ${pagination.total} employees
            </div>
            <div class="flex gap-2">
                <button onclick="loadEmployees(${pagination.page - 1}, getEmployeeFilters())" ${!pagination.has_prev ? 'disabled' : ''} 
                    class="px-3 py-1 border rounded ${pagination.has_prev ? 'hover:bg-gray-50' : 'opacity-50 cursor-not-allowed'}">
                    Previous
                </button>
                <span class="px-3 py-1">Page ${pagination.page} of ${pagination.total_pages}</span>
                <button onclick="loadEmployees(${pagination.page + 1}, getEmployeeFilters())" ${!pagination.has_next ? 'disabled' : ''} 
                    class="px-3 py-1 border rounded ${pagination.has_next ? 'hover:bg-gray-50' : 'opacity-50 cursor-not-allowed'}">
                    Next
                </button>
            </div>
        </div>
    `;
}

async function loadAssignments(page = 1, filters = {}) {
    try {
        assignmentsPage = page;
        const params = new URLSearchParams({
            page: page.toString(),
            limit: itemsPerPage.toString(),
            ...filters
        });
        
        const response = await authenticatedFetch(`/api/user-management/assignments?${params}`);
        const data = await response.json();
        
        const tbody = document.getElementById('assignments-table-body');
        if (data.status === 'success' && data.assignments) {
            if (data.assignments.length === 0) {
                tbody.innerHTML = '<tr><td colspan="6" class="px-2 py-3 text-center text-gray-500 text-xs">No assignments found</td></tr>';
                updateAssignmentsPagination(data.pagination);
                return;
            }
            
            tbody.innerHTML = data.assignments.map(assign => `
                <tr class="hover:bg-gray-50 transition-colors">
                    <td class="px-2 py-1.5 font-medium text-gray-900">${assign.nik || '-'}</td>
                    <td class="px-2 py-1.5 text-gray-700">${assign.employee_name || '-'}</td>
                    <td class="px-2 py-1.5 text-gray-700">${assign.slot_id || '-'}</td>
                    <td class="px-2 py-1.5 text-gray-700">${assign.slot_job_title || '-'}</td>
                    <td class="px-2 py-1.5">
                        ${assign.is_active ? 
                            '<span class="inline-flex items-center px-1.5 py-0.5 rounded text-xs font-medium bg-green-50 text-green-700 border border-green-200">Active</span>' :
                            '<span class="inline-flex items-center px-1.5 py-0.5 rounded text-xs font-medium bg-gray-50 text-gray-600 border border-gray-200">Inactive</span>'
                        }
                    </td>
                    <td class="px-2 py-1.5">
                        <div class="flex gap-1">
                            <button onclick="showEditAssignmentModal('${assign.nik}')" class="px-1.5 py-0.5 bg-blue-500 text-white rounded text-xs hover:bg-blue-600 transition-colors" title="Edit">
                                <i class="fas fa-edit"></i>
                            </button>
                            <button onclick="deleteAssignment('${assign.nik}')" class="px-1.5 py-0.5 bg-red-500 text-white rounded text-xs hover:bg-red-600 transition-colors" title="Delete">
                                <i class="fas fa-trash"></i>
                            </button>
                        </div>
                    </td>
                </tr>
            `).join('');
            
            updateAssignmentsPagination(data.pagination);
        } else {
            tbody.innerHTML = '<tr><td colspan="6" class="px-2 py-3 text-center text-red-500 text-xs">Failed to load assignments</td></tr>';
        }
    } catch (error) {
        console.error('[USER-MGMT] Error loading assignments:', error);
        document.getElementById('assignments-table-body').innerHTML = '<tr><td colspan="6" class="px-2 py-3 text-center text-red-500 text-xs">Error loading assignments</td></tr>';
    }
}

function updateAssignmentsPagination(pagination) {
    const paginationDiv = document.getElementById('assignments-pagination');
    if (!paginationDiv) return;
    
    if (pagination.total_pages <= 1) {
        paginationDiv.innerHTML = '';
        return;
    }
    
    paginationDiv.innerHTML = `
        <div class="flex items-center justify-between mt-4">
            <div class="text-sm text-gray-600">
                Showing ${((pagination.page - 1) * pagination.limit) + 1} to ${Math.min(pagination.page * pagination.limit, pagination.total)} of ${pagination.total} assignments
            </div>
            <div class="flex gap-2">
                <button onclick="loadAssignments(${pagination.page - 1}, getAssignmentFilters())" ${!pagination.has_prev ? 'disabled' : ''} 
                    class="px-3 py-1 border rounded ${pagination.has_prev ? 'hover:bg-gray-50' : 'opacity-50 cursor-not-allowed'}">
                    Previous
                </button>
                <span class="px-3 py-1">Page ${pagination.page} of ${pagination.total_pages}</span>
                <button onclick="loadAssignments(${pagination.page + 1}, getAssignmentFilters())" ${!pagination.has_next ? 'disabled' : ''} 
                    class="px-3 py-1 border rounded ${pagination.has_next ? 'hover:bg-gray-50' : 'opacity-50 cursor-not-allowed'}">
                    Next
                </button>
            </div>
        </div>
    `;
}

// Filter helper functions
function getSlotFilters() {
    const filters = {};
    const search = document.getElementById('filter-slot-search')?.value;
    const jobTitle = document.getElementById('filter-slot-job-title')?.value;
    const region = document.getElementById('filter-slot-region')?.value;
    const depo = document.getElementById('filter-slot-depo')?.value;
    const branch = document.getElementById('filter-slot-branch')?.value;
    const active = document.getElementById('filter-slot-active')?.value;
    
    if (search) filters.search = search;
    if (jobTitle) filters.job_title = jobTitle;
    if (region) filters.region_name = region;
    if (depo) filters.depo_name = depo;
    if (branch) filters.branch_id = branch;  // Now using select dropdown, so branch_id is exact match
    if (active) filters.is_active = active === 'true';
    
    return filters;
}

function getEmployeeFilters() {
    // Client-side filtering, no need to send filters to API
    // Just return empty object, filtering is done in loadEmployees
    return {};
}

// Get selected NIKs
function getSelectedEmployeeNIKs() {
    const checkboxes = document.querySelectorAll('.employee-checkbox:checked');
    return Array.from(checkboxes).map(cb => cb.dataset.nik);
}

// Update batch actions bar
function updateBatchActionsBar() {
    const selected = getSelectedEmployeeNIKs();
    const count = selected.length;
    const batchBar = document.getElementById('batch-actions-bar');
    const countSpan = document.getElementById('selected-count');
    
    if (count > 0) {
        batchBar.classList.remove('hidden');
        countSpan.textContent = count;
    } else {
        batchBar.classList.add('hidden');
    }
}

// Toggle select all
function toggleSelectAllEmployees() {
    const selectAll = document.getElementById('select-all-employees');
    const checkboxes = document.querySelectorAll('.employee-checkbox');
    
    checkboxes.forEach(cb => {
        cb.checked = selectAll.checked;
    });
    
    updateBatchActionsBar();
}

// Clear selection
function clearEmployeeSelection() {
    document.getElementById('select-all-employees').checked = false;
    document.querySelectorAll('.employee-checkbox').forEach(cb => {
        cb.checked = false;
    });
    updateBatchActionsBar();
}

function getAssignmentFilters() {
    const filters = {};
    const search = document.getElementById('filter-assign-search')?.value;
    const jobTitle = document.getElementById('filter-assign-job-title')?.value;
    const active = document.getElementById('filter-assign-active')?.value;
    
    if (search) filters.search = search;
    if (jobTitle) filters.job_title = jobTitle;
    if (active) filters.is_active = active === 'true';
    
    return filters;
}

// ========================================
// POSITION HISTORY FUNCTIONS
// ========================================
let positionHistoryPage = 1;
const positionHistoryItemsPerPage = 20; // Same page size for all tabs

// Store all position history data for client-side filtering
// Keep minimal data for filter population only (100 records max)
window.allPositionHistoryData = [];

async function loadPositionHistory(page = 1, filters = {}) {
    try {
        positionHistoryPage = page;
        
        // Load all data first time or if filters changed (for client-side filtering)
        const searchTerm = document.getElementById('filter-pos-search')?.value || '';
        const jobTitleFilter = document.getElementById('filter-pos-job-title')?.value || '';
        const depoFilter = document.getElementById('filter-pos-depo')?.value || '';
        const activeFilter = document.getElementById('filter-pos-active')?.value || '';
        
        // Build query parameters for server-side filtering and pagination
        const params = new URLSearchParams();
        params.append('page', page.toString());
        params.append('limit', positionHistoryItemsPerPage.toString());
        
        if (searchTerm) {
            // Backend supports employee_nik search via employee_nik parameter
            params.append('employee_nik', searchTerm);
        }
        
        if (jobTitleFilter) {
            params.append('job_title_code', jobTitleFilter);
        }
        
        if (depoFilter) {
            params.append('depo_id', depoFilter);
        }
        
        if (activeFilter) {
            params.append('is_active', activeFilter === 'true' ? 'true' : 'false');
        }
        
        // Fetch data from server with filters and pagination
        const res = await authenticatedFetch(`/api/user-management/position-history?${params.toString()}`);
        const data = await res.json();
        
        if (data.status !== 'success' || !data.positions) {
            throw new Error(data.message || 'Failed to load position history');
        }
        
        const paginatedData = data.positions;
        const pagination = data.pagination || {
            page: page,
            limit: positionHistoryItemsPerPage,
            total: paginatedData.length,
            total_pages: 1,
            has_next: false,
            has_prev: false
        };
        
        // Populate filter dropdowns on first load (load summary data once)
        if (window.positionHistoryDataNeedsRefresh || window.allPositionHistoryData.length === 0) {
            // Load a small sample to populate filter dropdowns (first 100 records)
            try {
                const summaryRes = await authenticatedFetch(`/api/user-management/position-history?limit=100`);
                const summaryData = await summaryRes.json();
                if (summaryData.status === 'success' && summaryData.positions) {
                    window.allPositionHistoryData = summaryData.positions; // Keep for filter population only
                    populatePositionHistoryFilters();
                }
            } catch (e) {
                console.warn('Failed to load position history summary for filters:', e);
            }
            window.positionHistoryDataNeedsRefresh = false;
        }
        
        const tbody = document.getElementById('position-history-table-body');
        if (paginatedData.length === 0) {
            tbody.innerHTML = '<tr><td colspan="6" class="px-2 py-3 text-center text-gray-500 text-xs">No position history found</td></tr>';
            updatePositionHistoryPagination(pagination);
            return;
        }
            
        tbody.innerHTML = paginatedData.map(pos => {
                const employeeDisplay = pos.employee_name 
                    ? `${pos.employee_nik} - ${pos.employee_name}`
                    : (pos.employee_nik || '-');
                const locationDisplay = pos.location_display || '-';
                
                return `
                <tr class="hover:bg-gray-50 transition-colors">
                    <td class="px-2 py-1.5 whitespace-nowrap">
                        <div class="font-medium text-gray-900">${pos.employee_nik || '-'}</div>
                        ${pos.employee_name ? `<div class="text-xs text-gray-600">${pos.employee_name}</div>` : ''}
                    </td>
                    <td class="px-2 py-1.5 text-gray-700 whitespace-nowrap">${pos.job_title_name || pos.job_title_code || '-'}</td>
                    <td class="px-2 py-1.5 text-gray-700 whitespace-nowrap">${locationDisplay}</td>
                    <td class="px-2 py-1.5 text-gray-700 whitespace-nowrap">${pos.effective_date || '-'}</td>
                    <td class="px-2 py-1.5 text-gray-700 whitespace-nowrap">${pos.end_date || '<span class="text-gray-400">Active</span>'}</td>
                    <td class="px-2 py-1.5 whitespace-nowrap">
                        ${!pos.end_date ? `
                            <button onclick="endPositionHistory('${pos.id}', '${pos.employee_nik}', '${pos.employee_name || ''}')" 
                                    class="px-1.5 py-0.5 bg-orange-500 text-white rounded text-xs hover:bg-orange-600 transition-colors" 
                                    title="End Position (Resign)">
                                <i class="fas fa-stop-circle"></i>
                            </button>
                        ` : '<span class="text-gray-400 text-xs">-</span>'}
                    </td>
                </tr>
                `;
            }).join('');
            
        updatePositionHistoryPagination(pagination);
    } catch (error) {
        console.error('[USER-MGMT] Error loading position history:', error);
        document.getElementById('position-history-table-body').innerHTML = '<tr><td colspan="6" class="px-2 py-3 text-center text-red-500 text-xs">Error loading position history</td></tr>';
    }
}

// Populate filter dropdowns from loaded data
function populatePositionHistoryFilters() {
    const jobTitleSelect = document.getElementById('filter-pos-job-title');
    const depoSelect = document.getElementById('filter-pos-depo');
    
    if (!jobTitleSelect || !depoSelect) return;
    
    // Extract unique job titles from loaded data
    const jobTitles = new Map();
    const depos = new Map();
    
    window.allPositionHistoryData.forEach(pos => {
        // Job titles
        if (pos.job_title_code && pos.job_title_name) {
            jobTitles.set(pos.job_title_code, pos.job_title_name);
        }
        
        // Depos (from depo_id or extract from location_display)
        let depoId = pos.depo_id;
        let depoName = pos.depo_name;
        
        if (!depoId && pos.location_display) {
            // Extract from location_display (format: "depo_id - depo_name")
            const match = pos.location_display.match(/^(\d+)\s*-\s*(.+)$/);
            if (match) {
                depoId = match[1];
                depoName = match[2].trim();
            }
        }
        
        if (depoId) {
            depos.set(depoId, depoName || depoId);
        }
    });
    
    // Populate job title filter
    const currentJobTitle = jobTitleSelect.value;
    jobTitleSelect.innerHTML = '<option value="">All Job Titles</option>';
    Array.from(jobTitles.entries())
        .sort((a, b) => a[1].localeCompare(b[1]))
        .forEach(([code, name]) => {
            const option = document.createElement('option');
            option.value = code;
            option.textContent = `${name} (${code})`;
            if (code === currentJobTitle) option.selected = true;
            jobTitleSelect.appendChild(option);
        });
    
    // Populate depo filter
    const currentDepo = depoSelect.value;
    depoSelect.innerHTML = '<option value="">All Depots</option>';
    Array.from(depos.entries())
        .sort((a, b) => {
            // Sort by depo_id (numeric)
            const idA = parseInt(a[0]) || 0;
            const idB = parseInt(b[0]) || 0;
            return idA - idB;
        })
        .forEach(([depoId, depoName]) => {
            const option = document.createElement('option');
            option.value = depoId;
            option.textContent = depoName !== depoId ? `${depoId} - ${depoName}` : depoId;
            if (depoId === currentDepo) option.selected = true;
            depoSelect.appendChild(option);
        });
}

function updatePositionHistoryPagination(pagination) {
    const paginationDiv = document.getElementById('position-history-pagination');
    if (!paginationDiv) return;
    
    if (pagination.total_pages <= 1) {
        paginationDiv.innerHTML = '';
        return;
    }
    
    paginationDiv.innerHTML = `
        <div class="flex items-center justify-between mt-4">
            <div class="text-sm text-gray-600">
                Showing ${((pagination.page - 1) * pagination.limit) + 1} to ${Math.min(pagination.page * pagination.limit, pagination.total)} of ${pagination.total} positions
            </div>
            <div class="flex gap-2">
                <button onclick="loadPositionHistory(${pagination.page - 1}, getPositionHistoryFilters())" ${!pagination.has_prev ? 'disabled' : ''} 
                    class="px-3 py-1 border rounded ${pagination.has_prev ? 'hover:bg-gray-50' : 'opacity-50 cursor-not-allowed'}">
                    Previous
                </button>
                <span class="px-3 py-1">Page ${pagination.page} of ${pagination.total_pages}</span>
                <button onclick="loadPositionHistory(${pagination.page + 1}, getPositionHistoryFilters())" ${!pagination.has_next ? 'disabled' : ''} 
                    class="px-3 py-1 border rounded ${pagination.has_next ? 'hover:bg-gray-50' : 'opacity-50 cursor-not-allowed'}">
                    Next
                </button>
            </div>
        </div>
    `;
}

function getPositionHistoryFilters() {
    // Client-side filtering, no need to send filters to API
    // Just return empty object, filtering is done in loadPositionHistory
    return {};
}

async function showCreatePositionHistoryModal() {
    try {
        // Load all references in parallel
        const [jobTitlesRes, employeesRes, regionsRes] = await Promise.all([
            authenticatedFetch('/api/user-management/job-titles'),
            authenticatedFetch('/api/user-management/employees?limit=1000'),
            authenticatedFetch('/api/auth/regions')
        ]);
        
        const jobTitlesData = await jobTitlesRes.json();
        const employeesData = await employeesRes.json();
        const regionsData = await regionsRes.json();
        
        // Build job title options
        const jobTitleOptions = (jobTitlesData.job_titles || []).map(jt => 
            `<option value="${jt.code}" data-scope="${jt.scope_type}" data-req-depo="${jt.req_depo}" data-req-branch="${jt.req_branch}" data-req-region="${jt.req_region}">${jt.name} (${jt.code})</option>`
        ).join('');
        
        // Build region options
        const regions = Array.isArray(regionsData) ? regionsData : (regionsData.regions || []);
        const regionOptions = regions.map(reg => {
            const regionId = reg.region_id || reg.id;
            const regionName = reg.region_name || reg.name;
            return `<option value="${regionId}">${regionName}</option>`;
        }).join('');
        
        // Create Native HTML Modal with 2-column layout (Modern & Lightweight)
        const modalHTML = `
            <div id="modal-create-position-overlay" class="modal-overlay" onclick="if(event.target===this) closeCreatePositionModal()">
                <div class="modal-content">
                    <div class="modal-header">
                        <h3>Create Position History</h3>
                        <button class="modal-close" onclick="closeCreatePositionModal()" type="button" title="Close">&times;</button>
                    </div>
                    <div class="modal-body">
                        <div class="form-table">
                            <div class="form-table-row">
                                <label class="form-table-label">Employee <span class="required">*</span></label>
                                <div class="form-table-input">
                                    <div style="position: relative;">
                                        <input type="text" id="pos-nik-search" placeholder="Search by NIK or Name..." autocomplete="off">
                                        <input type="hidden" id="pos-nik" required>
                                        <div id="pos-nik-results" style="position: absolute; z-index: 50; width: 100%; margin-top: 4px; background: white; border: 1px solid #cbd5e1; border-radius: 12px; box-shadow: 0 4px 6px rgba(0,0,0,0.1); max-height: 200px; overflow-y: auto; display: none;"></div>
                                    </div>
                                    <div class="help-text">Type to search employee</div>
                                </div>
                            </div>
                            <div class="form-table-row">
                                <label class="form-table-label">Job Title <span class="required">*</span></label>
                                <div class="form-table-input">
                                    <select id="pos-job-title" required>
                                        <option value="">Select Job Title *</option>
                                        ${jobTitleOptions}
                                    </select>
                                    <div class="help-text">Determines location scope</div>
                                </div>
                            </div>
                            <div id="form-group-region-row" class="form-table-row field-hidden">
                                <label class="form-table-label">Region <span class="required">*</span></label>
                                <div class="form-table-input">
                                    <select id="pos-region">
                                        <option value="">Select Region *</option>
                                        ${regionOptions}
                                    </select>
                                    <div class="help-text">Required for REGION/BRANCH/DEPO</div>
                                </div>
                            </div>
                            <div id="form-group-branch-row" class="form-table-row field-hidden">
                                <label class="form-table-label">Branch <span class="required">*</span></label>
                                <div class="form-table-input">
                                    <select id="pos-branch">
                                        <option value="">Select Branch *</option>
                                    </select>
                                    <div class="help-text">Required for BRANCH/DEPO</div>
                                </div>
                            </div>
                            <div id="form-group-depo-row" class="form-table-row field-hidden">
                                <label class="form-table-label">Depo <span class="required">*</span></label>
                                <div class="form-table-input">
                                    <select id="pos-depo">
                                        <option value="">Select Depo *</option>
                                    </select>
                                    <div class="help-text">Required for DEPO scope</div>
                                </div>
                            </div>
                            <div class="form-table-row">
                                <label class="form-table-label">Effective Date <span class="required">*</span></label>
                                <div class="form-table-input">
                                    <input type="date" id="pos-effective-date" required>
                                    <div class="help-text">Start date</div>
                                </div>
                            </div>
                            <div class="form-table-row">
                                <label class="form-table-label">End Date</label>
                                <div class="form-table-input">
                                    <input type="date" id="pos-end-date">
                                    <div class="help-text">Leave empty for active</div>
                                </div>
                            </div>
                            <div class="form-table-row">
                                <label class="form-table-label">Notes</label>
                                <div class="form-table-input">
                                    <textarea id="pos-notes" rows="2" placeholder="Optional notes (e.g., mutasi, promosi)"></textarea>
                                </div>
                            </div>
                        </div>
                    </div>
                    <div class="modal-footer">
                        <button class="btn btn-secondary" onclick="closeCreatePositionModal()" type="button">Cancel</button>
                        <button class="btn btn-primary" onclick="savePositionHistory()" type="button">Create</button>
                    </div>
                </div>
            </div>
        `;
        
        // Insert modal to body
        document.body.insertAdjacentHTML('beforeend', modalHTML);
        
        // Setup event listeners after DOM is ready
        setTimeout(() => {
            setupPositionModalEvents(employeesData.employees || []);
        }, 50);
        
        // Handle ESC key
        const handleEsc = (e) => {
            if (e.key === 'Escape') {
                closeCreatePositionModal();
                document.removeEventListener('keydown', handleEsc);
            }
        };
        document.addEventListener('keydown', handleEsc);
        
        // Focus first input
        setTimeout(() => {
            const searchInput = document.getElementById('pos-nik-search');
            if (searchInput) searchInput.focus();
        }, 100);
        
    } catch (error) {
        Swal.fire({
            icon: 'error',
            title: 'Error',
            text: 'Failed to load reference data: ' + error.message
        });
    }
}

function closeCreatePositionModal() {
    const overlay = document.getElementById('modal-create-position-overlay');
    if (overlay) {
        overlay.remove();
    }
}

function setupPositionModalEvents(employeesList) {
    // Employee search autocomplete
    const searchInput = document.getElementById('pos-nik-search');
    const hiddenInput = document.getElementById('pos-nik');
    const resultsDiv = document.getElementById('pos-nik-results');
    
    if (!searchInput || !hiddenInput || !resultsDiv) {
        console.error('[POSITION] Modal elements not found');
        return;
    }
    
    // Remove existing listeners by replacing with new element
    const newSearchInput = searchInput.cloneNode(true);
    searchInput.parentNode.replaceChild(newSearchInput, searchInput);
    
    document.getElementById('pos-nik-search').addEventListener('input', function() {
        const query = this.value.toLowerCase().trim();
        
        if (query.length < 2) {
            resultsDiv.style.display = 'none';
            return;
        }
        
        const filtered = employeesList.filter(emp => 
            emp.nik.toLowerCase().includes(query) || 
            emp.full_name.toLowerCase().includes(query)
        ).slice(0, 10);
        
        if (filtered.length === 0) {
            resultsDiv.innerHTML = '<div style="padding: 12px; color: #64748b; font-size: 12px;">No employees found</div>';
            resultsDiv.style.display = 'block';
            return;
        }
        
        resultsDiv.innerHTML = filtered.map(emp => `
            <div style="padding: 10px 12px; cursor: pointer; border-bottom: 1px solid #e2e8f0; transition: background 0.15s;" 
                 onmouseover="this.style.background='#f8fafc'" 
                 onmouseout="this.style.background='white'"
                 onclick="selectPositionEmployee('${emp.nik}', '${emp.full_name.replace(/'/g, "\\'")}')">
                <div style="font-weight: 600; color: #1e293b; font-size: 12px;">${emp.nik}</div>
                <div style="color: #64748b; font-size: 11px; margin-top: 2px;">${emp.full_name}</div>
            </div>
        `).join('');
        resultsDiv.style.display = 'block';
    });
    
    // Global function to select employee
    window.selectPositionEmployee = function(nik, name) {
        const hiddenInputEl = document.getElementById('pos-nik');
        const searchInputEl = document.getElementById('pos-nik-search');
        const resultsDivEl = document.getElementById('pos-nik-results');
        if (hiddenInputEl) hiddenInputEl.value = nik;
        if (searchInputEl) searchInputEl.value = `${nik} - ${name}`;
        if (resultsDivEl) resultsDivEl.style.display = 'none';
    };
    
    // Handle job title change - show/hide location fields
    const jobTitleSelect = document.getElementById('pos-job-title');
    if (!jobTitleSelect) {
        console.error('[POSITION] Job title select not found');
        return;
    }
    
    // Remove existing listener if any
    const newJobTitleSelect = jobTitleSelect.cloneNode(true);
    jobTitleSelect.parentNode.replaceChild(newJobTitleSelect, jobTitleSelect);
    
    document.getElementById('pos-job-title').addEventListener('change', async function() {
        const selectedOption = this.options[this.selectedIndex];
        const scopeType = selectedOption.getAttribute('data-scope');
        const reqDepo = selectedOption.getAttribute('data-req-depo') === 'true';
        const reqBranch = selectedOption.getAttribute('data-req-branch') === 'true';
        const reqRegion = selectedOption.getAttribute('data-req-region') === 'true';
        
        const depoRow = document.getElementById('form-group-depo-row');
        const branchRow = document.getElementById('form-group-branch-row');
        const regionRow = document.getElementById('form-group-region-row');
        
        // Reset all dropdowns
        const regionSelect = document.getElementById('pos-region');
        const branchSelect = document.getElementById('pos-branch');
        const depoSelect = document.getElementById('pos-depo');
        
        if (regionSelect) regionSelect.value = '';
        if (branchSelect) branchSelect.innerHTML = '<option value="">Select Branch *</option>';
        if (depoSelect) depoSelect.innerHTML = '<option value="">Select Depo *</option>';
        
        if (scopeType === 'DEPO' && reqDepo) {
            if (regionRow) regionRow.classList.remove('field-hidden');
            if (branchRow) branchRow.classList.remove('field-hidden');
            if (depoRow) depoRow.classList.remove('field-hidden');
        } else if (scopeType === 'BRANCH' && reqBranch) {
            if (regionRow) regionRow.classList.remove('field-hidden');
            if (branchRow) branchRow.classList.remove('field-hidden');
            if (depoRow) depoRow.classList.add('field-hidden');
        } else if (scopeType === 'REGION' && reqRegion) {
            if (regionRow) regionRow.classList.remove('field-hidden');
            if (branchRow) branchRow.classList.add('field-hidden');
            if (depoRow) depoRow.classList.add('field-hidden');
        } else if (scopeType === 'ALL') {
            if (regionRow) regionRow.classList.add('field-hidden');
            if (branchRow) branchRow.classList.add('field-hidden');
            if (depoRow) depoRow.classList.add('field-hidden');
        }
    });
    
    // Handle region change - load branches
    const regionSelect = document.getElementById('pos-region');
    if (!regionSelect) {
        console.error('[POSITION] Region select not found');
    } else {
        // Remove existing listener if any
        const newRegionSelect = regionSelect.cloneNode(true);
        regionSelect.parentNode.replaceChild(newRegionSelect, regionSelect);
        
        document.getElementById('pos-region').addEventListener('change', async function() {
            const regionId = this.value;
            const branchSelect = document.getElementById('pos-branch');
            const depoSelect = document.getElementById('pos-depo');
            
            if (!regionId) {
                if (branchSelect) branchSelect.innerHTML = '<option value="">Select Branch *</option>';
                if (depoSelect) depoSelect.innerHTML = '<option value="">Select Depo *</option>';
                return;
            }
            
            const jobTitleSelect = document.getElementById('pos-job-title');
            const scopeType = jobTitleSelect?.options[jobTitleSelect.selectedIndex]?.getAttribute('data-scope');
            
            if (scopeType === 'BRANCH' || scopeType === 'DEPO') {
                await loadBranchesForPosition(regionId);
            }
        });
    }
    
    // Handle branch change - load depos
    const branchSelect = document.getElementById('pos-branch');
    if (!branchSelect) {
        console.error('[POSITION] Branch select not found');
    } else {
        // Remove existing listener if any
        const newBranchSelect = branchSelect.cloneNode(true);
        branchSelect.parentNode.replaceChild(newBranchSelect, branchSelect);
        
        document.getElementById('pos-branch').addEventListener('change', async function() {
            const branchId = this.value;
            const depoSelect = document.getElementById('pos-depo');
            
            if (!branchId) {
                if (depoSelect) depoSelect.innerHTML = '<option value="">Select Depo *</option>';
                return;
            }
            
            if (depoSelect) {
                depoSelect.innerHTML = '<option value="">Loading...</option>';
                depoSelect.disabled = true;
            }
            
            try {
                await loadDeposForPosition(branchId);
            } finally {
                if (depoSelect) depoSelect.disabled = false;
            }
        });
    }
}

// Universal function: Load branches for position (supports both Native and SweetAlert modals)
async function loadBranchesForPosition(regionId) {
    try {
        // Try new ID first, fallback to old ID (backward compatible)
        const branchSelect = document.getElementById('pos-branch') || document.getElementById('swal-pos-branch');
        if (!branchSelect) {
            console.error('[POSITION] Branch select element not found');
            return;
        }
        
        if (!regionId) {
            branchSelect.innerHTML = '<option value="">Select Branch *</option>';
            return;
        }
        
        const response = await authenticatedFetch(`/api/auth/branches?region_id=${encodeURIComponent(regionId)}`);
        
        if (!response.ok) {
            console.error('[POSITION] Failed to load branches:', response.status, response.statusText);
            branchSelect.innerHTML = '<option value="">Error loading branches</option>';
            return;
        }
        
        const data = await response.json();
        branchSelect.innerHTML = '<option value="">Select Branch *</option>';
        
        if (data.branches && Array.isArray(data.branches)) {
            data.branches.forEach(branch => {
                const option = document.createElement('option');
                option.value = branch.branch_id;
                option.textContent = `${branch.branch_id} - ${branch.branch_name || ''}`;
                branchSelect.appendChild(option);
            });
        } else if (Array.isArray(data)) {
            // Handle case where API returns array directly
            data.forEach(branch => {
                const option = document.createElement('option');
                option.value = branch.branch_id;
                option.textContent = `${branch.branch_id} - ${branch.branch_name || ''}`;
                branchSelect.appendChild(option);
            });
        } else {
            console.warn('[POSITION] Unexpected branches response format:', data);
            branchSelect.innerHTML = '<option value="">No branches found</option>';
        }
    } catch (error) {
        console.error('[POSITION] Failed to load branches:', error);
        const branchSelect = document.getElementById('pos-branch') || document.getElementById('swal-pos-branch');
        if (branchSelect) {
            branchSelect.innerHTML = '<option value="">Error loading branches</option>';
        }
    }
}

// Universal function: Load depos for position (supports both Native and SweetAlert modals)
async function loadDeposForPosition(branchId) {
    try {
        // Try new ID first, fallback to old ID (backward compatible)
        const depoSelect = document.getElementById('pos-depo') || document.getElementById('swal-pos-depo');
        if (!depoSelect) {
            console.error('[POSITION] Depo select element not found');
            return;
        }
        
        if (!branchId) {
            depoSelect.innerHTML = '<option value="">Select Depo *</option>';
            return;
        }
        
        const response = await authenticatedFetch(`/api/auth/depos?branch_id=${encodeURIComponent(branchId)}`);
        
        if (!response.ok) {
            console.error('[POSITION] Failed to load depos:', response.status, response.statusText);
            depoSelect.innerHTML = '<option value="">Error loading depos</option>';
            return;
        }
        
        const data = await response.json();
        depoSelect.innerHTML = '<option value="">Select Depo *</option>';
        
        let depos = [];
        if (Array.isArray(data)) {
            depos = data;
        } else if (data.depos && Array.isArray(data.depos)) {
            depos = data.depos;
        } else if (data.status === 'success' && data.depos && Array.isArray(data.depos)) {
            depos = data.depos;
        } else {
            console.warn('[POSITION] Unexpected depos response format:', data);
        }
        
        if (depos.length === 0) {
            depoSelect.innerHTML = '<option value="">No depos found</option>';
            return;
        }
        
        depos.forEach(depo => {
            const option = document.createElement('option');
            option.value = depo.depo_id || depo.id;
            const depoName = depo.depo_name || depo.name || '';
            option.textContent = depoName ? `${depo.depo_id || depo.id} - ${depoName}` : (depo.depo_id || depo.id);
            depoSelect.appendChild(option);
        });
    } catch (error) {
        console.error('[POSITION] Failed to load depos:', error);
        const depoSelect = document.getElementById('pos-depo') || document.getElementById('swal-pos-depo');
        if (depoSelect) {
            depoSelect.innerHTML = '<option value="">Error loading depos</option>';
        }
    }
}

async function savePositionHistory() {
    const employee_nik = document.getElementById('pos-nik')?.value;
    const job_title_code = document.getElementById('pos-job-title')?.value;
    const effective_date = document.getElementById('pos-effective-date')?.value;
    const end_date = document.getElementById('pos-end-date')?.value || null;
    const notes = document.getElementById('pos-notes')?.value || null;
    
    // Get location based on scope
    const jobTitleSelect = document.getElementById('pos-job-title');
    const scopeType = jobTitleSelect?.options[jobTitleSelect.selectedIndex]?.getAttribute('data-scope');
    
    let depo_id = null;
    let branch_id = null;
    let region_id = null;
    
    if (scopeType === 'DEPO') {
        depo_id = document.getElementById('pos-depo')?.value || null;
        if (!depo_id) {
            Swal.fire({ icon: 'error', title: 'Validation Error', text: 'Depo is required for DEPO scope' });
            return;
        }
    } else if (scopeType === 'BRANCH') {
        branch_id = document.getElementById('pos-branch')?.value || null;
        if (!branch_id) {
            Swal.fire({ icon: 'error', title: 'Validation Error', text: 'Branch is required for BRANCH scope' });
            return;
        }
    } else if (scopeType === 'REGION') {
        region_id = document.getElementById('pos-region')?.value || null;
        if (!region_id) {
            Swal.fire({ icon: 'error', title: 'Validation Error', text: 'Region is required for REGION scope' });
            return;
        }
    }
    
    if (!employee_nik || !job_title_code || !effective_date) {
        Swal.fire({ icon: 'error', title: 'Validation Error', text: 'Employee, Job Title, and Effective Date are required' });
        return;
    }
    
    const posData = {
        employee_nik,
        job_title_code,
        depo_id,
        branch_id,
        region_id,
        effective_date,
        end_date,
        notes
    };
    
    try {
        const response = await authenticatedFetch('/api/user-management/position-history', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(posData)
        });
        const result = await response.json();
        if (result.status === 'success') {
            closeCreatePositionModal();
            window.positionHistoryDataNeedsRefresh = true;
            await loadPositionHistory(1, getPositionHistoryFilters());
            Swal.fire({
                icon: 'success',
                title: 'Success!',
                text: 'Position history created successfully',
                timer: 2000,
                showConfirmButton: false
            });
        } else {
            Swal.fire({ icon: 'error', title: 'Error', text: result.message || 'Failed to create position history' });
        }
    } catch (error) {
        Swal.fire({ icon: 'error', title: 'Error', text: 'Error: ' + error.message });
    }
}

// Helper functions for loading location data (backward compatibility)

// OLD CODE REMOVED - Using Native HTML Modal now
// The following code was removed as it used SweetAlert2:
// - Old Swal.fire() implementation
// - Old didOpen handlers
// - Old preConfirm handlers
// All functionality has been moved to Native HTML modal above
// Universal functions loadDeposForPosition() and loadBranchesForPosition() are defined above

// OLD CODE REMOVED - All SweetAlert2 code has been removed
// The following large block of code was removed (lines ~2260-2657):
// - HTML template strings
// - didOpen handlers
// - preConfirm handlers
// - Swal.fire() calls
// All functionality has been moved to Native HTML modal above

async function endPositionHistory(positionId, employeeNik, employeeName) {
    const result = await Swal.fire({
        title: 'End Position?',
        html: `
            <p class="text-sm text-gray-600 mb-2">Employee: <strong>${employeeName || employeeNik}</strong></p>
            <p class="text-sm text-gray-600">This will set the end date to today (${new Date().toISOString().split('T')[0]}).</p>
            <p class="text-xs text-gray-500 mt-2">This action cannot be undone. Use this for resignations or position terminations.</p>
        `,
        icon: 'warning',
        showCancelButton: true,
        confirmButtonColor: '#f59e0b',
        cancelButtonColor: '#6b7280',
        confirmButtonText: '<i class="fas fa-stop-circle"></i> End Position',
        cancelButtonText: 'Cancel'
    });
    
    if (result.isConfirmed) {
        try {
            const today = new Date().toISOString().split('T')[0];
            const response = await authenticatedFetch(`/api/user-management/position-history/${positionId}`, {
                method: 'PUT',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({
                    end_date: today
                })
            });
            const data = await response.json();
            if (data.status === 'success') {
                window.positionHistoryDataNeedsRefresh = true;
                await loadPositionHistory(1, getPositionHistoryFilters());
                Swal.fire({
                    icon: 'success',
                    title: 'Success!',
                    text: 'Position ended successfully',
                    timer: 2000,
                    showConfirmButton: false
                });
            } else {
                Swal.fire({
                    icon: 'error',
                    title: 'Error',
                    text: data.message || 'Failed to end position'
                });
            }
        } catch (error) {
            Swal.fire({
                icon: 'error',
                title: 'Error',
                text: 'Error: ' + error.message
            });
        }
    }
}

// OLD CODE REMOVED - All remaining SweetAlert2 code has been removed
// The following large block of code was removed (lines ~2335-2729):
// - HTML template strings
// - didOpen handlers
// - preConfirm handlers
// - Swal.fire() calls
// All functionality has been moved to Native HTML modal above

// OLD CODE REMOVED - Duplicate functions removed
// Universal functions loadDeposForPosition() and loadBranchesForPosition() are defined above

// OLD CODE REMOVED - Duplicate functions removed
// Universal functions loadDeposForPosition() and loadBranchesForPosition() are defined above




// Debounce search to avoid too many API calls
let searchTimeout;
function debounceSearch(callback, delay = 500) {
    clearTimeout(searchTimeout);
    searchTimeout = setTimeout(callback, delay);
}

async function showCreateSlotModal() {
    try {
        // Load job titles, regions, and div_sls in parallel
        const [jobTitlesRes, regionsRes, divSlsRes] = await Promise.all([
            authenticatedFetch('/api/user-management/job-titles'),
            authenticatedFetch('/api/auth/regions'),
            authenticatedFetch('/api/user-management/div-sls')
        ]);
        
        const jobTitlesData = await jobTitlesRes.json();
        const jobTitles = jobTitlesData.job_titles || [];
        
        // Store job titles mapping globally
        window.jobTitlesMap = {};
        jobTitles.forEach(jt => {
            window.jobTitlesMap[jt.code] = {
                code: jt.code,
                name: jt.name,
                role_level: jt.role_level,
                req_region: jt.req_region || false,
                req_branch: jt.req_branch || false,
                req_depo: jt.req_depo || false
            };
        });
        
        // Load regions for dropdown
        const regionsData = await regionsRes.json();
        const regions = regionsData.regions || [];
        
        // Load div_sls for dropdown
        const divSlsData = await divSlsRes.json();
        const divSls = divSlsData.div_sls || [];
        
        // Build job title options HTML
        const jobTitleOptions = jobTitles.map(jt => 
            `<option value="${jt.code}">${jt.name} (${jt.code}) - ${jt.role_level}</option>`
        ).join('');
        
        // Build region options HTML
        const regionOptions = '<option value="">-- Select Region --</option>' + 
            regions.map(r => `<option value="${r.region_id}">${r.region_name} (${r.region_id})</option>`).join('');
        
        // Build div_sls options HTML
        const divSlsOptions = divSls.map(div => 
            `<option value="${div.code}">${div.name} (${div.code})</option>`
        ).join('');
        
        const modalHTML = `
            <div id="modal-create-slot-overlay" class="modal-overlay" onclick="if(event.target===this) closeCreateSlotModal()">
            <div class="modal-content">
                <div class="modal-header">
                    <h3>Create New Slot</h3>
                    <button class="modal-close" onclick="closeCreateSlotModal()" type="button" title="Close">&times;</button>
                </div>
                <div class="modal-body">
                    <div class="form-table">
                        <div class="form-table-row">
                            <label class="form-table-label">Job Title <span class="required">*</span></label>
                            <div class="form-table-input">
                                <select id="slot-job-title" required onchange="handleJobTitleChange()">
                                    <option value="">Select Job Title *</option>
                                    ${jobTitleOptions}
                                </select>
                                <div class="help-text">Job title determines required location fields</div>
                            </div>
                        </div>
                        <div class="form-table-row">
                            <label class="form-table-label">Div SLS</label>
                            <div class="form-table-input">
                                <select id="slot-div-sls">
                                    <option value="">-- Select Division --</option>
                                    ${divSlsOptions}
                                </select>
                                <div class="help-text">Select from master divisions</div>
                            </div>
                        </div>
                        <div class="form-table-row field-hidden" id="row-region-id">
                            <label class="form-table-label">Region ID</label>
                            <div class="form-table-input">
                                <select id="slot-region-id" onchange="handleRegionChange()">
                                    ${regionOptions}
                                </select>
                                <div class="help-text">Select from master regions</div>
                            </div>
                        </div>
                        <div class="form-table-row field-hidden" id="row-branch-id">
                            <label class="form-table-label">Branch ID</label>
                            <div class="form-table-input">
                                <select id="slot-branch-id" onchange="handleBranchChange()" disabled>
                                    <option value="">-- Select Region First --</option>
                                </select>
                                <div class="help-text">Select from master branches</div>
                            </div>
                        </div>
                        <div class="form-table-row field-hidden" id="row-depo-id">
                            <label class="form-table-label">Depo ID</label>
                            <div class="form-table-input">
                                <select id="slot-depo-id" disabled>
                                    <option value="">-- Select Branch First --</option>
                                </select>
                                <div class="help-text">Select from master depos</div>
                            </div>
                        </div>
                        <div class="form-table-row">
                            <label class="form-table-label">Sales Code <span class="required">*</span></label>
                            <div class="form-table-input">
                                <input type="text" id="slot-sales-code" placeholder="Sales Code (e.g., 250001)" required>
                                <div class="help-text" id="slot-sales-code-help">Sales code (Slot ID format depends on job title scope)</div>
                            </div>
                        </div>
                    </div>
                </div>
                <div class="modal-footer">
                    <button class="btn btn-secondary" onclick="closeCreateSlotModal()" type="button">Cancel</button>
                    <button class="btn btn-primary" onclick="saveSlot()" type="button">Create</button>
                </div>
            </div>
            </div>
        `;
        
        document.body.insertAdjacentHTML('beforeend', modalHTML);
        
        const handleEsc = (e) => {
            if (e.key === 'Escape') {
                closeCreateSlotModal();
                document.removeEventListener('keydown', handleEsc);
            }
        };
        document.addEventListener('keydown', handleEsc);
        
        setTimeout(() => {
            const jobTitleSelect = document.getElementById('slot-job-title');
            if (jobTitleSelect) jobTitleSelect.focus();
        }, 100);
    } catch (error) {
        Swal.fire({ icon: 'error', title: 'Error', text: 'Failed to load data: ' + error.message });
    }
}

// Handle job title change - show/hide fields based on req_* requirements
window.handleJobTitleChange = async function() {
    const jobTitleCode = document.getElementById('slot-job-title').value;
    const jobTitle = window.jobTitlesMap?.[jobTitleCode];
    const helpTextEl = document.getElementById('slot-sales-code-help');
    
    if (!jobTitle) {
        // Reset everything if no job title selected
        document.getElementById('row-region-id').classList.add('field-hidden');
        document.getElementById('row-branch-id').classList.add('field-hidden');
        document.getElementById('row-depo-id').classList.add('field-hidden');
        if (helpTextEl) helpTextEl.textContent = 'Sales code (Slot ID format depends on job title scope)';
        return;
    }
    
    // ✅ Update help text berdasarkan scope job_title
    if (helpTextEl) {
        if (jobTitle.req_depo) {
            helpTextEl.textContent = 'Sales code (Slot ID will be generated as: depo_id-sales_code)';
        } else if (jobTitle.req_branch) {
            helpTextEl.textContent = 'Sales code (Slot ID will be generated as: branch_id-sales_code)';
        } else if (jobTitle.req_region) {
            helpTextEl.textContent = 'Sales code (Slot ID will be generated as: region_id-sales_code)';
        } else {
            helpTextEl.textContent = 'Sales code (Slot ID format depends on job title scope)';
        }
    }
    
    const reqRegion = jobTitle.req_region || false;
    const reqBranch = jobTitle.req_branch || false;
    const reqDepo = jobTitle.req_depo || false;
    
    // Show/hide and mark required fields
    const regionRow = document.getElementById('row-region-id');
    const branchRow = document.getElementById('row-branch-id');
    const depoRow = document.getElementById('row-depo-id');
    
    const regionSelect = document.getElementById('slot-region-id');
    const branchSelect = document.getElementById('slot-branch-id');
    const depoSelect = document.getElementById('slot-depo-id');
    
    if (!regionRow || !branchRow || !depoRow) return;
    
    // Region field
    const regionLabel = regionRow.querySelector('.form-table-label');
    if (reqRegion) {
        regionRow.classList.remove('field-hidden');
        regionSelect.required = true;
        if (regionLabel) regionLabel.innerHTML = 'Region ID <span class="required">*</span>';
    } else {
        regionRow.classList.add('field-hidden');
        regionSelect.required = false;
        regionSelect.value = '';
        if (regionLabel) regionLabel.innerHTML = 'Region ID';
    }
    
    // Branch field
    const branchLabel = branchRow.querySelector('.form-table-label');
    if (reqBranch) {
        branchRow.classList.remove('field-hidden');
        branchSelect.required = true;
        if (branchLabel) branchLabel.innerHTML = 'Branch ID <span class="required">*</span>';
    } else {
        branchRow.classList.add('field-hidden');
        branchSelect.required = false;
        branchSelect.value = '';
        branchSelect.disabled = true;
        if (branchLabel) branchLabel.innerHTML = 'Branch ID';
    }
    
    // Depo field
    const depoLabel = depoRow.querySelector('.form-table-label');
    if (reqDepo) {
        depoRow.classList.remove('field-hidden');
        depoSelect.required = true;
        if (depoLabel) depoLabel.innerHTML = 'Depo ID <span class="required">*</span>';
    } else {
        depoRow.classList.add('field-hidden');
        depoSelect.required = false;
        depoSelect.value = '';
        depoSelect.disabled = true;
        if (depoLabel) depoLabel.innerHTML = 'Depo ID';
    }
    
    // Reset cascading dropdowns
    if (!reqRegion) {
        branchSelect.innerHTML = '<option value="">-- Select Region First --</option>';
        depoSelect.innerHTML = '<option value="">-- Select Branch First --</option>';
    }
}

// Handle region change - load branches
window.handleRegionChange = async function() {
    const regionId = document.getElementById('slot-region-id').value;
    const branchSelect = document.getElementById('slot-branch-id');
    const depoSelect = document.getElementById('slot-depo-id');
    
    if (!branchSelect || !depoSelect) return;
    
    // Reset branch and depo
    branchSelect.innerHTML = '<option value="">Loading...</option>';
    branchSelect.disabled = true;
    depoSelect.innerHTML = '<option value="">-- Select Branch First --</option>';
    depoSelect.disabled = true;
    
    if (!regionId) {
        branchSelect.innerHTML = '<option value="">-- Select Region First --</option>';
        return;
    }
    
    try {
        const branchesRes = await authenticatedFetch(`/api/auth/branches?region_id=${regionId}`);
        const branchesData = await branchesRes.json();
        const branches = branchesData.branches || [];
        
        branchSelect.innerHTML = '<option value="">-- Select Branch --</option>' +
            branches.map(b => `<option value="${b.branch_id}">${b.branch_name} (${b.branch_id})</option>`).join('');
        branchSelect.disabled = false;
    } catch (error) {
        branchSelect.innerHTML = '<option value="">Error loading branches</option>';
        console.error('Failed to load branches:', error);
    }
}

// Handle branch change - load depos
window.handleBranchChange = async function() {
    const branchId = document.getElementById('slot-branch-id').value;
    const depoSelect = document.getElementById('slot-depo-id');
    
    if (!depoSelect) return;
    
    depoSelect.innerHTML = '<option value="">Loading...</option>';
    depoSelect.disabled = true;
    
    if (!branchId) {
        depoSelect.innerHTML = '<option value="">-- Select Branch First --</option>';
        return;
    }
    
    try {
        const deposRes = await authenticatedFetch(`/api/auth/depos?branch_id=${branchId}`);
        const deposData = await deposRes.json();
        const depos = deposData.depos || [];
        
        depoSelect.innerHTML = '<option value="">-- Select Depo --</option>' +
            depos.map(d => `<option value="${d.depo_id}">${d.depo_name} (${d.depo_id})</option>`).join('');
        depoSelect.disabled = false;
    } catch (error) {
        depoSelect.innerHTML = '<option value="">Error loading depos</option>';
        console.error('Failed to load depos:', error);
    }
}

function closeCreateSlotModal() {
    const overlay = document.getElementById('modal-create-slot-overlay');
    if (overlay) overlay.remove();
}

async function saveSlot() {
    const jobTitleCode = document.getElementById('slot-job-title').value;
    const jobTitle = window.jobTitlesMap?.[jobTitleCode];
    
    if (!jobTitle) {
        Swal.fire({ icon: 'error', title: 'Validation Error', text: 'Please select a job title' });
        return;
    }
    
    const salesCode = document.getElementById('slot-sales-code').value?.trim();
    
    // Validation: sales_code wajib
    if (!salesCode) {
        Swal.fire({ icon: 'error', title: 'Validation Error', text: 'Sales Code is required' });
        return;
    }
    
    const slotData = {
        sales_code: salesCode,  // ✅ Wajib: sales_code
        job_title: jobTitleCode,
        region_id: document.getElementById('slot-region-id').value || null,
        depo_id: document.getElementById('slot-depo-id').value || null,
        branch_id: document.getElementById('slot-branch-id').value || null,
        div_sls: document.getElementById('slot-div-sls').value || null
        // ✅ slot_id akan di-generate di backend berdasarkan job_title scope
    };
    
    // Validation: Job Title wajib
    if (!slotData.job_title) {
        Swal.fire({ icon: 'error', title: 'Validation Error', text: 'Job Title is required' });
        return;
    }
    
    // ✅ Validate required fields based on req_* requirements from job title
    // (Backend juga akan validasi, tapi kita validasi di frontend untuk UX yang lebih baik)
    if (jobTitle.req_region && !slotData.region_id) {
        Swal.fire({ icon: 'error', title: 'Validation Error', text: 'Region ID is required for this job title. Slot ID format: region_id-sales_code' });
        return;
    }
    if (jobTitle.req_branch && !slotData.branch_id) {
        Swal.fire({ icon: 'error', title: 'Validation Error', text: 'Branch ID is required for this job title. Slot ID format: branch_id-sales_code' });
        return;
    }
    if (jobTitle.req_depo && !slotData.depo_id) {
        Swal.fire({ icon: 'error', title: 'Validation Error', text: 'Depo ID is required for this job title. Slot ID format: depo_id-sales_code' });
        return;
    }
    
    try {
        const response = await authenticatedFetch('/api/user-management/slots', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(slotData)
        });
        const result = await response.json();
        if (result.status === 'success') {
            closeCreateSlotModal();
            await loadSlots(slotsPage, getSlotFilters());
            Swal.fire({ icon: 'success', title: 'Success!', text: 'Slot created successfully', timer: 2000, showConfirmButton: false });
        } else {
            // Display detailed error message from backend
            // FastAPI HTTPException returns: {"detail": "error message"}
            // Custom exception handler returns: {"status": "error", "message": "error message"}
            const errorMessage = result.message || result.detail || 'Failed to create slot';
            Swal.fire({ icon: 'error', title: 'Error', text: errorMessage });
        }
    } catch (error) {
        // Handle network errors or JSON parse errors
        let errorMessage = 'Failed to create slot: ' + error.message;
        
        // If response is available, try to get error message from it
        if (error.response) {
            try {
                const errorData = await error.response.json();
                errorMessage = errorData.message || errorData.detail || errorMessage;
            } catch (e) {
                // If parsing fails, use original error message
            }
        }
        
        Swal.fire({ icon: 'error', title: 'Error', text: errorMessage });
    }
}

// ============================================
// CREATE EMPLOYEE MODAL (Native HTML - 2-column layout)
// ============================================
async function showCreateEmployeeModal() {
    const modalHTML = `
        <div id="modal-create-employee-overlay" class="modal-overlay" onclick="if(event.target===this) closeCreateEmployeeModal()">
            <div class="modal-content">
                <div class="modal-header">
                    <h3>Create New Employee</h3>
                    <button class="modal-close" onclick="closeCreateEmployeeModal()" type="button" title="Close">&times;</button>
                </div>
                <div class="modal-body">
                    <div class="form-table">
                        <div class="form-table-row">
                            <label class="form-table-label">NIK <span class="required">*</span></label>
                            <div class="form-table-input">
                                <input type="text" id="emp-nik" placeholder="NIK *" required>
                                <div class="help-text">Unique employee identifier</div>
                            </div>
                        </div>
                        <div class="form-table-row">
                            <label class="form-table-label">Full Name <span class="required">*</span></label>
                            <div class="form-table-input">
                                <input type="text" id="emp-full-name" placeholder="Full Name *" required>
                                <div class="help-text">Employee full name</div>
                            </div>
                        </div>
                        <div class="form-table-row">
                            <label class="form-table-label">Email</label>
                            <div class="form-table-input">
                                <input type="email" id="emp-email" placeholder="Email (optional)">
                                <div class="help-text">Optional email address</div>
                            </div>
                        </div>
                        <div class="form-table-row">
                            <label class="form-table-label">Phone</label>
                            <div class="form-table-input">
                                <input type="text" id="emp-phone" placeholder="Phone (optional)">
                                <div class="help-text">Optional phone number</div>
                            </div>
                        </div>
                        <div class="form-table-row">
                            <label class="form-table-label">Password</label>
                            <div class="form-table-input">
                                <input type="password" id="emp-password" placeholder="Password (optional)">
                                <div class="help-text">Optional initial password</div>
                            </div>
                        </div>
                    </div>
                </div>
                <div class="modal-footer">
                    <button class="btn btn-secondary" onclick="closeCreateEmployeeModal()" type="button">Cancel</button>
                    <button class="btn btn-primary" onclick="saveEmployee()" type="button">Create</button>
                </div>
            </div>
        </div>
    `;
    
    document.body.insertAdjacentHTML('beforeend', modalHTML);
    
    const handleEsc = (e) => {
        if (e.key === 'Escape') {
            closeCreateEmployeeModal();
            document.removeEventListener('keydown', handleEsc);
        }
    };
    document.addEventListener('keydown', handleEsc);
    
    setTimeout(() => {
        const nikInput = document.getElementById('emp-nik');
        if (nikInput) nikInput.focus();
    }, 100);
}

function closeCreateEmployeeModal() {
    const overlay = document.getElementById('modal-create-employee-overlay');
    if (overlay) overlay.remove();
}

async function saveEmployee() {
    const empData = {
        nik: document.getElementById('emp-nik').value,
        full_name: document.getElementById('emp-full-name').value,
        email: document.getElementById('emp-email').value || null,
        phone: document.getElementById('emp-phone').value || null,
        password: document.getElementById('emp-password').value || null
    };
    
    if (!empData.nik || !empData.full_name) {
        Swal.fire({ icon: 'error', title: 'Validation Error', text: 'NIK and Full Name are required' });
        return;
    }
    
    try {
        const response = await authenticatedFetch('/api/user-management/employees', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(empData)
        });
        const result = await response.json();
        if (result.status === 'success') {
            closeCreateEmployeeModal();
            // Reload current page (no need to load all data)
            await loadEmployees(employeesPage, getEmployeeFilters());
            Swal.fire({ icon: 'success', title: 'Success!', text: 'Employee created successfully', timer: 2000, showConfirmButton: false });
        } else {
            Swal.fire({ icon: 'error', title: 'Error', text: result.message || 'Failed to create employee' });
        }
    } catch (error) {
        Swal.fire({ icon: 'error', title: 'Error', text: 'Error: ' + error.message });
    }
}

// OLD MODAL REMOVED - All modal functions have been unified to use Native HTML with 2-column layout

async function showCreateAssignmentModal(slotId = null) {
    // Load slots for dropdown
    let slots = [];
    try {
        const slotsResponse = await authenticatedFetch('/api/user-management/slots?limit=1000&is_active=true');
        const slotsData = await slotsResponse.json();
        slots = slotsData.status === 'success' ? (slotsData.slots || []) : [];
    } catch (error) {
        console.error('Failed to load slots:', error);
    }
    
    // If slotId is provided, skip slot selection
    if (!slotId) {
        // Build slot options
        const slotOptions = slots.map(slot => {
            const location = slot.depo_name || slot.branch_name || slot.region_name || 'ALL';
            return `<option value="${slot.slot_id}">${slot.slot_id} - ${location}${slot.job_title ? ' (' + slot.job_title + ')' : ''}</option>`;
        }).join('');
        
        // Step 1: Get slot ID first (dropdown, bukan freetext)
        const { value: selectedSlotId } = await Swal.fire({
            title: 'Create Assignment',
            html: `
                <div class="text-left">
                    <div class="bg-gradient-to-br from-gray-50 to-white rounded-xl shadow-lg border border-gray-200 overflow-hidden">
                        <div class="p-3">
                            <table class="w-full text-xs" style="border-collapse: separate; border-spacing: 0 0.5rem;">
                                <tr class="group">
                                    <td class="px-3 py-2 bg-indigo-50 border-r-2 border-gray-200 font-semibold text-gray-700 align-top" style="width: 140px;">
                                        <div class="flex items-center gap-1.5">
                                            <div class="w-5 h-5 bg-gradient-to-br from-purple-500 to-purple-600 rounded flex items-center justify-center shadow-sm flex-shrink-0">
                                                <i class="fas fa-briefcase text-white text-xs"></i>
                                            </div>
                                            <span>Slot ID <span class="text-red-500">*</span></span>
                                        </div>
                                    </td>
                                    <td class="px-3 py-2 bg-white">
                                        <select id="swal-assign-slot-id" class="w-full px-2.5 py-1.5 border-2 border-gray-200 rounded-lg text-xs focus:outline-none focus:border-indigo-500 focus:ring-1 focus:ring-indigo-200 transition-all bg-white" required>
                                            <option value="">-- Select Slot --</option>
                                            ${slotOptions}
                                        </select>
                                        <p class="text-xs text-gray-400 mt-0.5">
                                            <i class="fas fa-info-circle text-xs"></i> Select slot to assign employee
                                        </p>
                                    </td>
                                </tr>
                            </table>
                        </div>
                    </div>
                </div>
            `,
            width: '700px',
            focusConfirm: false,
            showCancelButton: true,
            confirmButtonText: 'Next',
            preConfirm: () => {
                const selectSlotId = document.getElementById('swal-assign-slot-id').value;
                if (!selectSlotId) {
                    Swal.showValidationMessage('Slot ID is required');
                    return false;
                }
                return selectSlotId;
            }
        });
        
        if (!selectedSlotId) return;
        slotId = selectedSlotId;
    }
    
    // Step 2: Load eligible employees for this slot
    try {
        const eligibleRes = await authenticatedFetch(`/api/user-management/employees/eligible-for-slot?slot_id=${slotId}`);
        const eligibleData = await eligibleRes.json();
        
        if (eligibleData.status !== 'success' || !eligibleData.eligible_employees) {
            Swal.fire('Error', 'Failed to load eligible employees', 'error');
            return;
        }
        
        const eligibleEmployees = eligibleData.eligible_employees;
        
        if (eligibleEmployees.length === 0) {
            Swal.fire({
                icon: 'info',
                title: 'No Eligible Employees Found',
                html: `
                    <div class="text-left">
                        <p class="text-sm text-gray-700 mb-3">
                            No eligible employees found for slot <strong>${slotId}</strong>.
                        </p>
                        <p class="text-sm text-gray-600 mb-2">
                            This means there are no employees in the position history with location matching this slot.
                        </p>
                        <div class="bg-blue-50 border-l-4 border-blue-400 p-3 mt-3">
                            <p class="text-sm text-blue-800 font-semibold mb-1">
                                <i class="fas fa-info-circle mr-1"></i> Action Required:
                            </p>
                            <p class="text-sm text-blue-700">
                                Please contact <strong>Admin HR</strong> to update employee position history (mutasi karyawan) for this location.
                            </p>
                        </div>
                    </div>
                `,
                confirmButtonText: 'OK',
                confirmButtonColor: '#6366f1'
            });
            return;
        }
        
        // Build employee options (allow already assigned employees, but show warning)
        const employeeOptions = eligibleEmployees.map(emp => {
            const assignedBadge = emp.is_assigned ? `<span class="text-xs text-orange-600 font-semibold">⚠️ Currently assigned to ${emp.assigned_slot_id}</span>` : '';
            const locationInfo = emp.depo_id || emp.branch_id || emp.region_id || 'ALL';
            return `<option value="${emp.nik}" data-assigned="${emp.is_assigned ? 'true' : 'false'}" data-assigned-slot="${emp.assigned_slot_id || ''}">${emp.full_name} (${emp.nik}) - ${emp.job_title_name} - ${locationInfo} ${assignedBadge}</option>`;
        }).join('');
        
        // Step 3: Show employee selection
        const { value: formValues } = await Swal.fire({
            title: `Select Employee for Slot: ${slotId}`,
            html: `
                <div class="text-left">
                    <div class="bg-gradient-to-br from-gray-50 to-white rounded-xl shadow-lg border border-gray-200 overflow-hidden mb-3">
                        <div class="p-3 bg-blue-50 border-b border-blue-200">
                            <div class="flex items-center gap-2 text-xs">
                                <i class="fas fa-info-circle text-blue-600"></i>
                                <span class="text-gray-700"><strong>Location:</strong> ${eligibleData.slot_location.depo_id || eligibleData.slot_location.branch_id || eligibleData.slot_location.region_id || 'ALL'}</span>
                                <span class="text-gray-500">|</span>
                                <span class="text-gray-700"><strong>Eligible:</strong> ${eligibleData.total_eligible} employees</span>
                            </div>
                        </div>
                    </div>
                    <div class="bg-gradient-to-br from-gray-50 to-white rounded-xl shadow-lg border border-gray-200 overflow-hidden">
                        <div class="p-3">
                            <table class="w-full text-xs" style="border-collapse: separate; border-spacing: 0 0.5rem;">
                                <tr class="group">
                                    <td class="px-3 py-2 bg-indigo-50 border-r-2 border-gray-200 font-semibold text-gray-700 align-top" style="width: 140px;">
                                        <div class="flex items-center gap-1.5">
                                            <div class="w-5 h-5 bg-gradient-to-br from-blue-500 to-blue-600 rounded flex items-center justify-center shadow-sm flex-shrink-0">
                                                <i class="fas fa-user text-white text-xs"></i>
                                            </div>
                                            <span>Employee <span class="text-red-500">*</span></span>
                                        </div>
                                    </td>
                                    <td class="px-3 py-2 bg-white">
                                        <select id="swal-assign-nik" class="w-full px-2.5 py-1.5 border-2 border-gray-200 rounded-lg text-xs focus:outline-none focus:border-indigo-500 focus:ring-1 focus:ring-indigo-200 transition-all bg-white" required>
                                            <option value="">Select Employee *</option>
                                            ${employeeOptions}
                                        </select>
                                        <p class="text-xs text-gray-400 mt-0.5">
                                            <i class="fas fa-info-circle text-xs"></i> Select from eligible employees
                                        </p>
                                    </td>
                                </tr>
                            </table>
                        </div>
                    </div>
                </div>
            `,
            width: '700px',
            focusConfirm: false,
            showCancelButton: true,
            confirmButtonText: 'Create Assignment',
            preConfirm: async () => {
                const nik = document.getElementById('swal-assign-nik').value;
                if (!nik) {
                    Swal.showValidationMessage('Please select an employee');
                    return false;
                }
                
                // Check if employee is already assigned
                const selectedOption = document.querySelector(`#swal-assign-nik option[value="${nik}"]`);
                const isAlreadyAssigned = selectedOption?.getAttribute('data-assigned') === 'true';
                const assignedSlotId = selectedOption?.getAttribute('data-assigned-slot') || '';
                
                // If employee is already assigned, show warning
                if (isAlreadyAssigned && assignedSlotId) {
                    const confirmReassign = await Swal.fire({
                        title: '⚠️ Employee Already Assigned',
                        html: `
                            <div class="text-left">
                                <p class="text-sm text-gray-700 mb-3">
                                    This employee is currently assigned to slot <strong>${assignedSlotId}</strong>.
                                </p>
                                <p class="text-sm text-orange-600 mb-3">
                                    <strong>Warning:</strong> Assigning this employee to slot <strong>${slotId}</strong> will make slot <strong>${assignedSlotId}</strong> VACANT.
                                </p>
                                <p class="text-sm text-gray-600">
                                    Do you want to continue?
                                </p>
                            </div>
                        `,
                        icon: 'warning',
                        showCancelButton: true,
                        confirmButtonText: 'Yes, Reassign Employee',
                        cancelButtonText: 'Cancel',
                        confirmButtonColor: '#f59e0b'
                    });
                    
                    if (!confirmReassign.isConfirmed) {
                        return false;
                    }
                }
                
                try {
                    // If employee is already assigned, delete old assignment first
                    if (isAlreadyAssigned && assignedSlotId) {
                        await authenticatedFetch(`/api/user-management/assignments/${nik}`, {
                            method: 'DELETE'
                        });
                    }
                    
                    // Create new assignment
                const assignData = {
                    nik: nik,
                    slot_id: slotId
                };
                
                    const response = await authenticatedFetch('/api/user-management/assignments', {
                        method: 'POST',
                        headers: { 'Content-Type': 'application/json' },
                        body: JSON.stringify(assignData)
                    });
                    const result = await response.json();
                    if (result.status === 'success') {
                        // Tab assignments removed, just reload slots
                        await loadSlots(1, getSlotFilters());
                        return result;
                    } else {
                        Swal.showValidationMessage(result.message || 'Failed to create assignment');
                        return false;
                    }
                } catch (error) {
                    Swal.showValidationMessage('Error: ' + error.message);
                    return false;
                }
            }
        });
        
        if (formValues) {
            Swal.fire('Success!', 'Assignment created successfully', 'success');
        }
    } catch (error) {
        Swal.fire('Error', 'Failed to load eligible employees: ' + error.message, 'error');
    }
}

// Unified Assignment Modal (Single or Bulk)
async function showUnifiedAssignmentModal(slotId = null) {
    try {
        // Load filter data
        const [regionsRes, branchesRes, deposRes, slotsRes] = await Promise.all([
            authenticatedFetch('/api/auth/regions'),
            authenticatedFetch('/api/auth/branches'),
            authenticatedFetch('/api/auth/depos'),
            authenticatedFetch('/api/user-management/slots?limit=1000&is_active=true')
        ]);
        
        const regionsData = await regionsRes.json();
        const branchesData = await branchesRes.json();
        const deposData = await deposRes.json();
        const slotsData = await slotsRes.json();
        
        const regions = regionsData.status === 'success' ? (regionsData.regions || []) : [];
        const branches = branchesData.status === 'success' ? (branchesData.branches || []) : [];
        const depos = deposData.status === 'success' ? (deposData.depos || []) : [];
        const allSlots = slotsData.status === 'success' ? (slotsData.slots || []) : [];
        
        const regionOptions = '<option value="">All Regions</option>' + 
            regions.map(r => `<option value="${r.region_id}">${r.region_name} (${r.region_id})</option>`).join('');
        
        const branchOptions = '<option value="">All Branches</option>' + 
            branches.map(b => `<option value="${b.branch_id}">${b.branch_name} (${b.branch_id})</option>`).join('');
        
        const depoOptions = '<option value="">All Depos</option>' + 
            depos.map(d => `<option value="${d.depo_id}">${d.depo_name} (${d.depo_id})</option>`).join('');
        
        const slotOptions = '<option value="">-- Select Slot --</option>' +
            allSlots.map(s => `<option value="${s.slot_id}" ${s.slot_id === slotId ? 'selected' : ''}>${s.slot_id} - ${s.job_title || ''}</option>`).join('');
        
        const modalHTML = `
            <div id="modal-unified-assignment-overlay" class="modal-overlay" onclick="if(event.target===this) closeUnifiedAssignmentModal()">
                <div class="modal-content" style="max-width: 90vw; max-height: 90vh; overflow-y: auto;">
                    <div class="modal-header">
                        <h3>Add Assignment</h3>
                        <button class="modal-close" onclick="closeUnifiedAssignmentModal()" type="button" title="Close">&times;</button>
                    </div>
                    <div class="modal-body">
                        <!-- Mode Selection -->
                        <div class="mb-4">
                            <label class="block text-sm font-semibold text-gray-700 mb-2">Assignment Mode</label>
                            <div class="flex gap-2">
                                <button id="unified-mode-single" onclick="switchUnifiedAssignmentMode('single')" 
                                    class="px-4 py-2 bg-indigo-600 text-white rounded-lg text-sm font-semibold">
                                    <i class="fas fa-user mr-2"></i>Single Assignment
                                </button>
                                <button id="unified-mode-bulk" onclick="switchUnifiedAssignmentMode('bulk')" 
                                    class="px-4 py-2 bg-gray-200 text-gray-700 rounded-lg hover:bg-gray-300 text-sm font-semibold">
                                    <i class="fas fa-layer-group mr-2"></i>Bulk Assignment
                                </button>
                            </div>
                        </div>
                        
                        <!-- Single Assignment Mode -->
                        <div id="unified-single-mode" class="assignment-mode-panel">
                            <div class="mb-3">
                                <label class="block text-xs font-medium text-gray-700 mb-1">Slot ID <span class="text-red-500">*</span></label>
                                <select id="unified-single-slot-id" class="w-full px-3 py-2 border border-gray-300 rounded-lg text-sm" required>
                                    ${slotOptions}
                                </select>
                            </div>
                            <div class="mb-3">
                                <label class="block text-xs font-medium text-gray-700 mb-1">Employee <span class="text-red-500">*</span></label>
                                <select id="unified-single-employee" class="w-full px-3 py-2 border border-gray-300 rounded-lg text-sm" required disabled>
                                    <option value="">-- Select Slot First --</option>
                                </select>
                            </div>
                            <div class="flex justify-end gap-2">
                                <button onclick="closeUnifiedAssignmentModal()" class="px-4 py-2 bg-gray-200 text-gray-700 rounded-lg hover:bg-gray-300 text-sm font-semibold">Cancel</button>
                                <button onclick="processUnifiedSingleAssignment()" class="px-4 py-2 bg-indigo-600 text-white rounded-lg hover:bg-indigo-700 text-sm font-semibold">
                                    <i class="fas fa-save mr-2"></i>Create Assignment
                                </button>
                            </div>
                        </div>
                        
                        <!-- Bulk Assignment Mode -->
                        <div id="unified-bulk-mode" class="assignment-mode-panel hidden">
                            <div class="mb-4">
                                <h4 class="text-sm font-semibold text-gray-700 mb-3">Filter Location</h4>
                                <div class="grid grid-cols-3 gap-3">
                                    <div>
                                        <label class="block text-xs font-medium text-gray-700 mb-1">Region</label>
                                        <select id="unified-bulk-region" onchange="handleUnifiedBulkRegionChange()" class="w-full px-3 py-2 border border-gray-300 rounded-lg text-sm">
                                            ${regionOptions}
                                        </select>
                                    </div>
                                    <div>
                                        <label class="block text-xs font-medium text-gray-700 mb-1">Branch</label>
                                        <select id="unified-bulk-branch" onchange="handleUnifiedBulkBranchChange()" disabled class="w-full px-3 py-2 border border-gray-300 rounded-lg text-sm">
                                            <option value="">-- Select Region First --</option>
                                        </select>
                                    </div>
                                    <div>
                                        <label class="block text-xs font-medium text-gray-700 mb-1">Depo</label>
                                        <select id="unified-bulk-depo" disabled class="w-full px-3 py-2 border border-gray-300 rounded-lg text-sm">
                                            <option value="">-- Select Branch First --</option>
                                        </select>
                                    </div>
                                </div>
                                <button onclick="loadUnifiedBulkSlots()" class="mt-3 px-4 py-2 bg-indigo-600 text-white rounded-lg hover:bg-indigo-700 text-sm font-semibold">
                                    <i class="fas fa-search mr-2"></i>Load Slots
                                </button>
                            </div>
                            
                            <div id="unified-bulk-slots-container" class="hidden">
                                <h4 class="text-sm font-semibold text-gray-700 mb-3">Slots to Assign</h4>
                                <div class="overflow-x-auto border border-gray-200 rounded-lg max-h-96 overflow-y-auto">
                                    <table class="w-full text-xs">
                                        <thead class="bg-gray-100 sticky top-0">
                                            <tr>
                                                <th class="px-3 py-2 text-left font-semibold text-gray-700">Slot ID</th>
                                                <th class="px-3 py-2 text-left font-semibold text-gray-700">Job Title</th>
                                                <th class="px-3 py-2 text-left font-semibold text-gray-700">Location</th>
                                                <th class="px-3 py-2 text-left font-semibold text-gray-700">Current</th>
                                                <th class="px-3 py-2 text-left font-semibold text-gray-700">Assign Employee</th>
                                            </tr>
                                        </thead>
                                        <tbody id="unified-bulk-slots-body">
                                            <!-- Slots will be loaded here -->
                                        </tbody>
                                    </table>
                                </div>
                                <div class="mt-4 flex justify-end gap-2">
                                    <button onclick="closeUnifiedAssignmentModal()" class="px-4 py-2 bg-gray-200 text-gray-700 rounded-lg hover:bg-gray-300 text-sm font-semibold">Cancel</button>
                                    <button onclick="processUnifiedBulkAssignments()" class="px-4 py-2 bg-indigo-600 text-white rounded-lg hover:bg-indigo-700 text-sm font-semibold">
                                        <i class="fas fa-save mr-2"></i>Process All Assignments
                                    </button>
                                </div>
                            </div>
                        </div>
                    </div>
                </div>
            </div>
        `;
        
        document.body.insertAdjacentHTML('beforeend', modalHTML);
        
        // Initialize single mode
        switchUnifiedAssignmentMode('single');
        
        // Handle slot change for single mode
        document.getElementById('unified-single-slot-id').addEventListener('change', async function() {
            const slotId = this.value;
            const employeeSelect = document.getElementById('unified-single-employee');
            
            if (!slotId) {
                employeeSelect.innerHTML = '<option value="">-- Select Slot First --</option>';
                employeeSelect.disabled = true;
                return;
            }
            
            employeeSelect.innerHTML = '<option value="">Loading...</option>';
            employeeSelect.disabled = true;
            
            try {
                const eligibleRes = await authenticatedFetch(`/api/user-management/employees/eligible-for-slot?slot_id=${slotId}`);
                const eligibleData = await eligibleRes.json();
                
                if (eligibleData.status === 'success' && eligibleData.eligible_employees) {
                    const employees = eligibleData.eligible_employees;
                    employeeSelect.innerHTML = '<option value="">-- Select Employee --</option>' +
                        employees.map(emp => {
                            const assignedBadge = emp.is_assigned ? ' ⚠️' : '';
                            return `<option value="${emp.nik}" data-assigned="${emp.is_assigned ? 'true' : 'false'}" data-assigned-slot="${emp.assigned_slot_id || ''}">${emp.full_name} (${emp.nik})${assignedBadge}</option>`;
                        }).join('');
                } else {
                    employeeSelect.innerHTML = '<option value="">No eligible employees</option>';
                }
                employeeSelect.disabled = false;
            } catch (error) {
                employeeSelect.innerHTML = '<option value="">Error loading employees</option>';
                console.error('Failed to load eligible employees:', error);
            }
        });
        
        // If slotId provided, trigger change
        if (slotId) {
            document.getElementById('unified-single-slot-id').value = slotId;
            document.getElementById('unified-single-slot-id').dispatchEvent(new Event('change'));
        }
        
        const handleEsc = (e) => {
            if (e.key === 'Escape') {
                closeUnifiedAssignmentModal();
                document.removeEventListener('keydown', handleEsc);
            }
        };
        document.addEventListener('keydown', handleEsc);
    } catch (error) {
        Swal.fire('Error', 'Failed to load assignment modal: ' + error.message, 'error');
    }
}

// Switch unified assignment mode
window.switchUnifiedAssignmentMode = function(mode) {
    const singleBtn = document.getElementById('unified-mode-single');
    const bulkBtn = document.getElementById('unified-mode-bulk');
    const singlePanel = document.getElementById('unified-single-mode');
    const bulkPanel = document.getElementById('unified-bulk-mode');
    
    if (mode === 'single') {
        singleBtn.classList.remove('bg-gray-200', 'text-gray-700');
        singleBtn.classList.add('bg-indigo-600', 'text-white');
        bulkBtn.classList.remove('bg-indigo-600', 'text-white');
        bulkBtn.classList.add('bg-gray-200', 'text-gray-700');
        singlePanel.classList.remove('hidden');
        bulkPanel.classList.add('hidden');
    } else {
        bulkBtn.classList.remove('bg-gray-200', 'text-gray-700');
        bulkBtn.classList.add('bg-indigo-600', 'text-white');
        singleBtn.classList.remove('bg-indigo-600', 'text-white');
        singleBtn.classList.add('bg-gray-200', 'text-gray-700');
        bulkPanel.classList.remove('hidden');
        singlePanel.classList.add('hidden');
    }
}

// Process unified single assignment
window.processUnifiedSingleAssignment = async function() {
    const slotId = document.getElementById('unified-single-slot-id').value;
    const nik = document.getElementById('unified-single-employee').value;
    
    if (!slotId || !nik) {
        Swal.fire('Validation Error', 'Please select both slot and employee', 'error');
        return;
    }
    
    const employeeSelect = document.getElementById('unified-single-employee');
    const selectedOption = employeeSelect.querySelector(`option[value="${nik}"]`);
    const isAlreadyAssigned = selectedOption?.dataset.assigned === 'true';
    const assignedSlotId = selectedOption?.dataset.assignedSlot;
    
    if (isAlreadyAssigned && assignedSlotId && assignedSlotId !== slotId) {
        const confirm = await Swal.fire({
            title: '⚠️ Employee Already Assigned',
            html: `
                <div class="text-left">
                    <p class="text-sm text-gray-700 mb-2">
                        Employee is currently assigned to slot <strong>${assignedSlotId}</strong>.
                    </p>
                    <p class="text-sm text-orange-600 font-semibold mb-3">
                        Reassigning will make slot <strong>${assignedSlotId}</strong> VACANT.
                    </p>
                    <p class="text-sm text-gray-600">
                        Do you want to proceed?
                    </p>
                </div>
            `,
            icon: 'warning',
            showCancelButton: true,
            confirmButtonText: 'Yes, Reassign',
            cancelButtonText: 'Cancel',
            confirmButtonColor: '#f59e0b'
        });
        
        if (!confirm.isConfirmed) return;
        
        await authenticatedFetch(`/api/user-management/assignments/${nik}`, { method: 'DELETE' });
    }
    
    try {
        Swal.fire({
            title: 'Processing...',
            text: 'Creating assignment...',
            allowOutsideClick: false,
            didOpen: () => Swal.showLoading()
        });
        
        const response = await authenticatedFetch('/api/user-management/assignments', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ nik, slot_id: slotId, is_active: true })
        });
        
        const result = await response.json();
        Swal.close();
        
        if (response.ok && result.status === 'success') {
            await loadSlots(1, getSlotFilters());
            closeUnifiedAssignmentModal();
            Swal.fire('Success!', 'Assignment created successfully', 'success');
        } else {
            Swal.fire('Error', result.message || 'Failed to create assignment', 'error');
        }
    } catch (error) {
        Swal.close();
        Swal.fire('Error', 'Failed to create assignment: ' + error.message, 'error');
    }
}

// Close unified assignment modal
window.closeUnifiedAssignmentModal = function() {
    const overlay = document.getElementById('modal-unified-assignment-overlay');
    if (overlay) overlay.remove();
}

// Handle unified bulk region change
window.handleUnifiedBulkRegionChange = async function() {
    const regionId = document.getElementById('unified-bulk-region').value;
    const branchSelect = document.getElementById('unified-bulk-branch');
    const depoSelect = document.getElementById('unified-bulk-depo');
    
    branchSelect.innerHTML = '<option value="">-- Select Region First --</option>';
    branchSelect.disabled = true;
    depoSelect.innerHTML = '<option value="">-- Select Branch First --</option>';
    depoSelect.disabled = true;
    
    if (!regionId) {
        branchSelect.innerHTML = '<option value="">All Branches</option>';
        depoSelect.innerHTML = '<option value="">All Depos</option>';
        return;
    }
    
    try {
        const branchesRes = await authenticatedFetch(`/api/auth/branches?region_id=${regionId}`);
        const branchesData = await branchesRes.json();
        const branches = branchesData.branches || [];
        
        branchSelect.innerHTML = '<option value="">All Branches</option>' +
            branches.map(b => `<option value="${b.branch_id}">${b.branch_name} (${b.branch_id})</option>`).join('');
        branchSelect.disabled = false;
    } catch (error) {
        branchSelect.innerHTML = '<option value="">Error loading branches</option>';
        console.error('Failed to load branches:', error);
    }
};

// Handle unified bulk branch change
window.handleUnifiedBulkBranchChange = async function() {
    const branchId = document.getElementById('unified-bulk-branch').value;
    const depoSelect = document.getElementById('unified-bulk-depo');
    
    depoSelect.innerHTML = '<option value="">-- Select Branch First --</option>';
    depoSelect.disabled = true;
    
    if (!branchId) {
        depoSelect.innerHTML = '<option value="">All Depos</option>';
        depoSelect.disabled = false;
        return;
    }
    
    try {
        const deposRes = await authenticatedFetch(`/api/auth/depos?branch_id=${branchId}`);
        const deposData = await deposRes.json();
        const depos = deposData.depos || [];
        
        depoSelect.innerHTML = '<option value="">All Depos</option>' +
            depos.map(d => `<option value="${d.depo_id}">${d.depo_name} (${d.depo_id})</option>`).join('');
        depoSelect.disabled = false;
    } catch (error) {
        depoSelect.innerHTML = '<option value="">Error loading depos</option>';
        console.error('Failed to load depos:', error);
    }
};

// Load unified bulk slots (optimized with parallel loading)
window.loadUnifiedBulkSlots = async function() {
    const regionEl = document.getElementById('unified-bulk-region');
    const branchEl = document.getElementById('unified-bulk-branch');
    const depoEl = document.getElementById('unified-bulk-depo');
    
    if (!regionEl || !branchEl || !depoEl) {
        console.warn('[UNIFIED-BULK] Unified bulk assignment modal elements not found');
        return;
    }
    
    const regionId = regionEl.value;
    const branchId = branchEl.value;
    const depoId = depoEl.value;
    
    const params = new URLSearchParams({
        limit: '1000',
        is_active: 'true'
    });
    
    if (regionId) params.append('region_id', regionId);
    if (branchId) params.append('branch_id', branchId);
    if (depoId) params.append('depo_id', depoId);
    
    try {
        Swal.fire({
            title: 'Loading...',
            text: 'Loading slots and employees...',
            allowOutsideClick: false,
            didOpen: () => Swal.showLoading()
        });
        
        // Load slots and assignments in parallel
        const [slotsRes, assignmentsRes] = await Promise.all([
            authenticatedFetch(`/api/user-management/slots?${params}`),
            authenticatedFetch(`/api/user-management/assignments?limit=1000&is_active=true`)
        ]);
        
        const slotsData = await slotsRes.json();
        const assignmentsData = await assignmentsRes.json();
        
        Swal.close();
        
        if (slotsData.status !== 'success' || !slotsData.slots) {
            Swal.fire('Error', 'Failed to load slots', 'error');
            return;
        }
        
        const slots = slotsData.slots;
        const assignments = assignmentsData.status === 'success' ? (assignmentsData.assignments || []) : [];
        const assignmentMap = {};
        assignments.forEach(a => {
            assignmentMap[a.slot_id] = a;
        });
        
        const container = document.getElementById('unified-bulk-slots-container');
        const tbody = document.getElementById('unified-bulk-slots-body');
        
        if (slots.length === 0) {
            tbody.innerHTML = '<tr><td colspan="5" class="px-3 py-4 text-center text-gray-500">No slots found</td></tr>';
            container.classList.remove('hidden');
            return;
        }
        
        // Load eligible employees for all slots in parallel (OPTIMIZED)
        const slotIds = slots.map(s => s.slot_id);
        const eligiblePromises = slotIds.map(slotId => 
            authenticatedFetch(`/api/user-management/employees/eligible-for-slot?slot_id=${slotId}`)
                .then(res => res.json())
                .then(data => ({ slotId, data }))
                .catch(error => ({ slotId, error }))
        );
        
        Swal.fire({
            title: 'Loading employees...',
            text: `Loading eligible employees for ${slots.length} slots...`,
            allowOutsideClick: false,
            didOpen: () => Swal.showLoading()
        });
        
        const eligibleResults = await Promise.all(eligiblePromises);
        const eligibleMap = {};
        eligibleResults.forEach(result => {
            if (!result.error && result.data.status === 'success') {
                eligibleMap[result.slotId] = result.data.eligible_employees || [];
            } else {
                eligibleMap[result.slotId] = [];
            }
        });
        
        Swal.close();
        
        // Build table rows
        const slotRows = slots.map(slot => {
            const assignment = assignmentMap[slot.slot_id];
            const location = slot.depo_name || slot.branch_name || slot.region_name || 'ALL';
            const currentAssignment = assignment ? `${assignment.employee_name} (${assignment.nik})` : '<span class="text-orange-600">VACANT</span>';
            const employees = eligibleMap[slot.slot_id] || [];
            
            const employeeOptions = '<option value="">-- No Employee --</option>' +
                employees.map(emp => {
                    const selected = assignment && emp.nik === assignment.nik ? 'selected' : '';
                    const assignedBadge = emp.is_assigned && (!assignment || emp.nik !== assignment.nik) ? ' ⚠️' : '';
                    return `<option value="${emp.nik}" ${selected} data-assigned="${emp.is_assigned ? 'true' : 'false'}" data-assigned-slot="${emp.assigned_slot_id || ''}">${emp.full_name} (${emp.nik})${assignedBadge}</option>`;
                }).join('');
            
            return `
                <tr class="border-b hover:bg-gray-50">
                    <td class="px-3 py-2 font-medium">${slot.slot_id}</td>
                    <td class="px-3 py-2">${slot.job_title || '-'}</td>
                    <td class="px-3 py-2">${location}</td>
                    <td class="px-3 py-2">${currentAssignment}</td>
                    <td class="px-3 py-2">
                        <select class="unified-bulk-assign-employee w-full px-2 py-1 border border-gray-300 rounded text-xs" data-slot-id="${slot.slot_id}">
                            ${employeeOptions}
                        </select>
                    </td>
                </tr>
            `;
        });
        
        tbody.innerHTML = slotRows.join('');
        container.classList.remove('hidden');
    } catch (error) {
        Swal.close();
        Swal.fire('Error', 'Failed to load slots: ' + error.message, 'error');
    }
}

// Process unified bulk assignments is defined after processBulkAssignments (see line ~3603)

// Bulk Create Assignment Modal (kept for backward compatibility, redirects to unified)
async function showBulkCreateAssignmentModal() {
    await showUnifiedAssignmentModal();
    switchUnifiedAssignmentMode('bulk');
}

// Create Assignment Modal (redirects to unified)
async function showCreateAssignmentModal(slotId = null) {
    await showUnifiedAssignmentModal(slotId);
    switchUnifiedAssignmentMode('single');
}

// Bulk Create Assignment Modal
async function showBulkCreateAssignmentModalOld() {
    try {
        // Load filter data
        const [regionsRes, branchesRes, deposRes] = await Promise.all([
            authenticatedFetch('/api/auth/regions'),
            authenticatedFetch('/api/auth/branches'),
            authenticatedFetch('/api/auth/depos')
        ]);
        
        const regionsData = await regionsRes.json();
        const branchesData = await branchesRes.json();
        const deposData = await deposRes.json();
        
        const regions = regionsData.status === 'success' ? (regionsData.regions || []) : [];
        const branches = branchesData.status === 'success' ? (branchesData.branches || []) : [];
        const depos = deposData.status === 'success' ? (deposData.depos || []) : [];
        
        const regionOptions = '<option value="">All Regions</option>' + 
            regions.map(r => `<option value="${r.region_id}">${r.region_name} (${r.region_id})</option>`).join('');
        
        const branchOptions = '<option value="">All Branches</option>' + 
            branches.map(b => `<option value="${b.branch_id}">${b.branch_name} (${b.branch_id})</option>`).join('');
        
        const depoOptions = '<option value="">All Depos</option>' + 
            depos.map(d => `<option value="${d.depo_id}">${d.depo_name} (${d.depo_id})</option>`).join('');
        
        const modalHTML = `
            <div id="modal-bulk-assignment-overlay" class="modal-overlay" onclick="if(event.target===this) closeBulkAssignmentModal()">
                <div class="modal-content" style="max-width: 90vw; max-height: 90vh; overflow-y: auto;">
                    <div class="modal-header">
                        <h3>Bulk Create Assignment</h3>
                        <button class="modal-close" onclick="closeBulkAssignmentModal()" type="button" title="Close">&times;</button>
                    </div>
                    <div class="modal-body">
                        <div class="mb-4">
                            <h4 class="text-sm font-semibold text-gray-700 mb-3">Filter Location</h4>
                            <div class="grid grid-cols-3 gap-3">
                                <div>
                                    <label class="block text-xs font-medium text-gray-700 mb-1">Region</label>
                                    <select id="bulk-assign-region" onchange="handleBulkAssignRegionChange()" class="w-full px-3 py-2 border border-gray-300 rounded-lg text-sm">
                                        ${regionOptions}
                                    </select>
                                </div>
                                <div>
                                    <label class="block text-xs font-medium text-gray-700 mb-1">Branch</label>
                                    <select id="bulk-assign-branch" onchange="handleBulkAssignBranchChange()" disabled class="w-full px-3 py-2 border border-gray-300 rounded-lg text-sm">
                                        <option value="">-- Select Region First --</option>
                                    </select>
                                </div>
                                <div>
                                    <label class="block text-xs font-medium text-gray-700 mb-1">Depo</label>
                                    <select id="bulk-assign-depo" disabled class="w-full px-3 py-2 border border-gray-300 rounded-lg text-sm">
                                        <option value="">-- Select Branch First --</option>
                                    </select>
                                </div>
                            </div>
                            <button onclick="loadBulkAssignmentSlots()" class="mt-3 px-4 py-2 bg-indigo-600 text-white rounded-lg hover:bg-indigo-700 text-sm font-semibold">
                                <i class="fas fa-search mr-2"></i>Load Slots
                            </button>
                        </div>
                        
                        <div id="bulk-assignment-slots-container" class="hidden">
                            <h4 class="text-sm font-semibold text-gray-700 mb-3">Slots to Assign</h4>
                            <div class="overflow-x-auto border border-gray-200 rounded-lg">
                                <table class="w-full text-xs">
                                    <thead class="bg-gray-100">
                                        <tr>
                                            <th class="px-3 py-2 text-left font-semibold text-gray-700">Slot ID</th>
                                            <th class="px-3 py-2 text-left font-semibold text-gray-700">Job Title</th>
                                            <th class="px-3 py-2 text-left font-semibold text-gray-700">Location</th>
                                            <th class="px-3 py-2 text-left font-semibold text-gray-700">Current Assignment</th>
                                            <th class="px-3 py-2 text-left font-semibold text-gray-700">Assign Employee</th>
                                        </tr>
                                    </thead>
                                    <tbody id="bulk-assignment-slots-body">
                                        <!-- Slots will be loaded here -->
                                    </tbody>
                                </table>
                            </div>
                            <div class="mt-4 flex justify-end gap-2">
                                <button onclick="closeBulkAssignmentModal()" class="px-4 py-2 bg-gray-200 text-gray-700 rounded-lg hover:bg-gray-300 text-sm font-semibold">Cancel</button>
                                <button onclick="processBulkAssignments()" class="px-4 py-2 bg-indigo-600 text-white rounded-lg hover:bg-indigo-700 text-sm font-semibold">
                                    <i class="fas fa-save mr-2"></i>Process All Assignments
                                </button>
                            </div>
                        </div>
                    </div>
                </div>
            </div>
        `;
        
        document.body.insertAdjacentHTML('beforeend', modalHTML);
        
        const handleEsc = (e) => {
            if (e.key === 'Escape') {
                closeBulkAssignmentModal();
                document.removeEventListener('keydown', handleEsc);
            }
        };
        document.addEventListener('keydown', handleEsc);
    } catch (error) {
        Swal.fire('Error', 'Failed to load bulk assignment modal: ' + error.message, 'error');
    }
}

// Handle region change in bulk assignment
window.handleBulkAssignRegionChange = async function() {
    const regionId = document.getElementById('bulk-assign-region').value;
    const branchSelect = document.getElementById('bulk-assign-branch');
    const depoSelect = document.getElementById('bulk-assign-depo');
    
    branchSelect.innerHTML = '<option value="">-- Select Region First --</option>';
    branchSelect.disabled = true;
    depoSelect.innerHTML = '<option value="">-- Select Branch First --</option>';
    depoSelect.disabled = true;
    
    if (!regionId) {
        branchSelect.innerHTML = '<option value="">All Branches</option>';
        depoSelect.innerHTML = '<option value="">All Depos</option>';
        return;
    }
    
    try {
        const branchesRes = await authenticatedFetch(`/api/auth/branches?region_id=${regionId}`);
        const branchesData = await branchesRes.json();
        const branches = branchesData.branches || [];
        
        branchSelect.innerHTML = '<option value="">All Branches</option>' +
            branches.map(b => `<option value="${b.branch_id}">${b.branch_name} (${b.branch_id})</option>`).join('');
        branchSelect.disabled = false;
    } catch (error) {
        branchSelect.innerHTML = '<option value="">Error loading branches</option>';
        console.error('Failed to load branches:', error);
    }
}

// Handle branch change in bulk assignment
window.handleBulkAssignBranchChange = async function() {
    const branchId = document.getElementById('bulk-assign-branch').value;
    const depoSelect = document.getElementById('bulk-assign-depo');
    
    depoSelect.innerHTML = '<option value="">-- Select Branch First --</option>';
    depoSelect.disabled = true;
    
    if (!branchId) {
        depoSelect.innerHTML = '<option value="">All Depos</option>';
        depoSelect.disabled = false;
        return;
    }
    
    try {
        const deposRes = await authenticatedFetch(`/api/auth/depos?branch_id=${branchId}`);
        const deposData = await deposRes.json();
        const depos = deposData.depos || [];
        
        depoSelect.innerHTML = '<option value="">All Depos</option>' +
            depos.map(d => `<option value="${d.depo_id}">${d.depo_name} (${d.depo_id})</option>`).join('');
        depoSelect.disabled = false;
    } catch (error) {
        depoSelect.innerHTML = '<option value="">Error loading depos</option>';
        console.error('Failed to load depos:', error);
    }
}

// Load slots for bulk assignment
window.loadBulkAssignmentSlots = async function() {
    const regionEl = document.getElementById('bulk-assign-region');
    const branchEl = document.getElementById('bulk-assign-branch');
    const depoEl = document.getElementById('bulk-assign-depo');
    
    if (!regionEl || !branchEl || !depoEl) {
        console.warn('[BULK-ASSIGN] Bulk assignment modal elements not found');
        return;
    }
    
    const regionId = regionEl.value;
    const branchId = branchEl.value;
    const depoId = depoEl.value;
    
    const params = new URLSearchParams({
        limit: '1000',
        is_active: 'true'
    });
    
    if (regionId) params.append('region_id', regionId);
    if (branchId) params.append('branch_id', branchId);
    if (depoId) params.append('depo_id', depoId);
    
    try {
        Swal.fire({
            title: 'Loading...',
            text: 'Loading slots...',
            allowOutsideClick: false,
            didOpen: () => Swal.showLoading()
        });
        
        const slotsRes = await authenticatedFetch(`/api/user-management/slots?${params}`);
        const slotsData = await slotsRes.json();
        
        Swal.close();
        
        if (slotsData.status !== 'success' || !slotsData.slots) {
            Swal.fire('Error', 'Failed to load slots', 'error');
            return;
        }
        
        const slots = slotsData.slots;
        const container = document.getElementById('bulk-assignment-slots-container');
        const tbody = document.getElementById('bulk-assignment-slots-body');
        
        if (slots.length === 0) {
            tbody.innerHTML = '<tr><td colspan="5" class="px-3 py-4 text-center text-gray-500">No slots found for selected filters</td></tr>';
            container.classList.remove('hidden');
            return;
        }
        
        // Load assignments for these slots
        const slotIds = slots.map(s => s.slot_id);
        const assignmentsRes = await authenticatedFetch(`/api/user-management/assignments?limit=1000`);
        const assignmentsData = await assignmentsRes.json();
        const assignments = assignmentsData.status === 'success' ? (assignmentsData.assignments || []) : [];
        const assignmentMap = {};
        assignments.forEach(a => {
            if (slotIds.includes(a.slot_id)) {
                assignmentMap[a.slot_id] = a;
            }
        });
        
        // Load eligible employees for all slots in parallel (OPTIMIZED - was sequential before)
        Swal.fire({
            title: 'Loading employees...',
            text: `Loading eligible employees for ${slots.length} slots...`,
            allowOutsideClick: false,
            didOpen: () => Swal.showLoading()
        });
        
        const eligiblePromises = slotIds.map(slotId => 
            authenticatedFetch(`/api/user-management/employees/eligible-for-slot?slot_id=${slotId}`)
                .then(res => res.json())
                .then(data => ({ slotId, data }))
                .catch(error => ({ slotId, error }))
        );
        
        const eligibleResults = await Promise.all(eligiblePromises);
        const eligibleMap = {};
        eligibleResults.forEach(result => {
            if (!result.error && result.data.status === 'success') {
                eligibleMap[result.slotId] = result.data.eligible_employees || [];
            } else {
                eligibleMap[result.slotId] = [];
            }
        });
        
        Swal.close();
        
        // Build table rows
        const slotRows = slots.map(slot => {
            const assignment = assignmentMap[slot.slot_id];
            const location = slot.depo_name || slot.branch_name || slot.region_name || 'ALL';
            const currentAssignment = assignment ? `${assignment.employee_name} (${assignment.nik})` : '<span class="text-orange-600">VACANT</span>';
            const employees = eligibleMap[slot.slot_id] || [];
            
            const employeeOptions = '<option value="">-- No Employee --</option>' +
                employees.map(emp => {
                    const selected = assignment && emp.nik === assignment.nik ? 'selected' : '';
                    const assignedBadge = emp.is_assigned && (!assignment || emp.nik !== assignment.nik) ? ' ⚠️' : '';
                    return `<option value="${emp.nik}" ${selected} data-assigned="${emp.is_assigned ? 'true' : 'false'}" data-assigned-slot="${emp.assigned_slot_id || ''}">${emp.full_name} (${emp.nik})${assignedBadge}</option>`;
                }).join('');
            
            return `
                <tr class="border-b hover:bg-gray-50">
                    <td class="px-3 py-2 font-medium">${slot.slot_id}</td>
                    <td class="px-3 py-2">${slot.job_title || '-'}</td>
                    <td class="px-3 py-2">${location}</td>
                    <td class="px-3 py-2">${currentAssignment}</td>
                    <td class="px-3 py-2">
                        <select class="bulk-assign-employee w-full px-2 py-1 border border-gray-300 rounded text-xs" data-slot-id="${slot.slot_id}">
                            ${employeeOptions}
                        </select>
                    </td>
                </tr>
            `;
        });
        
        tbody.innerHTML = slotRows.join('');
        
        container.classList.remove('hidden');
    } catch (error) {
        Swal.close();
        Swal.fire('Error', 'Failed to load slots: ' + error.message, 'error');
    }
}

// Process bulk assignments
window.processBulkAssignments = async function() {
    // Support both old and new class names
    const selects = document.querySelectorAll('.bulk-assign-employee, .unified-bulk-assign-employee');
    const assignments = [];
    const reassignments = [];
    
    console.log(`[BULK-ASSIGN] Found ${selects.length} employee select dropdowns`);
    
    // Collect all assignments
    selects.forEach((select, index) => {
        const slotId = select.dataset.slotId;
        const nik = select.value;
        
        console.log(`[BULK-ASSIGN] Select ${index}: slotId=${slotId}, nik=${nik || '(empty)'}`);
        
        if (nik && nik.trim() !== '') {
            const option = select.querySelector(`option[value="${nik}"]`);
            const isAlreadyAssigned = option?.dataset.assigned === 'true';
            const assignedSlotId = option?.dataset.assignedSlot || '';
            
            if (isAlreadyAssigned && assignedSlotId && assignedSlotId !== slotId) {
                reassignments.push({ slotId, nik, oldSlotId: assignedSlotId });
                console.log(`[BULK-ASSIGN] Reassignment: ${nik} from ${assignedSlotId} to ${slotId}`);
            } else {
                assignments.push({ slotId, nik });
                console.log(`[BULK-ASSIGN] New assignment: ${nik} to ${slotId}`);
            }
        }
    });
    
    console.log(`[BULK-ASSIGN] Total assignments: ${assignments.length}, reassignments: ${reassignments.length}`);
    
    if (assignments.length === 0 && reassignments.length === 0) {
        Swal.fire({
            icon: 'info',
            title: 'No Assignments Selected',
            text: 'Please select at least one employee from the dropdowns to create assignments.',
            confirmButtonText: 'OK'
        });
        return;
    }
    
    // Show warning if there are reassignments
    if (reassignments.length > 0) {
        const confirm = await Swal.fire({
            title: '⚠️ Reassignment Warning',
            html: `
                <div class="text-left">
                    <p class="text-sm text-gray-700 mb-3">
                        ${reassignments.length} employee(s) will be reassigned, making their previous slots VACANT.
                    </p>
                    <p class="text-sm text-orange-600">
                        Do you want to continue?
                    </p>
                </div>
            `,
            icon: 'warning',
            showCancelButton: true,
            confirmButtonText: 'Yes, Process All',
            cancelButtonText: 'Cancel',
            confirmButtonColor: '#f59e0b'
        });
        
        if (!confirm.isConfirmed) return;
    }
    
    try {
        Swal.fire({
            title: 'Processing...',
            text: `Processing ${assignments.length + reassignments.length} assignments...`,
            allowOutsideClick: false,
            didOpen: () => Swal.showLoading()
        });
        
        let successCount = 0;
        let errorCount = 0;
        const errors = [];
        
        // Process reassignments first (delete old, then create new)
        for (const reassign of reassignments) {
            try {
                // Delete old assignment
                const deleteRes = await authenticatedFetch(`/api/user-management/assignments/${reassign.nik}`, {
                    method: 'DELETE'
                });
                
                if (!deleteRes.ok) {
                    const deleteData = await deleteRes.json();
                    throw new Error(`Failed to delete old assignment: ${deleteData.message || deleteRes.statusText}`);
                }
                
                // Wait a bit to ensure delete is processed
                await new Promise(resolve => setTimeout(resolve, 100));
                
                // Create new assignment with explicit is_active
                const response = await authenticatedFetch('/api/user-management/assignments', {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json' },
                    body: JSON.stringify({
                        nik: reassign.nik,
                        slot_id: reassign.slotId,
                        is_active: true
                    })
                });
                
                if (!response.ok) {
                    const errorData = await response.json();
                    throw new Error(errorData.detail || errorData.message || `HTTP ${response.status}`);
                }
                
                const result = await response.json();
                if (result.status === 'success') {
                    successCount++;
                } else {
                    errorCount++;
                    errors.push(`${reassign.slotId} (${reassign.nik}): ${result.message || 'Failed'}`);
                }
            } catch (error) {
                errorCount++;
                const errorMsg = error.message || error.toString();
                errors.push(`${reassign.slotId} (${reassign.nik}): ${errorMsg}`);
                console.error(`[BULK-ASSIGN] Error processing reassignment ${reassign.slotId} -> ${reassign.nik}:`, error);
            }
        }
        
        // Process new assignments
        for (const assign of assignments) {
            try {
                console.log(`[BULK-ASSIGN] Processing assignment: ${assign.nik} -> ${assign.slotId}`);
                
                // Check if employee already assigned to this slot
                const checkRes = await authenticatedFetch(`/api/user-management/assignments?nik=${assign.nik}&slot_id=${assign.slotId}&limit=1`);
                const checkData = await checkRes.json();
                
                if (checkData.status === 'success' && checkData.assignments && checkData.assignments.length > 0) {
                    const existingAssign = checkData.assignments[0];
                    if (existingAssign.is_active) {
                        // Already assigned and active, skip but count as success (idempotent)
                        console.log(`[BULK-ASSIGN] Already assigned: ${assign.nik} -> ${assign.slotId}, skipping`);
                        successCount++;
                        continue;
                    }
                    // If inactive, we'll create a new one (or update)
                }
                
                // Check if employee assigned to another slot
                const empAssignRes = await authenticatedFetch(`/api/user-management/assignments?nik=${assign.nik}&limit=1`);
                const empAssignData = await empAssignRes.json();
                
                if (empAssignData.status === 'success' && empAssignData.assignments && empAssignData.assignments.length > 0) {
                    const oldAssign = empAssignData.assignments[0];
                    // Only delete if assigned to different slot
                    if (oldAssign.slot_id !== assign.slotId) {
                        const deleteRes = await authenticatedFetch(`/api/user-management/assignments/${assign.nik}`, {
                            method: 'DELETE'
                        });
                        if (!deleteRes.ok) {
                            const deleteData = await deleteRes.json();
                            throw new Error(`Failed to delete old assignment: ${deleteData.message || deleteRes.statusText}`);
                        }
                    }
                }
                
                // Create new assignment with explicit is_active
                const response = await authenticatedFetch('/api/user-management/assignments', {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json' },
                    body: JSON.stringify({
                        nik: assign.nik,
                        slot_id: assign.slotId,
                        is_active: true
                    })
                });
                
                if (!response.ok) {
                    const errorData = await response.json();
                    throw new Error(errorData.detail || errorData.message || `HTTP ${response.status}`);
                }
                
                const result = await response.json();
                if (result.status === 'success') {
                    successCount++;
                } else {
                    errorCount++;
                    errors.push(`${assign.slotId} (${assign.nik}): ${result.message || 'Failed'}`);
                }
            } catch (error) {
                errorCount++;
                const errorMsg = error.message || error.toString();
                errors.push(`${assign.slotId} (${assign.nik}): ${errorMsg}`);
                console.error(`[BULK-ASSIGN] Error processing assignment ${assign.slotId} -> ${assign.nik}:`, error);
            }
        }
        
        Swal.close();
        
        let message = `Successfully processed ${successCount} assignment(s).`;
        if (errorCount > 0) {
            message += `\n${errorCount} error(s) occurred.`;
            if (errors.length > 0) {
                message += `\n\nErrors:\n${errors.slice(0, 5).join('\n')}`;
                if (errors.length > 5) {
                    message += `\n... and ${errors.length - 5} more`;
                }
            }
        }
        
        await Swal.fire({
            icon: errorCount > 0 ? 'warning' : 'success',
            title: errorCount > 0 ? 'Completed with Errors' : 'Success',
            text: message,
            confirmButtonText: 'OK'
        });
        
        // Clear all employee selections in bulk assignment modal to prevent duplicate processing
        // Support both old and new class names
        const employeeSelects = document.querySelectorAll('.bulk-assign-employee, .unified-bulk-assign-employee');
        employeeSelects.forEach(select => {
            if (select) {
                select.value = '';
            }
        });
        
        // Reload slots to show updated assignment status
        
        // Also reload slots to update assignment status in slots table
        await loadSlots(1, getSlotFilters());
        
        // Reload slots in modal (this will refresh the employee dropdowns)
        // Check which modal is active (unified or old bulk assignment)
        const unifiedRegion = document.getElementById('unified-bulk-region');
        const bulkAssignRegion = document.getElementById('bulk-assign-region');
        
        if (unifiedRegion) {
            // Unified modal is active
            await loadUnifiedBulkSlots();
        } else if (bulkAssignRegion) {
            // Old bulk assignment modal is active
            await loadBulkAssignmentSlots();
        }
    } catch (error) {
        Swal.close();
        Swal.fire('Error', 'Failed to process assignments: ' + error.message, 'error');
    }
}

// Process unified bulk assignments (wrapper that calls processBulkAssignments)
window.processUnifiedBulkAssignments = async function() {
    // Ensure processBulkAssignments is available
    if (typeof window.processBulkAssignments !== 'function') {
        Swal.fire('Error', 'Assignment processing function not available. Please refresh the page.', 'error');
        return;
    }
    // Call processBulkAssignments which supports both .bulk-assign-employee and .unified-bulk-assign-employee
    return await window.processBulkAssignments();
};

// Close bulk assignment modal
window.closeBulkAssignmentModal = function() {
    const overlay = document.getElementById('modal-bulk-assignment-overlay');
    if (overlay) overlay.remove();
}

// Bulk Add Position History Modal
async function showBulkAddPositionHistoryModal() {
    try {
        // Load filter data and job titles
        const [regionsRes, branchesRes, deposRes, jobTitlesRes] = await Promise.all([
            authenticatedFetch('/api/auth/regions'),
            authenticatedFetch('/api/auth/branches'),
            authenticatedFetch('/api/auth/depos'),
            authenticatedFetch('/api/user-management/job-titles')
        ]);
        
        const regionsData = await regionsRes.json();
        const branchesData = await branchesRes.json();
        const deposData = await deposRes.json();
        const jobTitlesData = await jobTitlesRes.json();
        
        const regions = regionsData.status === 'success' ? (regionsData.regions || []) : [];
        const branches = branchesData.status === 'success' ? (branchesData.branches || []) : [];
        const depos = deposData.status === 'success' ? (deposData.depos || []) : [];
        const jobTitles = jobTitlesData.status === 'success' ? (jobTitlesData.job_titles || []) : [];
        
        const regionOptions = '<option value="">All Regions</option>' + 
            regions.map(r => `<option value="${r.region_id}">${r.region_name} (${r.region_id})</option>`).join('');
        
        const branchOptions = '<option value="">All Branches</option>' + 
            branches.map(b => `<option value="${b.branch_id}">${b.branch_name} (${b.branch_id})</option>`).join('');
        
        const depoOptions = '<option value="">All Depos</option>' + 
            depos.map(d => `<option value="${d.depo_id}">${d.depo_name} (${d.depo_id})</option>`).join('');
        
        const jobTitleOptions = '<option value="">-- Select Job Title --</option>' +
            jobTitles.map(jt => `<option value="${jt.code}">${jt.name} (${jt.code})</option>`).join('');
        
        // Get today's date in YYYY-MM-DD format
        const today = new Date().toISOString().split('T')[0];
        
        const modalHTML = `
            <div id="modal-bulk-position-overlay" class="modal-overlay" onclick="if(event.target===this) closeBulkPositionModal()">
                <div class="modal-content" style="max-width: 90vw; max-height: 90vh; overflow-y: auto;">
                    <div class="modal-header">
                        <h3>Bulk Add Position History</h3>
                        <button class="modal-close" onclick="closeBulkPositionModal()" type="button" title="Close">&times;</button>
                    </div>
                    <div class="modal-body">
                        <div class="mb-4">
                            <h4 class="text-sm font-semibold text-gray-700 mb-3">Filter Location & Job Title</h4>
                            <div class="grid grid-cols-4 gap-3 mb-3">
                                <div>
                                    <label class="block text-xs font-medium text-gray-700 mb-1">Region</label>
                                    <select id="bulk-position-region" onchange="handleBulkPositionRegionChange()" class="w-full px-3 py-2 border border-gray-300 rounded-lg text-sm">
                                        ${regionOptions}
                                    </select>
                                </div>
                                <div>
                                    <label class="block text-xs font-medium text-gray-700 mb-1">Branch</label>
                                    <select id="bulk-position-branch" onchange="handleBulkPositionBranchChange()" disabled class="w-full px-3 py-2 border border-gray-300 rounded-lg text-sm">
                                        <option value="">-- Select Region First --</option>
                                    </select>
                                </div>
                                <div>
                                    <label class="block text-xs font-medium text-gray-700 mb-1">Depo</label>
                                    <select id="bulk-position-depo" disabled class="w-full px-3 py-2 border border-gray-300 rounded-lg text-sm">
                                        <option value="">-- Select Branch First --</option>
                                    </select>
                                </div>
                                <div>
                                    <label class="block text-xs font-medium text-gray-700 mb-1">Job Title <span class="text-red-500">*</span></label>
                                    <select id="bulk-position-job-title" class="w-full px-3 py-2 border border-gray-300 rounded-lg text-sm" required>
                                        ${jobTitleOptions}
                                    </select>
                                </div>
                            </div>
                            <div class="grid grid-cols-2 gap-3 mb-3">
                                <div>
                                    <label class="block text-xs font-medium text-gray-700 mb-1">Effective Date <span class="text-red-500">*</span></label>
                                    <input type="date" id="bulk-position-effective-date" value="${today}" class="w-full px-3 py-2 border border-gray-300 rounded-lg text-sm" required>
                                </div>
                                <div>
                                    <label class="block text-xs font-medium text-gray-700 mb-1">Notes</label>
                                    <input type="text" id="bulk-position-notes" placeholder="Optional notes" class="w-full px-3 py-2 border border-gray-300 rounded-lg text-sm">
                                </div>
                            </div>
                            <button onclick="loadBulkPositionEmployees()" class="px-4 py-2 bg-indigo-600 text-white rounded-lg hover:bg-indigo-700 text-sm font-semibold">
                                <i class="fas fa-search mr-2"></i>Load Employees
                            </button>
                        </div>
                        
                        <div id="bulk-position-employees-container" class="hidden">
                            <div class="grid grid-cols-2 gap-4">
                                <!-- Available Employees -->
                                <div>
                                    <div class="mb-3 flex items-center justify-between">
                                        <h4 class="text-sm font-semibold text-gray-700">Available Employees</h4>
                                        <span id="bulk-position-available-count" class="text-xs text-gray-500">0 employees</span>
                                    </div>
                                    <div class="mb-3 space-y-2">
                                        <input type="text" id="bulk-position-search" placeholder="Search by NIK or name..." 
                                            onkeyup="filterBulkPositionEmployees()"
                                            class="w-full px-3 py-2 border border-gray-300 rounded-lg text-sm">
                                        <div class="grid grid-cols-2 gap-2">
                                            <select id="bulk-position-filter-position" onchange="filterBulkPositionEmployees()" 
                                                class="w-full px-3 py-2 border border-gray-300 rounded-lg text-sm">
                                                <option value="">All Positions</option>
                                                <option value="has_position">Has Active Position</option>
                                                <option value="no_position">No Active Position</option>
                                            </select>
                                            <select id="bulk-position-filter-assignment" onchange="filterBulkPositionEmployees()" 
                                                class="w-full px-3 py-2 border border-gray-300 rounded-lg text-sm">
                                                <option value="">All Assignments</option>
                                                <option value="assigned">Assigned</option>
                                                <option value="vacant">Not Assigned</option>
                                            </select>
                                        </div>
                                    </div>
                                    <div class="overflow-x-auto border border-gray-200 rounded-lg max-h-96 overflow-y-auto">
                                        <table class="w-full text-xs">
                                            <thead class="bg-gray-100 sticky top-0">
                                                <tr>
                                                    <th class="px-3 py-2 text-left font-semibold text-gray-700">NIK</th>
                                                    <th class="px-3 py-2 text-left font-semibold text-gray-700">Employee Name</th>
                                                    <th class="px-3 py-2 text-left font-semibold text-gray-700">Current Position</th>
                                                    <th class="px-3 py-2 text-left font-semibold text-gray-700">Action</th>
                                                </tr>
                                            </thead>
                                            <tbody id="bulk-position-employees-body">
                                                <!-- Employees will be loaded here -->
                                            </tbody>
                                        </table>
                                    </div>
                                </div>
                                
                                <!-- Selected Candidates -->
                                <div>
                                    <div class="mb-3 flex items-center justify-between">
                                        <h4 class="text-sm font-semibold text-gray-700">Selected Candidates</h4>
                                        <span id="bulk-position-candidates-count" class="text-xs text-indigo-600 font-semibold">0 selected</span>
                                    </div>
                                    <div class="overflow-x-auto border border-indigo-200 rounded-lg bg-indigo-50 max-h-96 overflow-y-auto">
                                        <table class="w-full text-xs">
                                            <thead class="bg-indigo-100 sticky top-0">
                                                <tr>
                                                    <th class="px-3 py-2 text-left font-semibold text-gray-700">NIK</th>
                                                    <th class="px-3 py-2 text-left font-semibold text-gray-700">Employee Name</th>
                                                    <th class="px-3 py-2 text-left font-semibold text-gray-700">Location</th>
                                                    <th class="px-3 py-2 text-left font-semibold text-gray-700">Action</th>
                                                </tr>
                                            </thead>
                                            <tbody id="bulk-position-candidates-body">
                                                <tr>
                                                    <td colspan="4" class="px-3 py-4 text-center text-gray-400 text-xs">No candidates selected</td>
                                                </tr>
                                            </tbody>
                                        </table>
                                    </div>
                                </div>
                            </div>
                            <div class="mt-4 flex justify-end gap-2">
                                <button onclick="closeBulkPositionModal()" class="px-4 py-2 bg-gray-200 text-gray-700 rounded-lg hover:bg-gray-300 text-sm font-semibold">Cancel</button>
                                <button onclick="processBulkPositions()" class="px-4 py-2 bg-indigo-600 text-white rounded-lg hover:bg-indigo-700 text-sm font-semibold">
                                    <i class="fas fa-save mr-2"></i>Process Selected Candidates (<span id="bulk-position-process-count">0</span>)
                                </button>
                            </div>
                        </div>
                    </div>
                </div>
            </div>
        `;
        
        document.body.insertAdjacentHTML('beforeend', modalHTML);
        
        // Initialize candidates list and render empty candidates table
        window.bulkPositionCandidates = [];
        window.bulkPositionEmployeesData = [];
        
        // Render empty candidates table
        if (typeof renderBulkPositionCandidates === 'function') {
            renderBulkPositionCandidates();
        }
        if (typeof updateBulkPositionCounts === 'function') {
            updateBulkPositionCounts();
        }
        
        const handleEsc = (e) => {
            if (e.key === 'Escape') {
                closeBulkPositionModal();
                document.removeEventListener('keydown', handleEsc);
            }
        };
        document.addEventListener('keydown', handleEsc);
    } catch (error) {
        Swal.fire('Error', 'Failed to load bulk position modal: ' + error.message, 'error');
    }
}

// Handle region change in bulk position
window.handleBulkPositionRegionChange = async function() {
    const regionId = document.getElementById('bulk-position-region').value;
    const branchSelect = document.getElementById('bulk-position-branch');
    const depoSelect = document.getElementById('bulk-position-depo');
    
    branchSelect.innerHTML = '<option value="">-- Select Region First --</option>';
    branchSelect.disabled = true;
    depoSelect.innerHTML = '<option value="">-- Select Branch First --</option>';
    depoSelect.disabled = true;
    
    if (!regionId) {
        branchSelect.innerHTML = '<option value="">All Branches</option>';
        depoSelect.innerHTML = '<option value="">All Depos</option>';
        return;
    }
    
    try {
        const branchesRes = await authenticatedFetch(`/api/auth/branches?region_id=${regionId}`);
        const branchesData = await branchesRes.json();
        const branches = branchesData.branches || [];
        
        branchSelect.innerHTML = '<option value="">All Branches</option>' +
            branches.map(b => `<option value="${b.branch_id}">${b.branch_name} (${b.branch_id})</option>`).join('');
        branchSelect.disabled = false;
    } catch (error) {
        branchSelect.innerHTML = '<option value="">Error loading branches</option>';
        console.error('Failed to load branches:', error);
    }
}

// Handle branch change in bulk position
window.handleBulkPositionBranchChange = async function() {
    const branchId = document.getElementById('bulk-position-branch').value;
    const depoSelect = document.getElementById('bulk-position-depo');
    
    depoSelect.innerHTML = '<option value="">-- Select Branch First --</option>';
    depoSelect.disabled = true;
    
    if (!branchId) {
        depoSelect.innerHTML = '<option value="">All Depos</option>';
        depoSelect.disabled = false;
        return;
    }
    
    try {
        const deposRes = await authenticatedFetch(`/api/auth/depos?branch_id=${branchId}`);
        const deposData = await deposRes.json();
        const depos = deposData.depos || [];
        
        depoSelect.innerHTML = '<option value="">All Depos</option>' +
            depos.map(d => `<option value="${d.depo_id}">${d.depo_name} (${d.depo_id})</option>`).join('');
        depoSelect.disabled = false;
    } catch (error) {
        depoSelect.innerHTML = '<option value="">Error loading depos</option>';
        console.error('Failed to load depos:', error);
    }
}

// Load employees for bulk position
window.loadBulkPositionEmployees = async function() {
    const regionId = document.getElementById('bulk-position-region').value;
    const branchId = document.getElementById('bulk-position-branch').value;
    const depoId = document.getElementById('bulk-position-depo').value;
    const jobTitleCode = document.getElementById('bulk-position-job-title').value;
    
    if (!jobTitleCode) {
        Swal.fire('Validation Error', 'Job Title is required', 'error');
        return;
    }
    
    const params = new URLSearchParams({
        limit: '1000'
    });
    
    if (regionId) params.append('region_id', regionId);
    if (branchId) params.append('branch_id', branchId);
    if (depoId) params.append('depo_id', depoId);
    
    try {
        Swal.fire({
            title: 'Loading...',
            text: 'Loading employees...',
            allowOutsideClick: false,
            didOpen: () => Swal.showLoading()
        });
        
        // Load employees
        const employeesRes = await authenticatedFetch(`/api/user-management/employees?${params}`);
        const employeesData = await employeesRes.json();
        
        Swal.close();
        
        if (employeesData.status !== 'success' || !employeesData.employees) {
            Swal.fire('Error', 'Failed to load employees', 'error');
            return;
        }
        
        const employees = employeesData.employees;
        const container = document.getElementById('bulk-position-employees-container');
        const tbody = document.getElementById('bulk-position-employees-body');
        
        if (employees.length === 0) {
            tbody.innerHTML = '<tr><td colspan="5" class="px-3 py-4 text-center text-gray-500">No employees found for selected filters</td></tr>';
            container.classList.remove('hidden');
            return;
        }
        
        // Reload location data for display
        const [regionsRes2, branchesRes2, deposRes2] = await Promise.all([
            authenticatedFetch('/api/auth/regions'),
            authenticatedFetch('/api/auth/branches'),
            authenticatedFetch('/api/auth/depos')
        ]);
        
        const regionsData2 = await regionsRes2.json();
        const branchesData2 = await branchesRes2.json();
        const deposData2 = await deposRes2.json();
        
        const regions2 = regionsData2.status === 'success' ? (regionsData2.regions || []) : [];
        const branches2 = branchesData2.status === 'success' ? (branchesData2.branches || []) : [];
        const depos2 = deposData2.status === 'success' ? (deposData2.depos || []) : [];
        
        // Load current positions for these employees
        const niks = employees.map(e => e.nik);
        const [positionsRes, assignmentsRes] = await Promise.all([
            authenticatedFetch(`/api/user-management/position-history?limit=1000`),
            authenticatedFetch('/api/user-management/assignments?limit=1000&is_active=true')
        ]);
        
        const positionsData = await positionsRes.json();
        const assignmentsData = await assignmentsRes.json();
        
        const positions = positionsData.status === 'success' ? (positionsData.positions || []) : [];
        const activePositionsMap = {};
        positions.forEach(p => {
            if (p.is_active && niks.includes(p.employee_nik)) {
                activePositionsMap[p.employee_nik] = p;
            }
        });
        
        // Map assignments
        const assignments = assignmentsData.status === 'success' ? (assignmentsData.assignments || []) : [];
        const assignmentMap = {};
        assignments.forEach(a => {
            assignmentMap[a.nik] = a;
        });
        
        // Get location display
        let locationDisplay = 'ALL';
        if (depoId) {
            const depo = depos2.find(d => d.depo_id === depoId);
            locationDisplay = depo ? `${depo.depo_name} (${depoId})` : depoId;
        } else if (branchId) {
            const branch = branches2.find(b => b.branch_id === branchId);
            locationDisplay = branch ? `${branch.branch_name} (${branchId})` : branchId;
        } else if (regionId) {
            const region = regions2.find(r => r.region_id === regionId);
            locationDisplay = region ? `${region.region_name} (${regionId})` : regionId;
        }
        
        // Store employees data globally for filtering
        window.bulkPositionEmployeesData = employees.map(emp => {
            const currentPos = activePositionsMap[emp.nik];
            const assignment = assignmentMap[emp.nik];
            return {
                nik: emp.nik,
                full_name: emp.full_name,
                currentPos: currentPos,
                currentPosDisplay: currentPos 
                    ? `${currentPos.job_title_name || currentPos.job_title_code} - ${currentPos.location_display || 'N/A'}`
                    : '<span class="text-gray-400">No active position</span>',
                hasPosition: !!currentPos,
                isAssigned: !!assignment,
                assignmentSlotId: assignment ? assignment.slot_id : null,
                regionId: regionId || '',
                branchId: branchId || '',
                depoId: depoId || '',
                locationDisplay: locationDisplay
            };
        });
        
        // Initialize candidates list
        window.bulkPositionCandidates = [];
        
        // Render employees table
        renderBulkPositionEmployees();
        updateBulkPositionCounts();
        
        container.classList.remove('hidden');
    } catch (error) {
        Swal.close();
        Swal.fire('Error', 'Failed to load employees: ' + error.message, 'error');
    }
}

// Render employees table for bulk position
window.renderBulkPositionEmployees = function() {
    const tbody = document.getElementById('bulk-position-employees-body');
    if (!tbody || !window.bulkPositionEmployeesData) return;
    
    const searchTerm = document.getElementById('bulk-position-search')?.value.toLowerCase() || '';
    const positionFilter = document.getElementById('bulk-position-filter-position')?.value || '';
    const assignmentFilter = document.getElementById('bulk-position-filter-assignment')?.value || '';
    
    // Filter employees by search term and filters
    const filteredEmployees = window.bulkPositionEmployeesData.filter(emp => {
        // Search filter
        if (searchTerm) {
            if (!emp.nik.toLowerCase().includes(searchTerm) && 
                !emp.full_name.toLowerCase().includes(searchTerm)) {
                return false;
            }
        }
        
        // Position filter
        if (positionFilter === 'has_position' && !emp.hasPosition) {
            return false;
        }
        if (positionFilter === 'no_position' && emp.hasPosition) {
            return false;
        }
        
        // Assignment filter
        if (assignmentFilter === 'assigned' && !emp.isAssigned) {
            return false;
        }
        if (assignmentFilter === 'vacant' && emp.isAssigned) {
            return false;
        }
        
        return true;
    });
    
    if (filteredEmployees.length === 0) {
        tbody.innerHTML = '<tr><td colspan="4" class="px-3 py-4 text-center text-gray-500 text-xs">No employees found</td></tr>';
        // Update available count
        const availableCountEl = document.getElementById('bulk-position-available-count');
        if (availableCountEl) {
            availableCountEl.textContent = `0 of ${window.bulkPositionEmployeesData.length} employees`;
        }
        updateBulkPositionCounts();
        return;
    }
    
    tbody.innerHTML = filteredEmployees.map(emp => {
        const isInCandidates = window.bulkPositionCandidates.some(c => c.nik === emp.nik);
        const assignmentBadge = emp.isAssigned ? `<span class="text-xs text-orange-600 ml-1">(Assigned to ${emp.assignmentSlotId})</span>` : '';
        
        return `
            <tr class="border-b hover:bg-gray-50 ${isInCandidates ? 'bg-green-50' : ''}" data-nik="${emp.nik}">
                <td class="px-3 py-2 font-medium">${emp.nik}${assignmentBadge}</td>
                <td class="px-3 py-2">${emp.full_name}</td>
                <td class="px-3 py-2">${emp.currentPosDisplay}</td>
                <td class="px-3 py-2">
                    ${isInCandidates 
                        ? '<span class="text-xs text-green-600 font-semibold">✓ Selected</span>'
                        : `<button onclick="addBulkPositionCandidate('${emp.nik}')" class="px-2 py-1 bg-green-500 text-white rounded text-xs hover:bg-green-600 transition-colors" title="Add to candidates">
                            <i class="fas fa-plus"></i>
                           </button>`
                    }
                </td>
            </tr>
        `;
    }).join('');
    
    // Update available count with filtered count
    const availableCountEl = document.getElementById('bulk-position-available-count');
    if (availableCountEl) {
        availableCountEl.textContent = `${filteredEmployees.length} of ${window.bulkPositionEmployeesData.length} employees`;
    }
    
    updateBulkPositionCounts();
}

// Filter employees by search
window.filterBulkPositionEmployees = function() {
    renderBulkPositionEmployees();
}

// Add candidate to bulk position
window.addBulkPositionCandidate = function(nik) {
    const emp = window.bulkPositionEmployeesData.find(e => e.nik === nik);
    if (!emp) return;
    
    // Check if already in candidates
    if (window.bulkPositionCandidates.some(c => c.nik === nik)) {
        return;
    }
    
    // Add to candidates
    window.bulkPositionCandidates.push(emp);
    
    // Re-render both tables
    renderBulkPositionEmployees();
    renderBulkPositionCandidates();
    updateBulkPositionCounts();
}

// Remove candidate from bulk position
window.removeBulkPositionCandidate = function(nik) {
    window.bulkPositionCandidates = window.bulkPositionCandidates.filter(c => c.nik !== nik);
    
    // Re-render both tables
    renderBulkPositionEmployees();
    renderBulkPositionCandidates();
    updateBulkPositionCounts();
}

// Render candidates table
window.renderBulkPositionCandidates = function() {
    const tbody = document.getElementById('bulk-position-candidates-body');
    if (!tbody) return;
    
    if (!window.bulkPositionCandidates || window.bulkPositionCandidates.length === 0) {
        tbody.innerHTML = '<tr><td colspan="4" class="px-3 py-4 text-center text-gray-400 text-xs">No candidates selected</td></tr>';
        return;
    }
    
    tbody.innerHTML = window.bulkPositionCandidates.map(emp => {
        return `
            <tr class="border-b hover:bg-indigo-100" data-nik="${emp.nik}">
                <td class="px-3 py-2 font-medium">${emp.nik}</td>
                <td class="px-3 py-2">${emp.full_name}</td>
                <td class="px-3 py-2">${emp.locationDisplay}</td>
                <td class="px-3 py-2">
                    <button onclick="removeBulkPositionCandidate('${emp.nik}')" class="px-2 py-1 bg-red-500 text-white rounded text-xs hover:bg-red-600 transition-colors" title="Remove from candidates">
                        <i class="fas fa-minus"></i>
                    </button>
                </td>
            </tr>
        `;
    }).join('');
}

// Update counts
window.updateBulkPositionCounts = function() {
    const availableCount = window.bulkPositionEmployeesData ? window.bulkPositionEmployeesData.length : 0;
    const candidatesCount = window.bulkPositionCandidates ? window.bulkPositionCandidates.length : 0;
    
    const candidatesCountEl = document.getElementById('bulk-position-candidates-count');
    const processCountEl = document.getElementById('bulk-position-process-count');
    
    if (candidatesCountEl) candidatesCountEl.textContent = `${candidatesCount} selected`;
    if (processCountEl) processCountEl.textContent = candidatesCount;
}

// Toggle select all for bulk position (kept for backward compatibility)
window.toggleBulkPositionSelectAll = function() {
    const selectAll = document.getElementById('bulk-position-select-all');
    const checkboxes = document.querySelectorAll('.bulk-position-checkbox');
    checkboxes.forEach(cb => cb.checked = selectAll.checked);
}

// Process bulk positions
window.processBulkPositions = async function() {
    const candidates = window.bulkPositionCandidates || [];
    const jobTitleCode = document.getElementById('bulk-position-job-title').value;
    const effectiveDate = document.getElementById('bulk-position-effective-date').value;
    const notes = document.getElementById('bulk-position-notes').value;
    const regionId = document.getElementById('bulk-position-region').value;
    const branchId = document.getElementById('bulk-position-branch').value;
    const depoId = document.getElementById('bulk-position-depo').value;
    
    if (candidates.length === 0) {
        Swal.fire('Info', 'Please add at least one candidate', 'info');
        return;
    }
    
    if (!jobTitleCode || !effectiveDate) {
        Swal.fire('Validation Error', 'Job Title and Effective Date are required', 'error');
        return;
    }
    
    // Get job title requirements
    const jobTitlesRes = await authenticatedFetch('/api/user-management/job-titles');
    const jobTitlesData = await jobTitlesRes.json();
    const jobTitles = jobTitlesData.status === 'success' ? (jobTitlesData.job_titles || []) : [];
    const jobTitle = jobTitles.find(jt => jt.code === jobTitleCode);
    
    if (!jobTitle) {
        Swal.fire('Error', 'Job title not found', 'error');
        return;
    }
    
    // Determine location based on job title requirements
    let finalRegionId = null;
    let finalBranchId = null;
    let finalDepoId = null;
    
    if (jobTitle.req_depo) {
        if (!depoId) {
            Swal.fire('Validation Error', 'Depo ID is required for this job title', 'error');
            return;
        }
        finalDepoId = depoId;
    } else if (jobTitle.req_branch) {
        if (!branchId) {
            Swal.fire('Validation Error', 'Branch ID is required for this job title', 'error');
            return;
        }
        finalBranchId = branchId;
    } else if (jobTitle.req_region) {
        if (!regionId) {
            Swal.fire('Validation Error', 'Region ID is required for this job title', 'error');
            return;
        }
        finalRegionId = regionId;
    }
    
    try {
        Swal.fire({
            title: 'Processing...',
            text: `Processing ${candidates.length} position(s)...`,
            allowOutsideClick: false,
            didOpen: () => Swal.showLoading()
        });
        
        let successCount = 0;
        let errorCount = 0;
        const errors = [];
        
        for (const candidate of candidates) {
            const nik = candidate.nik;
            const empRegionId = candidate.regionId || finalRegionId;
            const empBranchId = candidate.branchId || finalBranchId;
            const empDepoId = candidate.depoId || finalDepoId;
            
            try {
                // Build request body based on job title requirements
                // Only send location fields that are required by the job title
                const requestBody = {
                    employee_nik: nik,
                    job_title_code: jobTitleCode,
                    effective_date: effectiveDate,
                    end_date: null,
                    notes: notes || null
                };
                
                // Add location fields based on job title requirements
                if (jobTitle.req_depo) {
                    requestBody.depo_id = empDepoId || finalDepoId;
                    // Don't send branch_id or region_id for DEPO scope
                } else if (jobTitle.req_branch) {
                    requestBody.branch_id = empBranchId || finalBranchId;
                    // Don't send depo_id or region_id for BRANCH scope
                } else if (jobTitle.req_region) {
                    requestBody.region_id = empRegionId || finalRegionId;
                    // Don't send depo_id or branch_id for REGION scope
                }
                // If scope is 'ALL', don't send any location fields
                
                const response = await authenticatedFetch('/api/user-management/position-history', {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json' },
                    body: JSON.stringify(requestBody)
                });
                
                const result = await response.json();
                if (response.ok && result.status === 'success') {
                    successCount++;
                } else {
                    errorCount++;
                    errors.push(`${nik}: ${result.detail || result.message || 'Failed'}`);
                }
            } catch (error) {
                errorCount++;
                errors.push(`${nik}: ${error.message}`);
            }
        }
        
        Swal.close();
        
        let message = `Successfully processed ${successCount} position(s).`;
        if (errorCount > 0) {
            message += `\n${errorCount} error(s) occurred.`;
            if (errors.length > 0) {
                message += `\n\nErrors:\n${errors.slice(0, 5).join('\n')}`;
                if (errors.length > 5) {
                    message += `\n... and ${errors.length - 5} more`;
                }
            }
        }
        
        await Swal.fire({
            icon: errorCount > 0 ? 'warning' : 'success',
            title: errorCount > 0 ? 'Completed with Errors' : 'Success',
            text: message,
            confirmButtonText: 'OK'
        });
        
        // Clear candidates to prevent duplicate processing
        window.bulkPositionCandidates = [];
        
        // Clear search and filters
        const searchInput = document.getElementById('bulk-position-search');
        const positionFilter = document.getElementById('bulk-position-filter-position');
        const assignmentFilter = document.getElementById('bulk-position-filter-assignment');
        
        if (searchInput) searchInput.value = '';
        if (positionFilter) positionFilter.value = '';
        if (assignmentFilter) assignmentFilter.value = '';
        
        // Re-render tables to show cleared state
        renderBulkPositionCandidates();
        renderBulkPositionEmployees();
        updateBulkPositionCounts();
        
        // Reload data
        window.positionHistoryDataNeedsRefresh = true;
        await loadPositionHistory(1, getPositionHistoryFilters());
        
        // Reload employees in modal (this will also re-render with cleared candidates)
        await loadBulkPositionEmployees();
    } catch (error) {
        Swal.close();
        Swal.fire('Error', 'Failed to process positions: ' + error.message, 'error');
    }
}

// Close bulk position modal
window.closeBulkPositionModal = function() {
    const overlay = document.getElementById('modal-bulk-position-overlay');
    if (overlay) overlay.remove();
}

// Edit and Delete Functions
async function showEditSlotModal(slotId) {
    try {
        const response = await authenticatedFetch(`/api/user-management/slots?search=${slotId}&limit=1`);
        const data = await response.json();
        
        if (data.status !== 'success' || !data.slots || data.slots.length === 0) {
            Swal.fire('Error', 'Slot not found', 'error');
            return;
        }
        
        const slot = data.slots[0];
        
        // Load reference data for dropdowns
        const [jobTitlesRes, regionsRes, branchesRes, deposRes, divSlsRes] = await Promise.all([
            authenticatedFetch('/api/user-management/job-titles'),
            authenticatedFetch('/api/auth/regions'),
            authenticatedFetch('/api/auth/branches'),
            authenticatedFetch('/api/depots'),
            authenticatedFetch('/api/user-management/div-sls')
        ]);
        
        const jobTitlesData = await jobTitlesRes.json();
        const jobTitles = jobTitlesData.job_titles || [];
        
        // Store job titles mapping globally for edit modal
        window.jobTitlesMapEdit = {};
        jobTitles.forEach(jt => {
            window.jobTitlesMapEdit[jt.code] = {
                code: jt.code,
                name: jt.name,
                role_level: jt.role_level,
                req_region: jt.req_region || false,
                req_branch: jt.req_branch || false,
                req_depo: jt.req_depo || false
            };
        });
        
        const regionsData = await regionsRes.json();
        const branchesData = await branchesRes.json();
        const deposData = await deposRes.json();
        const divSlsData = await divSlsRes.json();
        
        const regions = Array.isArray(regionsData) ? regionsData : (regionsData.regions || []);
        const branches = Array.isArray(branchesData) ? branchesData : (branchesData.branches || []);
        const depos = Array.isArray(deposData) ? deposData : [];
        const divSls = divSlsData.div_sls || [];
        
        const jobTitleOptions = jobTitles.map(jt => 
            `<option value="${jt.code}" ${jt.code === slot.job_title ? 'selected' : ''}>${jt.name} (${jt.code})</option>`
        ).join('');
        
        const regionOptions = regions.map(reg => {
            const regionId = reg.region_id || reg.id;
            const regionName = reg.region_name || reg.name;
            return `<option value="${regionId}" ${regionId === slot.region_id ? 'selected' : ''}>${regionName}</option>`;
        }).join('');
        
        // Filter branches by selected region
        const filteredBranches = slot.region_id 
            ? branches.filter(b => b.region_id === slot.region_id)
            : branches;
        const branchOptions = filteredBranches.map(branch => 
            `<option value="${branch.branch_id}" ${branch.branch_id === slot.branch_id ? 'selected' : ''}>${branch.branch_id} - ${branch.branch_name || ''}</option>`
        ).join('');
        
        // Filter depos by selected branch or region
        const filteredDepos = slot.branch_id
            ? depos.filter(d => d.branch_id === slot.branch_id)
            : (slot.region_id 
                ? depos.filter(d => d.region_id === slot.region_id)
                : depos);
        const depoOptions = filteredDepos.map(depo => 
            `<option value="${depo.depo_id}" ${depo.depo_id === slot.depo_id ? 'selected' : ''}>${depo.depo_id} - ${depo.depo_name || ''}</option>`
        ).join('');
        
        // Build div_sls options HTML
        const divSlsOptions = divSls.map(div => 
            `<option value="${div.code}" ${div.code === slot.div_sls ? 'selected' : ''}>${div.name} (${div.code})</option>`
        ).join('');
        
        // Create Native HTML Modal with modern minimalist style
        const modalHTML = `
            <div id="modal-edit-slot-overlay" class="modal-overlay" onclick="if(event.target===this) closeEditSlotModal()">
                <div class="modal-content">
                    <div class="modal-header">
                        <h3>Edit Slot: ${slot.slot_id}</h3>
                        <button class="modal-close" onclick="closeEditSlotModal()" type="button" title="Close">&times;</button>
                    </div>
                    <div class="modal-body">
                        <div class="form-table">
                            <div class="form-table-row">
                                <label class="form-table-label">Job Title <span class="required">*</span></label>
                                <div class="form-table-input">
                                    <select id="edit-job-title" required onchange="handleEditJobTitleChange()">
                                        <option value="">Select Job Title *</option>
                                        ${jobTitleOptions}
                                    </select>
                                    <div class="help-text">Current: ${slot.job_title || '-'}</div>
                                </div>
                            </div>
                            <div class="form-table-row">
                                <label class="form-table-label">Div SLS</label>
                                <div class="form-table-input">
                                    <select id="edit-div-sls">
                                        <option value="">-- Select Division --</option>
                                        ${divSlsOptions}
                                    </select>
                                    <div class="help-text">Current: ${slot.div_sls || '-'}</div>
                                </div>
                            </div>
                            <div class="form-table-row">
                                <label class="form-table-label">Region</label>
                                <div class="form-table-input">
                                    <select id="edit-region-id">
                                        <option value="">Select Region</option>
                                        ${regionOptions}
                                    </select>
                                    <div class="help-text">Current: ${slot.region_name || slot.region_id || '-'}</div>
                                </div>
                            </div>
                            <div class="form-table-row">
                                <label class="form-table-label">Branch</label>
                                <div class="form-table-input">
                                    <select id="edit-branch-id">
                                        <option value="">Select Branch</option>
                                        ${branchOptions}
                                    </select>
                                    <div class="help-text">Current: ${slot.branch_name || slot.branch_id || '-'}</div>
                                </div>
                            </div>
                            <div class="form-table-row">
                                <label class="form-table-label">Depo</label>
                                <div class="form-table-input">
                                    <select id="edit-depo-id">
                                        <option value="">Select Depo</option>
                                        ${depoOptions}
                                    </select>
                                    <div class="help-text">Current: ${slot.depo_name || slot.depo_id || '-'}</div>
                                </div>
                            </div>
                            <div class="form-table-row">
                                <label class="form-table-label">Slot ID</label>
                                <div class="form-table-input">
                                    <input type="text" value="${slot.slot_id}" readonly class="bg-zinc-100">
                                    <div class="help-text">Slot ID cannot be changed</div>
                                </div>
                            </div>
                            <div class="form-table-row">
                                <label class="form-table-label">Assigned to</label>
                                <div class="form-table-input">
                                    ${slot.assigned_employee_name 
                                        ? `<div>
                                            <input type="text" value="${slot.assigned_employee_name} (${slot.assigned_nik})" readonly style="background: #f8fafc; color: #64748b;">
                                            <div style="display: flex; gap: 8px; margin-top: 8px;">
                                                <button type="button" onclick="navigateToAssignment('${slot.slot_id}')" class="btn btn-secondary" style="padding: 6px 12px; font-size: 13px;">
                                                    <i class="fas fa-link mr-1"></i>Manage Assignment
                                                </button>
                                                <button type="button" onclick="makeSlotVacant('${slot.slot_id}', '${slot.assigned_employee_name}', '${slot.assigned_nik}')" class="btn" style="padding: 6px 12px; font-size: 13px; background: #f59e0b; color: white; border: none;">
                                                    <i class="fas fa-user-times mr-1"></i>Make Vacant
                                                </button>
                                            </div>
                                            <div class="help-text">Manage assignment or make slot vacant</div>
                                           </div>`
                                        : `<div>
                                            <div class="help-text" style="margin-bottom: 8px;">No employee assigned</div>
                                            <button type="button" onclick="navigateToAssignment('${slot.slot_id}')" class="btn btn-primary" style="padding: 6px 12px; font-size: 13px;">
                                                <i class="fas fa-plus mr-1"></i>Assign Employee
                                            </button>
                                           </div>`
                                    }
                                </div>
                            </div>
                            <div class="form-table-row">
                                <label class="form-table-label">Status</label>
                                <div class="form-table-input">
                                    <label style="display: flex; align-items: center; gap: 8px; cursor: pointer;">
                                        <input type="checkbox" id="edit-is-active" ${slot.is_active ? 'checked' : ''} style="width: 16px; height: 16px; cursor: pointer;">
                                        <span>Active</span>
                                    </label>
                                    <div class="help-text">Current: ${slot.is_active ? 'Active' : 'Inactive'}${!slot.is_active ? ' - Inactive slots cannot be assigned' : ''}</div>
                                </div>
                            </div>
                        </div>
                    </div>
                    <div class="modal-footer">
                        <button class="btn btn-secondary" onclick="closeEditSlotModal()" type="button">Cancel</button>
                        <button class="btn btn-primary" onclick="updateSlot('${slotId}')" type="button">Update</button>
                    </div>
                </div>
            </div>
        `;
        
        document.body.insertAdjacentHTML('beforeend', modalHTML);
        
        const handleEsc = (e) => {
            if (e.key === 'Escape') {
                closeEditSlotModal();
                document.removeEventListener('keydown', handleEsc);
            }
        };
        document.addEventListener('keydown', handleEsc);
        
        // Setup event listeners after DOM is ready
        setTimeout(() => {
            // Handle region change - update branches and depos
            const regionSelect = document.getElementById('edit-region-id');
            if (regionSelect) {
                regionSelect.addEventListener('change', async function() {
                    const regionId = this.value;
                    const branchSelect = document.getElementById('edit-branch-id');
                    const depoSelect = document.getElementById('edit-depo-id');
                    
                    if (regionId) {
                        const branchesRes = await authenticatedFetch(`/api/auth/branches?region_id=${encodeURIComponent(regionId)}`);
                        const branchesData = await branchesRes.json();
                        const branches = Array.isArray(branchesData) ? branchesData : (branchesData.branches || []);
                        
                        if (branchSelect) {
                            branchSelect.innerHTML = '<option value="">Select Branch</option>';
                            branches.forEach(branch => {
                                const option = document.createElement('option');
                                option.value = branch.branch_id;
                                option.textContent = `${branch.branch_id} - ${branch.branch_name || ''}`;
                                branchSelect.appendChild(option);
                            });
                        }
                    } else {
                        if (branchSelect) branchSelect.innerHTML = '<option value="">Select Branch</option>';
                    }
                    
                    if (depoSelect) depoSelect.innerHTML = '<option value="">Select Depo</option>';
                });
            }
            
            // Handle branch change - update depos
            const branchSelect = document.getElementById('edit-branch-id');
            if (branchSelect) {
                branchSelect.addEventListener('change', async function() {
                    const branchId = this.value;
                    const depoSelect = document.getElementById('edit-depo-id');
                    
                    if (branchId) {
                        const deposRes = await authenticatedFetch(`/api/auth/depos?branch_id=${encodeURIComponent(branchId)}`);
                        const deposData = await deposRes.json();
                        const depos = Array.isArray(deposData) ? deposData : (deposData.depos || []);
                        
                        if (depoSelect) {
                            depoSelect.innerHTML = '<option value="">Select Depo</option>';
                            depos.forEach(depo => {
                                const option = document.createElement('option');
                                option.value = depo.depo_id;
                                option.textContent = `${depo.depo_id} - ${depo.depo_name || ''}`;
                                depoSelect.appendChild(option);
                            });
                        }
                    } else {
                        if (depoSelect) depoSelect.innerHTML = '<option value="">Select Depo</option>';
                    }
                });
            }
            
            // Handle job title change in edit modal
            const jobTitleSelect = document.getElementById('edit-job-title');
            if (jobTitleSelect) {
                jobTitleSelect.addEventListener('change', function() {
                    handleEditJobTitleChange();
                });
                // No initialization needed for role level
            }
            
            const jobTitleSelectFocus = document.getElementById('edit-job-title');
            if (jobTitleSelectFocus) jobTitleSelectFocus.focus();
        }, 100);
    } catch (error) {
        Swal.fire('Error', 'Failed to load slot data: ' + error.message, 'error');
    }
}

function closeEditSlotModal() {
    const overlay = document.getElementById('modal-edit-slot-overlay');
    if (overlay) overlay.remove();
}

// Navigate to assignment - directly open edit/create modal
window.navigateToAssignment = async function(slotId) {
    // Close edit modal first
    closeEditSlotModal();
    
    try {
        // Check if slot has active assignment
        const response = await authenticatedFetch(`/api/user-management/assignments?slot_id=${slotId}&is_active=true&limit=1`);
        const data = await response.json();
        
        if (data.status === 'success' && data.assignments && data.assignments.length > 0) {
            // Assignment exists - open edit modal
            const assignment = data.assignments[0];
            await showEditAssignmentModal(assignment.nik);
        } else {
            // No assignment - open create modal
            await showCreateAssignmentModal(slotId);
        }
    } catch (error) {
        console.error('Failed to check assignment status:', error);
        // Fallback: try to open create modal
        await showCreateAssignmentModal(slotId);
    }
}

// Make slot vacant by deleting assignment
window.makeSlotVacant = async function(slotId, employeeName, nik) {
    const result = await Swal.fire({
        title: 'Make Slot Vacant?',
        html: `
            <div class="text-left">
                <p class="text-sm text-gray-600 mb-2">Slot ID: <strong>${slotId}</strong></p>
                <p class="text-sm text-gray-600 mb-4">Current Assignment: <strong>${employeeName} (${nik})</strong></p>
                <p class="text-sm text-red-600">This will remove the assignment and make the slot <strong>VACANT</strong>.</p>
            </div>
        `,
        icon: 'warning',
        showCancelButton: true,
        confirmButtonText: 'Yes, Make Vacant',
        cancelButtonText: 'Cancel',
        confirmButtonColor: '#f59e0b'
    });
    
    if (!result.isConfirmed) return;
    
    try {
        Swal.fire({
            title: 'Processing...',
            text: 'Removing assignment...',
            allowOutsideClick: false,
            didOpen: () => Swal.showLoading()
        });
        
        const response = await authenticatedFetch(`/api/user-management/assignments/slot/${slotId}`, {
            method: 'DELETE'
        });
        
        const data = await response.json();
        
        if (response.ok && data.status === 'success') {
            await Swal.fire({
                icon: 'success',
                title: 'Slot is Now Vacant',
                text: data.message || `Assignment removed. Slot ${slotId} is now VACANT.`,
                confirmButtonText: 'OK'
            });
            
            // Close edit modal and reload slots
            closeEditSlotModal();
            
            // Reload slots to reflect the change
            await loadSlots(1, getSlotFilters());
            
            // Also reload assignments if assignments tab is active
            // Tab assignments removed
        } else {
            throw new Error(data.detail || data.message || 'Failed to remove assignment');
        }
    } catch (error) {
        Swal.fire({
            icon: 'error',
            title: 'Failed',
            text: error.message || 'Failed to make slot vacant'
        });
    }
}

// Handle job title change in edit modal
window.handleEditJobTitleChange = function() {
    // No action needed - job title change doesn't need to update anything
}

async function updateSlot(slotId) {
    const jobTitleCode = document.getElementById('edit-job-title').value;
    const jobTitle = window.jobTitlesMapEdit?.[jobTitleCode];
    const regionId = document.getElementById('edit-region-id').value || null;
    const branchId = document.getElementById('edit-branch-id').value || null;
    const depoId = document.getElementById('edit-depo-id').value || null;
    const divSls = document.getElementById('edit-div-sls').value || null;
    const isActive = document.getElementById('edit-is-active').checked;
    
    if (!jobTitleCode) {
        Swal.fire('Validation Error', 'Job Title is required', 'error');
        return;
    }
    
    const updateData = {
        job_title: jobTitleCode,  // Kirim ke kolom job_title di database
        region_id: regionId,
        branch_id: branchId,
        depo_id: depoId,
        div_sls: divSls,
        is_active: isActive
    };
    
    try {
        const response = await authenticatedFetch(`/api/user-management/slots/${slotId}`, {
            method: 'PUT',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(updateData)
        });
        const result = await response.json();
        
        if (result.status === 'success') {
            closeEditSlotModal();
            await loadSlots(slotsPage, getSlotFilters());
            Swal.fire('Success!', 'Slot updated successfully', 'success');
        } else {
            Swal.fire('Error', result.message || 'Failed to update slot', 'error');
        }
    } catch (error) {
        Swal.fire('Error', 'Error: ' + error.message, 'error');
    }
}

async function toggleSlotActive(slotId, activate) {
    const action = activate ? 'activate' : 'set inactive';
    const actionTitle = activate ? 'Activate' : 'Set Inactive';
    
    const result = await Swal.fire({
        title: `${actionTitle} Slot?`,
        text: `Are you sure you want to ${action} slot ${slotId}?`,
        icon: 'warning',
        showCancelButton: true,
        confirmButtonColor: activate ? '#28a745' : '#ffc107',
        cancelButtonColor: '#6c757d',
        confirmButtonText: `Yes, ${action} it!`
    });
    
    if (result.isConfirmed) {
        try {
            const response = await authenticatedFetch(`/api/user-management/slots/${slotId}`, {
                method: 'PUT',
                body: JSON.stringify({
                    is_active: activate
                })
            });
            const data = await response.json();
            
            if (data.status === 'success') {
                Swal.fire('Success!', data.message || `Slot ${activate ? 'activated' : 'set to inactive'} successfully`, 'success');
                await loadSlots(slotsPage, getSlotFilters());
            } else {
                Swal.fire('Error', data.message || `Failed to ${action} slot`, 'error');
            }
        } catch (error) {
            Swal.fire('Error', `Failed to ${action} slot: ` + error.message, 'error');
        }
    }
}

async function showEditEmployeeModal(nik) {
    try {
        const response = await authenticatedFetch(`/api/user-management/employees?search=${nik}&limit=1`);
        const data = await response.json();
        
        if (data.status !== 'success' || !data.employees || data.employees.length === 0) {
            Swal.fire('Error', 'Employee not found', 'error');
            return;
        }
        
        const emp = data.employees[0];
        
        Swal.fire({
            title: 'Edit Employee',
            html: `
                <div class="text-left">
                    <div class="bg-gradient-to-br from-gray-50 to-white rounded-xl shadow-lg border border-gray-200 overflow-hidden">
                        <div class="p-3">
                            <table class="w-full text-xs" style="border-collapse: separate; border-spacing: 0 0.5rem;">
                                <tr class="group">
                                    <td class="px-3 py-2 bg-indigo-50 border-r-2 border-gray-200 font-semibold text-gray-700 align-top" style="width: 140px;">
                                        <div class="flex items-center gap-1.5">
                                            <div class="w-5 h-5 bg-gradient-to-br from-purple-500 to-purple-600 rounded flex items-center justify-center shadow-sm flex-shrink-0">
                                                <i class="fas fa-user text-white text-xs"></i>
                                            </div>
                                            <span>Full Name <span class="text-red-500">*</span></span>
                                        </div>
                                    </td>
                                    <td class="px-3 py-2 bg-white">
                                        <input id="swal-edit-emp-full-name" class="w-full px-2.5 py-1.5 border-2 border-gray-200 rounded-lg text-xs focus:outline-none focus:border-indigo-500 focus:ring-1 focus:ring-indigo-200 transition-all" value="${emp.full_name || ''}" placeholder="Full Name *" required>
                                        <p class="text-xs text-gray-400 mt-0.5">
                                            <i class="fas fa-info-circle text-xs"></i> Current: <span class="font-medium">${emp.full_name || '-'}</span>
                                        </p>
                                    </td>
                                </tr>
                                <tr class="group">
                                    <td class="px-3 py-2 bg-indigo-50 border-r-2 border-gray-200 font-semibold text-gray-700 align-top">
                                        <div class="flex items-center gap-1.5">
                                            <div class="w-5 h-5 bg-gradient-to-br from-green-500 to-green-600 rounded flex items-center justify-center shadow-sm flex-shrink-0">
                                                <i class="fas fa-envelope text-white text-xs"></i>
                                            </div>
                                            <span>Email</span>
                                        </div>
                                    </td>
                                    <td class="px-3 py-2 bg-white">
                                        <input id="swal-edit-emp-email" type="email" class="w-full px-2.5 py-1.5 border-2 border-gray-200 rounded-lg text-xs focus:outline-none focus:border-indigo-500 focus:ring-1 focus:ring-indigo-200 transition-all" value="${emp.email || ''}" placeholder="Email (optional)">
                                        <p class="text-xs text-gray-400 mt-0.5">
                                            <i class="fas fa-info-circle text-xs"></i> Current: <span class="font-medium">${emp.email || '-'}</span>
                                        </p>
                                    </td>
                                </tr>
                                <tr class="group">
                                    <td class="px-3 py-2 bg-indigo-50 border-r-2 border-gray-200 font-semibold text-gray-700 align-top">
                                        <div class="flex items-center gap-1.5">
                                            <div class="w-5 h-5 bg-gradient-to-br from-orange-500 to-orange-600 rounded flex items-center justify-center shadow-sm flex-shrink-0">
                                                <i class="fas fa-phone text-white text-xs"></i>
                                            </div>
                                            <span>Phone</span>
                                        </div>
                                    </td>
                                    <td class="px-3 py-2 bg-white">
                                        <input id="swal-edit-emp-phone" class="w-full px-2.5 py-1.5 border-2 border-gray-200 rounded-lg text-xs focus:outline-none focus:border-indigo-500 focus:ring-1 focus:ring-indigo-200 transition-all" value="${emp.phone || ''}" placeholder="Phone (optional)">
                                        <p class="text-xs text-gray-400 mt-0.5">
                                            <i class="fas fa-info-circle text-xs"></i> Current: <span class="font-medium">${emp.phone || '-'}</span>
                                        </p>
                                    </td>
                                </tr>
                                <tr class="group">
                                    <td class="px-3 py-2 bg-indigo-50 border-r-2 border-gray-200 font-semibold text-gray-700 align-top">
                                        <div class="flex items-center gap-1.5">
                                            <div class="w-5 h-5 bg-gradient-to-br from-red-500 to-red-600 rounded flex items-center justify-center shadow-sm flex-shrink-0">
                                                <i class="fas fa-lock text-white text-xs"></i>
                                            </div>
                                            <span>New Password</span>
                                        </div>
                                    </td>
                                    <td class="px-3 py-2 bg-white">
                                        <input id="swal-edit-emp-password" type="password" class="w-full px-2.5 py-1.5 border-2 border-gray-200 rounded-lg text-xs focus:outline-none focus:border-indigo-500 focus:ring-1 focus:ring-indigo-200 transition-all" placeholder="New Password (optional, leave blank to keep current)">
                                        <p class="text-xs text-gray-400 mt-0.5">
                                            <i class="fas fa-info-circle text-xs"></i> Leave blank to keep current password
                                        </p>
                                    </td>
                                </tr>
                            </table>
                        </div>
                    </div>
                </div>
            `,
            width: '700px',
            focusConfirm: false,
            showCancelButton: true,
            confirmButtonText: 'Update',
            preConfirm: async () => {
                const updateData = {
                    full_name: document.getElementById('swal-edit-emp-full-name').value || null,
                    email: document.getElementById('swal-edit-emp-email').value || null,
                    phone: document.getElementById('swal-edit-emp-phone').value || null,
                    password: document.getElementById('swal-edit-emp-password').value || null
                };
                
                if (!updateData.full_name) {
                    Swal.showValidationMessage('Full Name is required');
                    return false;
                }
                
                // Remove password if empty
                if (!updateData.password) {
                    delete updateData.password;
                }
                
                try {
                    const response = await authenticatedFetch(`/api/user-management/employees/${nik}`, {
                        method: 'PUT',
                        headers: { 'Content-Type': 'application/json' },
                        body: JSON.stringify(updateData)
                    });
                    const result = await response.json();
                    if (result.status === 'success') {
                        await loadEmployees(employeesPage, getEmployeeFilters());
                        return result;
                    } else {
                        Swal.showValidationMessage(result.message || 'Failed to update employee');
                        return false;
                    }
                } catch (error) {
                    Swal.showValidationMessage('Error: ' + error.message);
                    return false;
                }
            }
        }).then((result) => {
            if (result.isConfirmed && result.value) {
                Swal.fire('Success!', 'Employee updated successfully', 'success');
            }
        });
    } catch (error) {
        Swal.fire('Error', 'Failed to load employee data: ' + error.message, 'error');
    }
}

async function deleteEmployee(nik) {
    const result = await Swal.fire({
        title: 'Delete Employee?',
        text: `Are you sure you want to delete employee ${nik}?`,
        icon: 'warning',
        showCancelButton: true,
        confirmButtonColor: '#d33',
        cancelButtonColor: '#3085d6',
        confirmButtonText: 'Yes, delete it!'
    });
    
    if (result.isConfirmed) {
        try {
            const response = await authenticatedFetch(`/api/user-management/employees/${nik}`, {
                method: 'DELETE'
            });
            const data = await response.json();
            
            if (data.status === 'success') {
                Swal.fire('Deleted!', data.message, 'success');
                await loadEmployees(employeesPage, getEmployeeFilters());
            } else {
                Swal.fire('Error', data.message || 'Failed to delete employee', 'error');
            }
        } catch (error) {
            Swal.fire('Error', 'Failed to delete employee: ' + error.message, 'error');
        }
    }
}

// Reset Password Modal (Individual)
async function showResetPasswordModal(nik) {
    Swal.fire({
        title: 'Reset Password',
        html: `
            <div class="text-left">
                <div class="bg-gradient-to-br from-gray-50 to-white rounded-xl shadow-lg border border-gray-200 overflow-hidden">
                    <div class="p-3">
                        <table class="w-full text-xs" style="border-collapse: separate; border-spacing: 0 0.5rem;">
                            <tr class="group">
                                <td class="px-3 py-2 bg-indigo-50 border-r-2 border-gray-200 font-semibold text-gray-700 align-top" style="width: 140px;">
                                    <div class="flex items-center gap-1.5">
                                        <div class="w-5 h-5 bg-gradient-to-br from-blue-500 to-blue-600 rounded flex items-center justify-center shadow-sm flex-shrink-0">
                                            <i class="fas fa-user text-white text-xs"></i>
                                        </div>
                                        <span>Employee</span>
                                    </div>
                                </td>
                                <td class="px-3 py-2 bg-white">
                                    <input type="text" class="w-full px-2.5 py-1.5 border-2 border-gray-200 rounded-lg text-xs bg-gray-50 text-gray-700" value="${nik}" readonly>
                                    <p class="text-xs text-gray-400 mt-0.5">
                                        <i class="fas fa-info-circle text-xs"></i> Employee NIK
                                    </p>
                                </td>
                            </tr>
                            <tr class="group">
                                <td class="px-3 py-2 bg-indigo-50 border-r-2 border-gray-200 font-semibold text-gray-700 align-top">
                                    <div class="flex items-center gap-1.5">
                                        <div class="w-5 h-5 bg-gradient-to-br from-red-500 to-red-600 rounded flex items-center justify-center shadow-sm flex-shrink-0">
                                            <i class="fas fa-lock text-white text-xs"></i>
                                        </div>
                                        <span>New Password <span class="text-red-500">*</span></span>
                                    </div>
                                </td>
                                <td class="px-3 py-2 bg-white">
                                    <input id="swal-reset-password" type="password" class="w-full px-2.5 py-1.5 border-2 border-gray-200 rounded-lg text-xs focus:outline-none focus:border-indigo-500 focus:ring-1 focus:ring-indigo-200 transition-all" placeholder="New Password (min 6 characters) *" required>
                                    <p class="text-xs text-gray-400 mt-0.5">
                                        <i class="fas fa-info-circle text-xs"></i> Minimum 6 characters
                                    </p>
                                </td>
                            </tr>
                            <tr class="group">
                                <td class="px-3 py-2 bg-indigo-50 border-r-2 border-gray-200 font-semibold text-gray-700 align-top">
                                    <div class="flex items-center gap-1.5">
                                        <div class="w-5 h-5 bg-gradient-to-br from-purple-500 to-purple-600 rounded flex items-center justify-center shadow-sm flex-shrink-0">
                                            <i class="fas fa-sync text-white text-xs"></i>
                                        </div>
                                        <span>Migration</span>
                                    </div>
                                </td>
                                <td class="px-3 py-2 bg-white">
                                    <label class="flex items-center cursor-pointer">
                                        <input type="checkbox" id="swal-reset-force-migrate" checked class="w-4 h-4 text-indigo-600 rounded focus:ring-indigo-500">
                                        <span class="ml-2 text-xs text-gray-700">Force migrate to Supabase Auth</span>
                                    </label>
                                    <p class="text-xs text-gray-400 mt-0.5">
                                        <i class="fas fa-info-circle text-xs"></i> Migrate to Supabase authentication
                                    </p>
                                </td>
                            </tr>
                        </table>
                    </div>
                </div>
            </div>
        `,
        width: '700px',
        focusConfirm: false,
        showCancelButton: true,
        confirmButtonText: 'Reset Password',
        preConfirm: async () => {
            const newPassword = document.getElementById('swal-reset-password').value;
            const forceMigrate = document.getElementById('swal-reset-force-migrate').checked;
            
            if (!newPassword || newPassword.length < 6) {
                Swal.showValidationMessage('Password harus minimal 6 karakter');
                return false;
            }
            
            try {
                const response = await authenticatedFetch('/api/auth/reset-password', {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json' },
                    body: JSON.stringify({
                        nik: nik,
                        new_password: newPassword,
                        force_migrate: forceMigrate
                    })
                });
                const result = await response.json();
                if (result.status === 'success') {
                    await loadEmployees(employeesPage, getEmployeeFilters());
                    return result;
                } else {
                    Swal.showValidationMessage(result.message || 'Failed to reset password');
                    return false;
                }
            } catch (error) {
                Swal.showValidationMessage('Error: ' + error.message);
                return false;
            }
        }
    }).then((result) => {
        if (result.isConfirmed && result.value) {
            Swal.fire('Success!', 'Password reset successfully', 'success');
        }
    });
}

// Mass Migration Modal
function showMassMigrationModal() {
    const selectedNIKs = getSelectedEmployeeNIKs();
    const defaultNIKList = selectedNIKs.length > 0 ? selectedNIKs.join('\n') : '';
    
    Swal.fire({
        title: 'Mass Migration to Supabase Auth',
        html: `
            <p class="text-sm text-gray-600 mb-4">Masukkan NIK yang akan di-migrate (satu per baris):</p>
            <textarea id="swal-mass-migration-nik-list" class="swal2-textarea" rows="8" placeholder="NIK001&#10;NIK002&#10;NIK003">${defaultNIKList}</textarea>
            <input id="swal-mass-migration-password" type="password" class="swal2-input" placeholder="Default Password (optional, akan generate random jika kosong)">
            <label class="swal2-checkbox">
                <input type="checkbox" id="swal-mass-migration-force-reset">
                <span>Force reset password meskipun sudah di-migrate</span>
            </label>
            <label class="swal2-checkbox">
                <input type="checkbox" id="swal-mass-migration-dry-run" checked>
                <span>Dry run mode (hanya cek tanpa migrate)</span>
            </label>
        `,
        width: '600px',
        focusConfirm: false,
        showCancelButton: true,
        confirmButtonText: 'Start Migration',
        preConfirm: async () => {
            const nikListText = document.getElementById('swal-mass-migration-nik-list').value;
            const nikList = nikListText.split('\n')
                .map(nik => nik.trim())
                .filter(nik => nik.length > 0);
            
            if (nikList.length === 0) {
                Swal.showValidationMessage('Masukkan minimal satu NIK');
                return false;
            }
            
            const defaultPassword = document.getElementById('swal-mass-migration-password').value || null;
            if (defaultPassword && defaultPassword.length < 6) {
                Swal.showValidationMessage('Password harus minimal 6 karakter');
                return false;
            }
            
            const forceReset = document.getElementById('swal-mass-migration-force-reset').checked;
            const dryRun = document.getElementById('swal-mass-migration-dry-run').checked;
            
            try {
                const response = await authenticatedFetch('/api/auth/mass-migrate', {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json' },
                    body: JSON.stringify({
                        nik_list: nikList,
                        default_password: defaultPassword,
                        force_reset: forceReset,
                        dry_run: dryRun
                    })
                });
                const result = await response.json();
                
                if (result.status === 'success') {
                    // Show results
                    const results = result.results || [];
                    const successCount = results.filter(r => r.status === 'success').length;
                    const alreadyMigratedCount = results.filter(r => r.status === 'already_migrated').length;
                    const errorCount = results.filter(r => r.status === 'error').length;
                    
                    let resultsHtml = `
                        <div class="text-left">
                            <p class="mb-2"><strong>Summary:</strong></p>
                            <ul class="list-disc list-inside mb-4">
                                <li>Success: ${successCount}</li>
                                <li>Already Migrated: ${alreadyMigratedCount}</li>
                                <li>Error: ${errorCount}</li>
                            </ul>
                            ${results.length > 0 ? '<p class="mb-2"><strong>Details:</strong></p>' : ''}
                            <div class="max-h-60 overflow-y-auto text-xs">
                    `;
                    
                    results.forEach(r => {
                        const statusColor = r.status === 'success' ? 'text-green-600' : 
                                           r.status === 'already_migrated' ? 'text-yellow-600' : 'text-red-600';
                        resultsHtml += `<p class="${statusColor}">${r.nik} (${r.full_name}): ${r.status}${r.error_message ? ' - ' + r.error_message : ''}</p>`;
                    });
                    
                    resultsHtml += '</div></div>';
                    
                    Swal.fire({
                        title: dryRun ? 'Dry Run Results' : 'Migration Complete',
                        html: resultsHtml,
                        width: '700px',
                        confirmButtonText: 'OK'
                    });
                    
                    // Reload employees table
                    await loadEmployees(employeesPage, getEmployeeFilters());
                    
                    // Clear selection
                    clearEmployeeSelection();
                    
                    return result;
                } else {
                    Swal.showValidationMessage(result.message || 'Failed to migrate employees');
                    return false;
                }
            } catch (error) {
                Swal.showValidationMessage('Error: ' + error.message);
                return false;
            }
        }
    });
}

async function showEditAssignmentModal(nik) {
    try {
        // Load assignment and slots in parallel
        const [assignResponse, slotsResponse] = await Promise.all([
            authenticatedFetch(`/api/user-management/assignments?nik=${nik}&limit=1`),
            authenticatedFetch('/api/user-management/slots?limit=1000&is_active=true')
        ]);
        
        const assignData = await assignResponse.json();
        const slotsData = await slotsResponse.json();
        
        if (assignData.status !== 'success' || !assignData.assignments || assignData.assignments.length === 0) {
            Swal.fire('Error', 'Assignment not found', 'error');
            return;
        }
        
        const assign = assignData.assignments[0];
        
        // Load eligible employees for current slot (slot_id is field utama, tidak bisa diubah)
        let eligibleEmployees = [];
        try {
            const eligibleRes = await authenticatedFetch(`/api/user-management/employees/eligible-for-slot?slot_id=${assign.slot_id}`);
            const eligibleData = await eligibleRes.json();
            if (eligibleData.status === 'success' && eligibleData.eligible_employees) {
                eligibleEmployees = eligibleData.eligible_employees;
            }
        } catch (error) {
            console.error('Failed to load eligible employees:', error);
        }
        
        // Build employee options (employee bisa diubah, allow already assigned employees with warning)
        let employeeOptions = eligibleEmployees.map(emp => {
            const selected = emp.nik === nik ? 'selected' : '';
            const assignedBadge = emp.is_assigned && emp.nik !== nik ? `<span class="text-xs text-orange-600 font-semibold">⚠️ Currently assigned to ${emp.assigned_slot_id}</span>` : '';
            const locationInfo = emp.depo_id || emp.branch_id || emp.region_id || 'ALL';
            return `<option value="${emp.nik}" ${selected} data-assigned="${emp.is_assigned ? 'true' : 'false'}" data-assigned-slot="${emp.assigned_slot_id || ''}">${emp.full_name} (${emp.nik}) - ${emp.job_title_name || ''} - ${locationInfo} ${assignedBadge}</option>`;
        }).join('');
        
        // If current employee not in eligible list, add it
        const currentEmpInList = eligibleEmployees.some(emp => emp.nik === nik);
        if (!currentEmpInList && assign.employee_name) {
            employeeOptions = `<option value="${nik}" selected>${assign.employee_name} (${nik}) - Current Assignment</option>${employeeOptions}`;
        }
        
        Swal.fire({
            title: 'Edit Assignment',
            html: `
                <div class="text-left">
                    <div class="bg-gradient-to-br from-gray-50 to-white rounded-xl shadow-lg border border-gray-200 overflow-hidden">
                        <div class="p-3">
                            <table class="w-full text-xs" style="border-collapse: separate; border-spacing: 0 0.5rem;">
                                <tr class="group">
                                    <td class="px-3 py-2 bg-indigo-50 border-r-2 border-gray-200 font-semibold text-gray-700 align-top" style="width: 140px;">
                                        <div class="flex items-center gap-1.5">
                                            <div class="w-5 h-5 bg-gradient-to-br from-purple-500 to-purple-600 rounded flex items-center justify-center shadow-sm flex-shrink-0">
                                                <i class="fas fa-briefcase text-white text-xs"></i>
                                            </div>
                                            <span>Slot ID <span class="text-red-500">*</span></span>
                                        </div>
                                    </td>
                                    <td class="px-3 py-2 bg-white">
                                        <input type="text" id="swal-edit-assign-slot-id" class="w-full px-2.5 py-1.5 border-2 border-gray-200 rounded-lg text-xs bg-gray-50 text-gray-700" value="${assign.slot_id || ''}" readonly>
                                        <p class="text-xs text-gray-400 mt-0.5">
                                            <i class="fas fa-info-circle text-xs"></i> Slot ID is the primary field and cannot be changed
                                        </p>
                                    </td>
                                </tr>
                                <tr class="group">
                                    <td class="px-3 py-2 bg-indigo-50 border-r-2 border-gray-200 font-semibold text-gray-700 align-top">
                                        <div class="flex items-center gap-1.5">
                                            <div class="w-5 h-5 bg-gradient-to-br from-blue-500 to-blue-600 rounded flex items-center justify-center shadow-sm flex-shrink-0">
                                                <i class="fas fa-user text-white text-xs"></i>
                                            </div>
                                            <span>Employee <span class="text-red-500">*</span></span>
                                        </div>
                                    </td>
                                    <td class="px-3 py-2 bg-white">
                                        <select id="swal-edit-assign-nik" class="w-full px-2.5 py-1.5 border-2 border-gray-200 rounded-lg text-xs focus:outline-none focus:border-indigo-500 focus:ring-1 focus:ring-indigo-200 transition-all bg-white" required>
                                            <option value="">-- Select Employee --</option>
                                            ${employeeOptions}
                                        </select>
                                        <p class="text-xs text-gray-400 mt-0.5">
                                            <i class="fas fa-info-circle text-xs"></i> Current: <span class="font-medium">${assign.employee_name || nik} (${nik})</span>
                                        </p>
                                    </td>
                                </tr>
                                <tr class="group">
                                    <td class="px-3 py-2 bg-indigo-50 border-r-2 border-gray-200 font-semibold text-gray-700 align-top">
                                        <div class="flex items-center gap-1.5">
                                            <div class="w-5 h-5 bg-gradient-to-br from-green-500 to-green-600 rounded flex items-center justify-center shadow-sm flex-shrink-0">
                                                <i class="fas fa-toggle-on text-white text-xs"></i>
                                            </div>
                                            <span>Status</span>
                                        </div>
                                    </td>
                                    <td class="px-3 py-2 bg-white">
                                        <label class="flex items-center cursor-pointer">
                                            <input type="checkbox" id="swal-edit-assign-is-active" ${assign.is_active ? 'checked' : ''} class="w-4 h-4 text-indigo-600 rounded focus:ring-indigo-500">
                                            <span class="ml-2 text-xs text-gray-700 font-medium">Active</span>
                                        </label>
                                        <p class="text-xs text-gray-400 mt-0.5">
                                            <i class="fas fa-info-circle text-xs"></i> Current: <span class="font-medium ${assign.is_active ? 'text-green-600' : 'text-gray-500'}">${assign.is_active ? 'Active' : 'Inactive'}</span>
                                        </p>
                                    </td>
                                </tr>
                            </table>
                        </div>
                    </div>
                </div>
            `,
            width: '700px',
            focusConfirm: false,
            showCancelButton: true,
            confirmButtonText: 'Update',
            preConfirm: async () => {
                const slotId = document.getElementById('swal-edit-assign-slot-id').value;
                const selectedNik = document.getElementById('swal-edit-assign-nik').value;
                const isActive = document.getElementById('swal-edit-assign-is-active').checked;
                
                if (!slotId) {
                    Swal.showValidationMessage('Slot ID is required');
                    return false;
                }
                
                if (!selectedNik) {
                    Swal.showValidationMessage('Employee is required');
                    return false;
                }
                
                try {
                    // If employee changed, we need to delete old assignment and create new one
                    // Because assignment is keyed by NIK, not slot_id
                    if (selectedNik !== nik) {
                        // Check if new employee is already assigned to another slot
                        const selectedOption = document.querySelector(`#swal-edit-assign-nik option[value="${selectedNik}"]`);
                        const isNewEmpAssigned = selectedOption?.getAttribute('data-assigned') === 'true';
                        const newEmpAssignedSlot = selectedOption?.getAttribute('data-assigned-slot') || '';
                        
                        // If new employee is already assigned, show warning
                        if (isNewEmpAssigned && newEmpAssignedSlot) {
                            const confirmReassign = await Swal.fire({
                                title: '⚠️ Employee Already Assigned',
                                html: `
                                    <div class="text-left">
                                        <p class="text-sm text-gray-700 mb-3">
                                            This employee is currently assigned to slot <strong>${newEmpAssignedSlot}</strong>.
                                        </p>
                                        <p class="text-sm text-orange-600 mb-3">
                                            <strong>Warning:</strong> Assigning this employee to slot <strong>${slotId}</strong> will make slot <strong>${newEmpAssignedSlot}</strong> VACANT.
                                        </p>
                                        <p class="text-sm text-gray-600">
                                            Do you want to continue?
                                        </p>
                                    </div>
                                `,
                                icon: 'warning',
                                showCancelButton: true,
                                confirmButtonText: 'Yes, Reassign Employee',
                                cancelButtonText: 'Cancel',
                                confirmButtonColor: '#f59e0b'
                            });
                            
                            if (!confirmReassign.isConfirmed) {
                                return false;
                            }
                            
                            // Delete assignment for new employee's current slot
                            await authenticatedFetch(`/api/user-management/assignments/${selectedNik}`, {
                                method: 'DELETE'
                            });
                        }
                        
                        // Delete old assignment
                        await authenticatedFetch(`/api/user-management/assignments/${nik}`, {
                            method: 'DELETE'
                        });
                        
                        // Create new assignment with new employee
                        const createResponse = await authenticatedFetch('/api/user-management/assignments', {
                            method: 'POST',
                            headers: { 'Content-Type': 'application/json' },
                            body: JSON.stringify({
                                nik: selectedNik,
                                slot_id: slotId,
                                is_active: isActive
                            })
                        });
                        
                        const createResult = await createResponse.json();
                        
                        if (!createResponse.ok || createResult.status !== 'success') {
                            const errorMsg = createResult.detail || createResult.message || 'Failed to update assignment';
                            Swal.showValidationMessage(errorMsg);
                            return false;
                        }
                        
                        // Reload data
                        // Tab assignments removed, just reload slots
                        await loadSlots(1, getSlotFilters());
                        return createResult;
                    } else {
                        // Employee unchanged, just update is_active
                        const updateData = {
                            slot_id: slotId,
                            is_active: isActive
                        };
                        
                    const response = await authenticatedFetch(`/api/user-management/assignments/${nik}`, {
                        method: 'PUT',
                        headers: { 'Content-Type': 'application/json' },
                        body: JSON.stringify(updateData)
                    });
                        
                    const result = await response.json();
                        
                        if (!response.ok) {
                            const errorMsg = result.detail || result.message || `HTTP ${response.status}`;
                            Swal.showValidationMessage(errorMsg);
                            return false;
                        }
                        
                    if (result.status === 'success') {
                            // Reload data before closing modal
                        await loadAssignments(assignmentsPage, getAssignmentFilters());
                            await loadSlots(1, getSlotFilters());
                        return result;
                    } else {
                        Swal.showValidationMessage(result.message || 'Failed to update assignment');
                        return false;
                        }
                    }
                } catch (error) {
                    Swal.showValidationMessage('Error: ' + error.message);
                    return false;
                }
            }
        });
    } catch (error) {
        Swal.fire('Error', 'Failed to load assignment data: ' + error.message, 'error');
    }
}

async function deleteAssignment(nik) {
    const result = await Swal.fire({
        title: 'Delete Assignment?',
        text: `Are you sure you want to delete assignment for ${nik}?`,
        icon: 'warning',
        showCancelButton: true,
        confirmButtonColor: '#d33',
        cancelButtonColor: '#3085d6',
        confirmButtonText: 'Yes, delete it!'
    });
    
    if (result.isConfirmed) {
        try {
            const response = await authenticatedFetch(`/api/user-management/assignments/${nik}`, {
                method: 'DELETE'
            });
            const data = await response.json();
            
            if (data.status === 'success') {
                Swal.fire('Deleted!', data.message, 'success');
                // Tab assignments removed, just reload slots
                await loadSlots(1, getSlotFilters());
            } else {
                Swal.fire('Error', data.message || 'Failed to delete assignment', 'error');
            }
        } catch (error) {
            Swal.fire('Error', 'Failed to delete assignment: ' + error.message, 'error');
        }
    }
}

// Helper function for authenticated fetch
async function authenticatedFetch(url, options = {}) {
    const token = auth.getToken();
    if (!token) {
        throw new Error('No authentication token');
    }
    
    // Merge headers properly - default headers first, then user headers
    const headers = {
        'Authorization': `Bearer ${token}`,
        'Content-Type': 'application/json',
        ...(options.headers || {})
    };
    
    // Merge options properly - spread default options first, then user options
    const mergedOptions = {
        ...options,
        headers: headers
    };
    
    return fetch(url, mergedOptions);
}

// ========================================
// PERMISSION MANAGEMENT FUNCTIONS
// ========================================

// Permission Management has been moved to permission-management.html

// Initialize on page load
window.addEventListener('DOMContentLoaded', async () => {
    await displayUserInfo();
    await checkPortalAccess();
    await loadUserManagementOnInit();
    
    // Load statistics after a short delay (lazy load for better UX)
    setTimeout(async () => {
        await loadHRStatistics();
    }, 300);
});

