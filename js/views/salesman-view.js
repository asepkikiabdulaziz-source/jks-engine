/**
 * Salesman View Module
 * Handles UI interactions for Salesman Management (Modals, Lists, Actions).
 */

import { SalesmanAPI, authenticatedFetch } from '../api.js';
import { State } from '../state.js';

export const SalesmanView = {
    /**
     * Show modal to edit salesman position (Assignment, Vacant, Inactive)
     * @param {Object} salesmanData - Data object for the salesman/slot
     */
    showEditModal: async (salesmanData) => {
        const positionCode = salesmanData.position_code;

        // Get depo_id from slot, assignment or try to fetch it
        let depoId = salesmanData.assigned_depo_ids ? salesmanData.assigned_depo_ids[0] : null;

        // Fallback: fetch slot data if permission allows and depoId is missing
        if (!depoId && positionCode) {
            try {
                // We use authenticatedFetch directly here as this is a very specific one-off query
                const slotRes = await authenticatedFetch(`/api/user-management/slots?slot_id=${positionCode}&limit=1`);
                const slotData = await slotRes.json();
                if (slotData.status === 'success' && slotData.slots && slotData.slots.length > 0) {
                    depoId = slotData.slots[0].depo_id || null;
                }
            } catch (error) {
                console.warn('[SALESMAN-VIEW] Failed to get depo_id from slot:', error);
            }
        }

        const currentTeamType = salesmanData.team_type || '';
        const currentNik = salesmanData.nik || 'N/A';
        const currentName = salesmanData.nama_sales || 'VACANT';
        const isCurrentlyVacant = !salesmanData.nik || salesmanData.nik === 'N/A';
        const isActive = salesmanData.is_active !== false; // Default true if not set

        try {
            // Load employees and div_sls options
            // Use Depo ID for filtering employees if available
            const filterDepo = depoId || 'ALL';

            const [employeesRes, divSlsRes] = await Promise.all([
                authenticatedFetch(`/api/employees?depo_id=${filterDepo}`),
                authenticatedFetch('/api/user-management/div-sls')
            ]);

            if (!employeesRes.ok) throw new Error(`Failed to load employees: ${employeesRes.status}`);
            if (!divSlsRes.ok) throw new Error(`Failed to load div_sls: ${divSlsRes.status}`);

            const employeesData = await employeesRes.json();
            const divSlsData = await divSlsRes.json();

            const employeesList = employeesData.employees || [];

            // Build employee options (Vanilla JS string builder)
            let employeeOptions = '';
            if (employeesList.length === 0) {
                employeeOptions = '<option value="">-- Tidak ada employee tersedia --</option>';
            } else {
                employeeOptions = employeesList.map(emp => {
                    const assignStatus = emp.is_assigned
                        ? ` [ASSIGNED to ${emp.current_username}]`
                        : ' [Available]';
                    const isSelected = emp.nik === currentNik ? 'selected' : '';
                    return `<option value="${emp.nik}" ${isSelected}>${emp.full_name} (NIK: ${emp.nik})${assignStatus}</option>`;
                }).join('');
            }

            // Build DIV_SLS options
            const divSlsList = divSlsData.div_sls || [];
            let divSlsOptions = divSlsList.map(div => {
                if (!div || !div.code) return '';
                const isSelected = div.code === currentTeamType ? 'selected' : '';
                const displayText = div.name ? `${div.code} - ${div.name}` : div.code;
                return `<option value="${div.code}" ${isSelected}>${displayText}</option>`;
            }).filter(opt => opt !== '').join('');

            // Fallback for DIV_SLS
            if (!divSlsOptions && currentTeamType) {
                divSlsOptions = `<option value="${currentTeamType}" selected>${currentTeamType} (Current)</option>`;
            }

            // Determine current status
            let currentStatus = 'ACTIVE';
            if (!isActive) {
                currentStatus = 'NON_AKTIF';
            } else if (isCurrentlyVacant) {
                currentStatus = 'VACANT';
            }

            // Show SweetAlert2 Modal
            const { value: formValues } = await Swal.fire({
                title: '✏️ Edit Salesman Position',
                html: SalesmanView._renderEditModalHtml(
                    positionCode, currentName, currentNik,
                    salesmanData.depo || depoId, divSlsOptions,
                    currentTeamType, currentStatus, employeeOptions, employeesList.length
                ),
                width: '600px',
                showCancelButton: true,
                confirmButtonText: '<i class="fas fa-save"></i> Save Changes',
                cancelButtonText: 'Cancel',
                confirmButtonColor: '#4f46e5',
                didOpen: () => SalesmanView._setupEditModalListeners(currentTeamType),
                preConfirm: () => SalesmanView._handleEditModalSubmit(currentTeamType)
            });

            if (formValues) {
                await SalesmanView.saveEdit(positionCode, formValues);
            }

        } catch (error) {
            console.error(error);
            Swal.fire({
                icon: 'error',
                title: 'Error',
                text: `Failed to load data: ${error.message}`
            });
        }
    },

    /**
     * Helper to render Modal HTML
     */
    _renderEditModalHtml: (positionCode, currentName, currentNik, depo, divSlsOptions, currentTeamType, currentStatus, employeeOptions, employeeCount) => {
        return `
            <div class="text-left space-y-4" style="max-width: 500px; margin: 0 auto;">
                <!-- Position Info -->
                <div class="bg-gray-50 p-3 rounded">
                    <p class="text-sm text-gray-600"><strong>Position:</strong> ${positionCode}</p>
                    <p class="text-sm text-gray-600"><strong>Current Employee:</strong> ${currentName} (${currentNik})</p>
                    <p class="text-sm text-gray-600"><strong>Depo:</strong> ${depo || 'Unknown'}</p>
                </div>
                
                <!-- DIV_SLS (readonly) -->
                <div>
                    <label class="block text-sm font-bold text-gray-700 mb-1">DIV_SLS:</label>
                    <select id="swal-edit-divsls" class="w-full p-2 border rounded bg-gray-100" disabled>
                        <option value="">-- Pilih DIV_SLS --</option>
                        ${divSlsOptions}
                    </select>
                    <input type="hidden" id="swal-edit-divsls-hidden" value="${currentTeamType || ''}">
                    <p class="text-xs text-gray-500 mt-1">💡 DIV_SLS tidak dapat diubah (immutable field)</p>
                </div>
                
                <!-- Action Selection -->
                <div>
                    <label class="block text-sm font-bold text-gray-700 mb-2">Pilih Aksi:</label>
                    <div class="space-y-2">
                        <label class="flex items-center cursor-pointer">
                            <input type="radio" name="action" value="EDIT_ASSIGNMENT" ${currentStatus === 'ACTIVE' ? 'checked' : ''} class="mr-2">
                            <span class="text-sm"><strong>Edit Assignment</strong> - Ubah employee yang assigned ke slot ini</span>
                        </label>
                        <label class="flex items-center cursor-pointer">
                            <input type="radio" name="action" value="MAKE_VACANT" ${currentStatus === 'VACANT' ? 'checked' : ''} class="mr-2">
                            <span class="text-sm"><strong>Make Vacant</strong> - Kosongkan slot (temporary)</span>
                        </label>
                        <label class="flex items-center cursor-pointer">
                            <input type="radio" name="action" value="INACTIVE" ${currentStatus === 'NON_AKTIF' ? 'checked' : ''} class="mr-2">
                            <span class="text-sm"><strong>Inactive Slot</strong> - Nonaktifkan slot permanent</span>
                        </label>
                    </div>
                </div>
                
                <!-- Employee Selection -->
                <div id="employee-selection-container" style="display: ${currentStatus === 'ACTIVE' ? 'block' : 'none'};">
                    <label class="block text-sm font-bold text-gray-700 mb-1">Employee Baru:</label>
                    <select id="swal-edit-employee" class="w-full p-2 border rounded" ${employeeCount === 0 ? 'disabled' : ''}>
                        ${employeeOptions || '<option value="">-- Pilih Employee --</option>'}
                    </select>
                    <p class="text-xs text-gray-500 mt-1">💡 Pilih employee untuk mengganti assignment</p>
                    ${employeeCount === 0 ? '<p class="text-xs text-red-500 mt-1">⚠️ Tidak ada employee tersedia.</p>' : ''}
                </div>
                
                <!-- Effective Date -->
                <div>
                    <label class="block text-sm font-bold text-gray-700 mb-1">Tanggal Efektif:</label>
                    <input type="date" id="swal-edit-effective-date" class="w-full p-2 border rounded" 
                           min="${new Date().toISOString().split('T')[0]}">
                    <p class="text-xs text-gray-500 mt-1">💡 Menggunakan tanggal efektif dari Parameter Rencana.</p>
                </div>
            </div>
        `;
    },

    /**
     * Setup Event Listeners inside Sweet Alert
     */
    _setupEditModalListeners: (currentTeamType) => {
        // Initial logic for modal (date, toggle visibility)
        const planEffectiveDate = document.getElementById('inp_date')?.value;
        const effectiveDateInput = document.getElementById('swal-edit-effective-date');
        if (planEffectiveDate && effectiveDateInput) {
            effectiveDateInput.value = planEffectiveDate;
        } else if (effectiveDateInput) {
            effectiveDateInput.value = new Date().toISOString().split('T')[0];
        }

        const divSlsSelect = document.getElementById('swal-edit-divsls');
        const divSlsHidden = document.getElementById('swal-edit-divsls-hidden');
        if (divSlsSelect && divSlsHidden) {
            divSlsHidden.value = divSlsSelect.value || currentTeamType || '';
        }

        const swalContainer = Swal.getContainer();
        if (swalContainer) {
            const actionRadios = swalContainer.querySelectorAll('input[name="action"]');

            const toggleEmployeeSelection = () => {
                // Determine toggle logic
                const selectedAction = swalContainer.querySelector('input[name="action"]:checked');
                const employeeContainer = swalContainer.querySelector('#employee-selection-container');
                const employeeSelect = swalContainer.querySelector('#swal-edit-employee');

                if (selectedAction && selectedAction.value === 'EDIT_ASSIGNMENT') {
                    if (employeeContainer) employeeContainer.style.display = 'block';
                    if (employeeSelect) {
                        employeeSelect.required = true;
                        // Enable if it has valid options
                        if (employeeSelect.options.length > 1 || (employeeSelect.options.length === 1 && employeeSelect.options[0].value !== '')) {
                            employeeSelect.disabled = false;
                        }
                    }
                } else {
                    if (employeeContainer) employeeContainer.style.display = 'none';
                    if (employeeSelect) {
                        employeeSelect.required = false;
                        employeeSelect.value = '';
                    }
                }
            };

            actionRadios.forEach(radio => radio.addEventListener('change', toggleEmployeeSelection));
            toggleEmployeeSelection();
        }
    },

    _handleEditModalSubmit: (currentTeamType) => {
        const divSlsHidden = document.getElementById('swal-edit-divsls-hidden');
        const divSls = divSlsHidden ? divSlsHidden.value.trim() : (document.getElementById('swal-edit-divsls')?.value.trim() || currentTeamType || '');

        const swalContainer = Swal.getContainer();
        const actionRadio = swalContainer ? swalContainer.querySelector('input[name="action"]:checked') : document.querySelector('input[name="action"]:checked');

        if (!actionRadio) {
            Swal.showValidationMessage('Pilih aksi terlebih dahulu');
            return false;
        }

        const action = actionRadio.value;
        const employeeSelect = swalContainer ? swalContainer.querySelector('#swal-edit-employee') : document.getElementById('swal-edit-employee');
        const nik = employeeSelect ? employeeSelect.value : '';
        const effectiveDateInput = swalContainer ? swalContainer.querySelector('#swal-edit-effective-date') : document.getElementById('swal-edit-effective-date');
        const effectiveDate = effectiveDateInput ? effectiveDateInput.value : '';

        if (!divSls) {
            Swal.showValidationMessage('DIV_SLS tidak boleh kosong');
            return false;
        }

        let status;
        if (action === 'EDIT_ASSIGNMENT') {
            if (!nik) {
                Swal.showValidationMessage('Pilih employee untuk Edit Assignment');
                return false;
            }
            status = 'ACTIVE';
        } else if (action === 'MAKE_VACANT') {
            status = 'VACANT';
        } else if (action === 'INACTIVE') {
            status = 'NON_AKTIF';
        }

        return { teamType: divSls, nik: nik || null, status, effective_date: effectiveDate || null };
    },

    saveEdit: async (positionCode, formValues) => {
        try {
            await SalesmanAPI.update(positionCode, {
                team_type: formValues.teamType,
                nik: formValues.nik,
                status: formValues.status,
                effective_date: formValues.effective_date || null
            });

            await Swal.fire({
                icon: 'success',
                title: 'Success!',
                text: 'Salesman position updated successfully.',
                timer: 2000
            });

            // Refresh logic - Trigger global refresh if available or specific listeners
            if (typeof window.loadSalesmanList === 'function') {
                window.loadSalesmanList();
            }
            // Emit refresh event for other components
            const refreshEvent = new CustomEvent('salesman-refresh-needed');
            window.dispatchEvent(refreshEvent);

        } catch (error) {
            Swal.fire({
                icon: 'error',
                title: 'Failed to Update',
                text: error.message
            });
        }
    },

    /**
     * Deactivate a salesman slot
     */
    deactivate: async (positionCode, fullName) => {
        const result = await Swal.fire({
            title: '⚠️ Deactivate Slot?',
            html: `
                <div class="text-left">
                    <p class="text-sm text-gray-600 mb-2">Position: <strong>${positionCode}</strong></p>
                    <p class="text-sm text-gray-600 mb-4">Current: <strong>${fullName}</strong></p>
                    <p class="text-sm text-red-600">This will make the slot <strong>VACANT</strong>. The employee will be unassigned.</p>
                </div>
            `,
            icon: 'warning',
            showCancelButton: true,
            confirmButtonText: 'Yes, Make VACANT',
            cancelButtonText: 'Cancel',
            confirmButtonColor: '#f97316'
        });

        if (!result.isConfirmed) return;

        try {
            await SalesmanAPI.deactivate(positionCode);

            await Swal.fire({
                icon: 'success',
                title: 'Success!',
                text: 'Slot disabled successfully.',
                timer: 2000
            });

            if (typeof window.loadSalesmanList === 'function') {
                window.loadSalesmanList();
            }

        } catch (error) {
            Swal.fire({
                icon: 'error',
                title: 'Failed',
                text: error.message
            });
        }
    }
};
