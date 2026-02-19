/**
 * Matrix View Module
 * Encapsulates logic for Matrix Visualization (Sales & Kelurahan).
 */

import { getSalesDisplayName } from '../utils.js';

export const MatrixView = {
    /**
     * Toggles visibility of rows grouped by a parent ID.
     * @param {string} id - The parent row ID.
     */
    toggleRowVisibility(id) {
        const rows = document.querySelectorAll(`[data-parent="${id}"]`);
        rows.forEach(row => {
            row.classList.toggle('hidden');
        });

        const header = document.querySelector(`[data-row-id="${id}"]`);
        if (header) {
            const icon = header.querySelector('i');
            if (header.classList.contains('expanded')) {
                header.classList.remove('expanded');
                if (icon) icon.style.transform = 'rotate(0deg)';
            } else {
                header.classList.add('expanded');
                if (icon) icon.style.transform = 'rotate(90deg)';
            }
        }
    },

    /**
     * Toggles detailed sales view (Kecamatan breakdown).
     * @param {string} salesId - The detail row ID.
     */
    toggleSalesDetail(salesId) {
        const detailRow = document.getElementById(`detail-${salesId}`);
        const icon = document.getElementById(`icon-${salesId}`);

        if (!detailRow || !icon) return;

        const isHidden = detailRow.classList.contains('hidden');

        if (isHidden) {
            detailRow.classList.remove('hidden');
            icon.classList.replace('fa-chevron-down', 'fa-chevron-up');
        } else {
            detailRow.classList.add('hidden');
            icon.classList.replace('fa-chevron-up', 'fa-chevron-down');
        }
    },

    /**
     * Toggles detailed Kecamatan view (Kelurahan breakdown).
     * @param {string} kecId - The kecamatan ID.
     */
    toggleKecamatanDetail(kecId) {
        const detailRows = document.querySelectorAll(`[data-kecamatan="${kecId}"]`);
        const icon = document.getElementById(`kec-icon-${kecId}`);

        if (!icon) return;

        const isHidden = detailRows[0]?.classList.contains('hidden');

        detailRows.forEach(row => {
            if (isHidden) {
                row.classList.remove('hidden');
            } else {
                row.classList.add('hidden');
            }
        });

        if (isHidden) {
            icon.classList.replace('fa-chevron-down', 'fa-chevron-up');
        } else {
            icon.classList.replace('fa-chevron-up', 'fa-chevron-down');
        }
    },

    /**
     * Switches between Sales Matrix and Kelurahan Matrix views.
     * @param {string} view - 'sales' or 'kelurahan'.
     */
    switchView(view) {
        const salesView = document.getElementById('matrix-sales-view');
        const kelurahanView = document.getElementById('matrix-kelurahan-view');
        const btnSales = document.getElementById('btn-matrix-sales');
        const btnKelurahan = document.getElementById('btn-matrix-kelurahan');

        // Safety check if elements exist (might be absent in some sub-pages)
        if (!salesView || !kelurahanView || !btnSales || !btnKelurahan) return;

        if (view === 'kelurahan') {
            salesView.classList.add('hidden');
            kelurahanView.classList.remove('hidden');
            btnSales.classList.replace('border-blue-500', 'text-gray-500');
            btnSales.classList.remove('border-b-2', 'text-blue-600');
            btnKelurahan.classList.add('border-b-2', 'border-blue-500', 'text-blue-600');
            btnKelurahan.classList.remove('text-gray-500');
            this.renderKelurahanMatrix();
        } else {
            salesView.classList.remove('hidden');
            kelurahanView.classList.add('hidden');
            btnKelurahan.classList.replace('border-blue-500', 'text-gray-500');
            btnKelurahan.classList.remove('border-b-2', 'text-blue-600');
            btnSales.classList.add('border-b-2', 'border-blue-500', 'text-blue-600');
            btnSales.classList.remove('text-gray-500');
            this.render(window.globalData);
        }
    },

    /**
     * Renders the Sales Matrix.
     * @param {Array} data - The dataset to render.
     */
    render(data = window.globalData) {
        const tb = document.getElementById('matrix-container');
        const tbStand = document.getElementById('matrix-container-standalone');
        const tbBulk = document.getElementById('matrix-container-bulk');

        // Allow rendering to multiple containers if present
        if (!data || !data.length) {
            const empty = '<p class="text-center text-gray-400">No Data</p>';
            if (tb) tb.innerHTML = empty;
            if (tbStand) tbStand.innerHTML = empty;
            if (tbBulk) tbBulk.innerHTML = empty;
            return;
        }

        const filtered = data; // Assumes data is already filtered/processed if needed
        const days = ['Senin', 'Selasa', 'Rabu', 'Kamis', 'Jumat', 'Sabtu'];
        const M = {}, R = {};

        // 1. Aggregate Detail to M
        filtered.forEach(r => {
            let cycleSlot = (r.Visit_Ganjil && r.Visit_Genap) ? 'Weekly' : (r.Visit_Ganjil ? 'Ganjil' : 'Genap');
            const salesCycleKey = `${r.Sales_Name} (${cycleSlot})`;
            const kelurahan = r.kelurahan || '';
            const kecamatan = r.kecamatan || '';

            if (!M[r.role_type]) M[r.role_type] = {};
            if (!M[r.role_type][salesCycleKey]) {
                const initialDays = {};
                days.forEach(d => { initialDays[d] = { count: 0, kelurahan_counts: {}, kecamatan_counts: {} }; });
                M[r.role_type][salesCycleKey] = { total: 0, days: initialDays };
            }

            if (M[r.role_type][salesCycleKey].days[r.Hari]) {
                M[r.role_type][salesCycleKey].days[r.Hari].count++;

                // Kelurahan counts
                if (kelurahan && kelurahan !== 'UNKNOWN') {
                    const kCounts = M[r.role_type][salesCycleKey].days[r.Hari].kelurahan_counts;
                    kCounts[kelurahan] = (kCounts[kelurahan] || 0) + 1;
                }

                // Kecamatan counts
                if (kecamatan && kecamatan !== 'UNKNOWN') {
                    const kecCounts = M[r.role_type][salesCycleKey].days[r.Hari].kecamatan_counts;
                    kecCounts[kecamatan] = (kecCounts[kecamatan] || 0) + 1;
                }

                M[r.role_type][salesCycleKey].total++;
            }
        });

        // 2. Re-aggregate to R
        Object.entries(M).forEach(([role, cycleData]) => {
            Object.entries(cycleData).forEach(([sKey, data]) => {
                const slotCode = sKey.split('(')[0].trim();
                const cleanName = getSalesDisplayName(slotCode);

                if (!R[role]) R[role] = {};
                if (!R[role][cleanName]) {
                    const initialDays = {};
                    days.forEach(d => { initialDays[d] = { count: 0, kelurahan_counts: {}, kecamatan_counts: {} }; });
                    R[role][cleanName] = { total: 0, days: initialDays, cycles: {} };
                }

                R[role][cleanName].total += data.total;
                days.forEach(d => {
                    R[role][cleanName].days[d].count += data.days[d].count;

                    Object.entries(data.days[d].kelurahan_counts).forEach(([kel, count]) => {
                        R[role][cleanName].days[d].kelurahan_counts[kel] = (R[role][cleanName].days[d].kelurahan_counts[kel] || 0) + count;
                    });

                    Object.entries(data.days[d].kecamatan_counts).forEach(([kec, count]) => {
                        R[role][cleanName].days[d].kecamatan_counts[kec] = (R[role][cleanName].days[d].kecamatan_counts[kec] || 0) + count;
                    });
                });
                R[role][cleanName].cycles[sKey] = data;
            });
        });

        let h = '<table class="matrix-table sales-matrix"><thead><tr><th rowspan="2" colspan="2">Salesman/Pekan</th><th colspan="6">Visits per Day</th><th rowspan="2">Total</th></tr><tr><th>Sn</th><th>Sl</th><th>Rb</th><th>Km</th><th>Jm</th><th>Sb</th></tr></thead><tbody>';
        let grandTotalAll = 0;

        // 3. Render Loop
        Object.entries(R).forEach(([role, salesData]) => {
            const roleId = 'role_' + role.replace(/[^a-zA-Z0-9]/g, '');
            const roleTotal = Object.values(salesData).reduce((s, d) => s + d.total, 0);

            // Level 1: Role Header
            h += `<tr data-row-id="${roleId}" onclick="toggleRowVisibility('${roleId}')" class="bg-role-header font-bold collapsible-header expanded"><td colspan="8" class="text-left"><i class="fas fa-angle-right mr-2"></i>${role} Total</td><td>${roleTotal}</td></tr>`;

            const sortedSalesKeys = Object.keys(salesData).sort((a, b) => a.localeCompare(b, undefined, { numeric: true, sensitivity: 'base' }));

            sortedSalesKeys.forEach(sName => {
                const sData = salesData[sName];
                const sId = roleId + '_' + sName.replace(/[^a-zA-Z0-9]/g, '');

                // Level 2: Sales Rep Header (Total)
                h += `<tr class="bg-sales-header" data-parent="${roleId}"><td colspan="2" class="text-left pl-4 font-bold align-top" style="white-space:nowrap;">${sName}</td>`;

                days.forEach(d => {
                    const count = sData.days[d].count;
                    const cellContent = count > 0 ? `<span class="font-bold text-sm">${count}</span>` : '-';
                    h += `<td class="align-top">${cellContent}</td>`;
                });
                h += `<td class="font-bold align-top">${sData.total}</td></tr>`;

                // Level 3: Cycle Detail
                const sortedCycleKeys = Object.keys(sData.cycles).sort((a, b) => {
                    if (a.includes('Weekly')) return -1;
                    if (b.includes('Weekly')) return 1;
                    return a.localeCompare(b);
                });

                sortedCycleKeys.forEach(cKey => {
                    const cData = sData.cycles[cKey];
                    const cycleName = cKey.split('(').pop().replace(')', '').trim();
                    const detailId = sId + '_' + cycleName.replace(/[^a-zA-Z0-9]/g, '');

                    // Main Row: Show Kecamatan (Collapsed)
                    h += `<tr class="bg-cycle-row cursor-pointer hover:bg-blue-50" data-parent="${roleId}" onclick="toggleSalesDetail('${detailId}')">`;
                    h += `<td class="text-left pl-8 text-gray-500 align-top" style="white-space:nowrap;"><i id="icon-${detailId}" class="fas fa-chevron-down text-xs mr-1"></i>${cycleName}</td>`;
                    h += `<td class="text-[10px] text-gray-400">Per Kec</td>`;

                    days.forEach(d => {
                        const kecEntries = Object.entries(cData.days[d].kecamatan_counts).sort((a, b) => b[1] - a[1]);
                        let kecText = '';
                        if (kecEntries.length > 0) {
                            kecText = kecEntries.map(([k, c]) => {
                                const shortK = k.length > 12 ? k.substring(0, 10) + '..' : k;
                                return `${shortK}(${c})`;
                            }).join('<br>');
                        }
                        const cellContent = kecText || '-';
                        h += `<td class="align-top text-[10px] text-gray-700 leading-tight font-semibold">${cellContent}</td>`;
                    });
                    h += `<td class="align-top text-xs text-gray-600 font-bold">${cData.total}</td></tr>`;

                    // Detail Row: Show Kelurahan (Expandable)
                    h += `<tr id="detail-${detailId}" class="bg-blue-50 hidden" data-parent="${roleId}">`;
                    h += `<td class="text-left pl-12 text-[9px] text-gray-400 italic">└ Detail Kel</td>`;
                    h += `<td></td>`;

                    days.forEach(d => {
                        const kelEntries = Object.entries(cData.days[d].kelurahan_counts).sort((a, b) => b[1] - a[1]);
                        let kelText = '';
                        if (kelEntries.length > 0) {
                            kelText = kelEntries.map(([k, c]) => {
                                const shortK = k.length > 12 ? k.substring(0, 10) + '..' : k;
                                return `${shortK}(${c})`;
                            }).join('<br>');
                        }
                        const cellContent = kelText || '-';
                        h += `<td class="align-top text-[9px] text-gray-500 leading-tight">${cellContent}</td>`;
                    });
                    h += `<td class="align-top text-[10px] text-gray-400">${cData.total}</td></tr>`;
                });
            });

            grandTotalAll += roleTotal;
        });

        // Grand Total
        const getTotalForDay = (d) => Object.values(R).reduce((sum, data) => sum + Object.values(data).reduce((s, repData) => s + repData.days[d].count, 0), 0) || 0;

        h += `<tr class="bg-slate-800 text-white font-extrabold">
                <td colspan="2">GRAND TOTAL</td>
                <td>${getTotalForDay('Senin')}</td>
                <td>${getTotalForDay('Selasa')}</td>
                <td>${getTotalForDay('Rabu')}</td>
                <td>${getTotalForDay('Kamis')}</td>
                <td>${getTotalForDay('Jumat')}</td>
                <td>${getTotalForDay('Sabtu')}</td>
                <td>${grandTotalAll}</td></tr>`;

        h += '</tbody></table>';

        if (tb) tb.innerHTML = h;
        if (tbStand) tbStand.innerHTML = h;
        if (tbBulk) tbBulk.innerHTML = h;
    },

    /**
     * Renders the Kelurahan Matrix.
     * @param {Array} data - The dataset to render.
     */
    renderKelurahanMatrix(data = window.globalData) {
        const container = document.getElementById('kelurahan-matrix-container');
        const containerWrapper = document.getElementById('matrix-container-wrapper');
        const targetDiv = containerWrapper ? containerWrapper.querySelector('#matrix-container') : container;

        if (!data || !data.length) {
            if (targetDiv) targetDiv.innerHTML = '<p class="text-center text-gray-400">No Data</p>';
            return;
        }

        const roleFilter = document.getElementById('kelurahan_role_filter');
        if (roleFilter && roleFilter.options.length <= 1) {
            const roles = new Set(data.map(r => r.role_type));
            Array.from(roles).sort().forEach(r => roleFilter.add(new Option(r, r)));
        }
        const filterRole = roleFilter ? roleFilter.value : 'All';

        let filtered = data.filter(r => filterRole === 'All' || r.role_type === filterRole);

        const roles = Array.from(new Set(filtered.map(r => r.role_type))).sort();

        const dataByKecamatan = {};

        filtered.forEach(r => {
            const kec = r.kecamatan || 'UNKNOWN';
            const kel = r.kelurahan || 'UNKNOWN';

            if (!dataByKecamatan[kec]) {
                dataByKecamatan[kec] = { kelurahans: {}, totalToko: 0, aggregate: {} };
                roles.forEach(role => dataByKecamatan[kec].aggregate[role] = new Set());
            }

            if (!dataByKecamatan[kec].kelurahans[kel]) {
                dataByKecamatan[kec].kelurahans[kel] = {};
                roles.forEach(role => dataByKecamatan[kec].kelurahans[kel][role] = []);
            }

            dataByKecamatan[kec].totalToko++;
        });

        const counts = {};
        filtered.forEach(r => {
            const k = `${r.kecamatan}_${r.kelurahan}_${r.role_type}_${getSalesDisplayName(r.Sales_Name)}`;
            counts[k] = (counts[k] || 0) + 1;
        });

        Object.entries(counts).forEach(([key, count]) => {
            const parts = key.split('_');
            const kec = parts[0];
            const kel = parts[1];
            const role = parts[2];
            const sales = parts.slice(3).join('_');

            if (dataByKecamatan[kec]?.kelurahans[kel]?.[role]) {
                dataByKecamatan[kec].kelurahans[kel][role].push(`${sales}(${count})`);
                dataByKecamatan[kec].aggregate[role].add(sales);
            }
        });

        const sortedKecamatan = Object.keys(dataByKecamatan).sort();

        let h = '<table class="matrix-table kelurahan-matrix"><thead><tr><th style="text-align:left; width:20%;">Kecamatan</th>';
        roles.forEach(r => h += `<th>${r}</th>`);
        h += '<th style="width:12%;">Info</th></tr></thead><tbody>';

        sortedKecamatan.forEach(kec => {
            const kecData = dataByKecamatan[kec];
            const kecId = kec.replace(/[^a-zA-Z0-9]/g, '');
            const kelCount = Object.keys(kecData.kelurahans).length;
            const tokoCount = kecData.totalToko;

            // Collapsed Row: Kecamatan Summary
            h += `<tr class="bg-gray-100 font-bold cursor-pointer hover:bg-blue-100" onclick="toggleKecamatanDetail('${kecId}')">`;
            h += `<td style="text-align:left;"><i id="kec-icon-${kecId}" class="fas fa-chevron-down text-xs mr-2"></i>${kec}<br><span class="text-xs text-gray-500 font-normal">(${kelCount} kel, ${tokoCount} toko)</span></td>`;

            roles.forEach(role => {
                const salesList = Array.from(kecData.aggregate[role]).sort();
                const content = salesList.length > 0 ? salesList.join('<br>') : '-';
                h += `<td style="vertical-align:top; font-weight:600; color:#1e40af; white-space:normal; word-wrap:break-word;">${content}</td>`;
            });

            h += `<td class="text-xs text-gray-600 font-normal">${kelCount} kel<br>${tokoCount} toko</td>`;
            h += '</tr>';

            // Expanded Rows: Kelurahan Detail
            const sortedKelurahans = Object.keys(kecData.kelurahans).sort();

            sortedKelurahans.forEach(kel => {
                const kelData = kecData.kelurahans[kel];

                h += `<tr class="bg-blue-50 hidden" data-kecamatan="${kecId}">`;
                h += `<td style="text-align:left; padding-left:2rem; font-size:11px; color:#64748b;">└ ${kel}</td>`;

                roles.forEach(role => {
                    const content = kelData[role].length > 0 ? kelData[role].join('<br>') : '-';
                    h += `<td style="vertical-align:top; font-size:11px; color:#475569;">${content}</td>`;
                });

                h += '<td class="text-xs text-gray-400"></td>';
                h += '</tr>';
            });
        });

        h += '</tbody></table>';

        if (targetDiv) targetDiv.innerHTML = h;
        if (document.getElementById('matrix-container-standalone')) document.getElementById('matrix-container-standalone').innerHTML = h;
    },

    exportToExcel() {
        if (!window.globalData.length) {
            if (typeof Swal !== 'undefined') Swal.fire('Info', 'Data kosong', 'info');
            return;
        }
        if (typeof XLSX === 'undefined') {
            if (typeof Swal !== 'undefined') Swal.fire('Error', 'Library XLSX belum dimuat', 'error');
            return;
        }

        const ws = XLSX.utils.json_to_sheet(window.globalData.map(r => ({
            Customer: r.customer_name,
            Code: r.customer_code,
            Role: r.role_type,
            Sales: getSalesDisplayName(r.Sales_Name),
            Day: r.Hari,
            Cycle: (r.Visit_Ganjil && r.Visit_Genap) ? 'Weekly' : (r.Visit_Ganjil ? 'Ganjil' : 'Genap'),
            Seq: r.Urutan_Ganjil,
            Kelurahan: r.kelurahan,
            Kecamatan: r.kecamatan
        })));
        const wb = XLSX.utils.book_new();
        XLSX.utils.book_append_sheet(wb, ws, "Rute");
        XLSX.writeFile(wb, "Rute.xlsx");
    }
};

// GLOBAL OVERRIDES FOR BACKWARD COMPATIBILITY
window.renderMatrix = (data) => MatrixView.render(data);
window.renderKelurahanMatrix = (data) => MatrixView.renderKelurahanMatrix(data);
window.switchMatrixView = (view) => MatrixView.switchView(view);
window.toggleRowVisibility = (id) => MatrixView.toggleRowVisibility(id);
window.toggleSalesDetail = (id) => MatrixView.toggleSalesDetail(id);
window.toggleKecamatanDetail = (id) => MatrixView.toggleKecamatanDetail(id);
window.exportToExcel = () => MatrixView.exportToExcel();

console.log('[MATRIX VIEW] Module loaded and globals mapped.');
