/**
 * Customer View Module
 * Handles UI interactions for Customer/Store Management (Lists, Summaries).
 * 
 * Dependencies:
 * - api.js for fetching data
 * - utils (escapeHtml) - integrated locally for independence
 */

import { authenticatedFetch } from '../api.js';
import { State } from '../state.js';

/**
 * Escapes HTML special characters to prevent XSS attacks.
 */
function escapeHtml(text) {
    if (!text) return text;
    return String(text)
        .replace(/&/g, "&amp;")
        .replace(/</g, "&lt;")
        .replace(/>/g, "&gt;")
        .replace(/"/g, "&quot;")
        .replace(/'/g, "&#039;");
}

export const CustomerView = {
    // Internal state for pagination
    state: {
        currentPage: 1,
        pageSize: 20,
        pagination: {}
    },

    /**
     * Load Customer List with Pagination
     */
    loadList: async (page = 1) => {
        console.log('[CUSTOMER-VIEW] loadList called, page:', page);

        try {
            const depoId = State.getDepo();

            // Validation: depo_id must be specific, not null or "ALL"
            if (!depoId || depoId === '' || depoId === 'ALL') {
                console.log('[CUSTOMER-VIEW] Depo not selected or ALL, clearing table');
                CustomerView.renderEmpty('Pilih depo terlebih dahulu dari header');
                return;
            }

            console.log('[CUSTOMER-VIEW] Loading customers for depo:', depoId, 'page:', page);

            // Calculate offset
            const offset = (page - 1) * CustomerView.state.pageSize;
            const query = `depo_id=${depoId}&limit=${CustomerView.state.pageSize}&offset=${offset}`;

            const response = await authenticatedFetch(`/api/stores?${query}`);
            const data = await response.json();

            if (data.status === 'success' && data.stores) {
                CustomerView.state.pagination = data.pagination;
                CustomerView.state.currentPage = page;
                CustomerView.renderTable(data.stores, data.pagination);

                // Load summary on first page only
                if (page === 1) {
                    CustomerView.loadSummary(depoId);
                }
            } else {
                CustomerView.renderTable([], {});
            }

        } catch (error) {
            console.error('[CUSTOMER-VIEW] Failed to load customers:', error);
            CustomerView.renderError('Failed to load customer data');
        }
    },

    /**
     * Render the table rows
     */
    renderTable: (stores, pagination) => {
        const tbody = document.getElementById('customer-table-body');
        if (!tbody) return;

        if (!stores || stores.length === 0) {
            CustomerView.renderEmpty('No customers found');
            CustomerView.renderPagination({});
            return;
        }

        // Update summary text
        const summaryEl = document.getElementById('customer-summary');
        if (summaryEl) {
            const page = pagination.page || 1;
            const totalPages = pagination.total_pages || 1;
            if (typeof pagination.total === 'number' && typeof pagination.total_pages === 'number') {
                summaryEl.textContent = `Total: ${pagination.total} customers | Page ${page}/${totalPages}`;
            } else {
                const hasMore = !!pagination.has_more;
                summaryEl.textContent = `Page ${page}${hasMore ? ' (more available)' : ''}`;
            }
        }

        // Render table Rows
        const html = stores.map(store => `
            <tr class="hover:bg-gray-50" data-customer-code="${escapeHtml(store.customer_code)}">
                <td class="px-2 py-1.5 font-mono text-xs font-medium text-gray-900">${escapeHtml(store.customer_code) || '-'}</td>
                <td class="px-2 py-1.5 text-gray-900">${escapeHtml(store.store_name) || '-'}</td>
                <td class="px-2 py-1.5 text-gray-700">${escapeHtml(store.div_sls) || '-'}</td>
                <td class="px-2 py-1.5 text-gray-700">${escapeHtml(store.city) || '-'}</td>
                <td class="px-2 py-1.5 text-gray-700">${escapeHtml(store.kecamatan) || '-'}</td>
                <td class="px-2 py-1.5 text-gray-700">${escapeHtml(store.kelurahan) || '-'}</td>
                <td class="px-2 py-1.5 text-gray-700 font-mono text-xs">${store.longitude ? parseFloat(store.longitude).toFixed(6) : '-'}</td>
                <td class="px-2 py-1.5 text-gray-700 font-mono text-xs">${store.latitude ? parseFloat(store.latitude).toFixed(6) : '-'}</td>
            </tr>
        `).join('');

        tbody.innerHTML = html;
        CustomerView.renderPagination(pagination);
    },

    /**
     * Render Pagination Controls
     */
    renderPagination: (pagination = {}) => {
        const paginationEl = document.getElementById('customer-pagination');
        if (!paginationEl) return;

        const page = pagination.page || 1;
        const totalPages = pagination.total_pages;
        const hasMore = !!pagination.has_more;

        let html = '<div class="flex justify-center gap-2 mt-4">';

        // Simple Pagination (if total unknown)
        if (typeof totalPages !== 'number' || totalPages <= 1) {
            if (page > 1) {
                html += `<button onclick="window.loadCustomerList(${page - 1})" class="px-3 py-1 bg-gray-200 hover:bg-gray-300 rounded text-xs">← Previous</button>`;
            }
            if (hasMore) {
                html += `<button onclick="window.loadCustomerList(${page + 1})" class="px-3 py-1 bg-gray-200 hover:bg-gray-300 rounded text-xs">Next →</button>`;
            }
            html += '</div>';
            paginationEl.innerHTML = (page > 1 || hasMore) ? html : '';
            return;
        }

        // Full Pagination
        if (page > 1) {
            html += `<button onclick="window.loadCustomerList(${page - 1})" class="px-3 py-1 bg-gray-200 hover:bg-gray-300 rounded text-xs">← Previous</button>`;
        }

        // Max 5 buttons logic simplified for brevity
        const start = Math.max(1, page - 2);
        const end = Math.min(totalPages, page + 2);

        if (start > 1) html += `<button onclick="window.loadCustomerList(1)" class="px-3 py-1 bg-gray-200 hover:bg-gray-300 rounded text-xs">1</button><span class="px-2">...</span>`;

        for (let i = start; i <= end; i++) {
            if (i === page) {
                html += `<button class="px-3 py-1 bg-blue-600 text-white rounded text-xs">${i}</button>`;
            } else {
                html += `<button onclick="window.loadCustomerList(${i})" class="px-3 py-1 bg-gray-200 hover:bg-gray-300 rounded text-xs">${i}</button>`;
            }
        }

        if (end < totalPages) html += `<span class="px-2">...</span><button onclick="window.loadCustomerList(${totalPages})" class="px-3 py-1 bg-gray-200 hover:bg-gray-300 rounded text-xs">${totalPages}</button>`;

        if (page < totalPages) {
            html += `<button onclick="window.loadCustomerList(${page + 1})" class="px-3 py-1 bg-gray-200 hover:bg-gray-300 rounded text-xs">Next →</button>`;
        }

        html += '</div>';
        paginationEl.innerHTML = html;
    },

    loadSummary: async (depoId) => {
        try {
            const response = await authenticatedFetch(`/api/stores/summary?depo_id=${depoId}`);
            const data = await response.json();

            if (data.status === 'success' && data.summary) {
                // We reuse the existing rendering logic if it was purely visual, 
                // but for now let's minimal implementation or re-use legacy render if simple
                console.log('[CUSTOMER-VIEW] Summary loaded:', data.summary.total_stores);
                // TODO: implement renderSummary logic here or ensuring the DOM elements exist
            }
        } catch (error) {
            console.error('[CUSTOMER-VIEW] Failed to load summary:', error);
        }
    },

    renderEmpty: (message) => {
        const tbody = document.getElementById('customer-table-body');
        if (tbody) tbody.innerHTML = `<tr><td colspan="8" class="text-center text-gray-500">${message}</td></tr>`;
    },

    renderError: (message) => {
        const tbody = document.getElementById('customer-table-body');
        if (tbody) tbody.innerHTML = `<tr><td colspan="8" class="px-2 py-3 text-center text-red-500 text-xs">${message}</td></tr>`;
    }
};
