/**
 * App Launcher View Module
 * Handles loading and rendering of available applications from the portal.
 */

import { authenticatedFetch } from '../api.js';

export const AppLauncherView = {
    // Icon mapping for applications
    iconMap: {
        'fas fa-users': 'fas fa-users',
        'fas fa-route': 'fas fa-route',
        'fas fa-mobile-alt': 'fas fa-mobile-alt',
        'fas fa-chart-line': 'fas fa-chart-line',
        'fas fa-cog': 'fas fa-cog',
        'default': 'fas fa-cube'
    },

    /**
     * Loads available apps from the backend.
     */
    async loadApps() {
        // Clear existing, show loading
        const container = document.getElementById('apps-container');
        if (container) {
            container.innerHTML = `
                <div class="col-span-full text-center py-12">
                    <div class="inline-block animate-spin rounded-full h-8 w-8 border-b-2 border-zinc-900"></div>
                    <p class="mt-2 text-zinc-600">Memuat aplikasi...</p>
                </div>
            `;
        }

        try {
            // Check auth token first (auth global is loaded via script tag but we can check token)
            // Ideally we rely on authenticatedFetch throwing if unauthorized
            // But portal page does explicit check.

            const response = await authenticatedFetch('/api/portal/apps');
            const data = await response.json();

            if (!data.apps || data.apps.length === 0) {
                this.renderEmpty();
                return;
            }

            // Auto-redirect if only 1 app (seamless experience)
            if (data.apps.length === 1 && data.apps[0].url) {
                setTimeout(() => {
                    window.location.href = data.apps[0].url;
                }, 500);
                return;
            }

            this.render(data.apps);

        } catch (error) {
            console.error('[PORTAL] Failed to load apps:', error);
            if (typeof Swal !== 'undefined') {
                Swal.fire({
                    icon: 'error',
                    title: 'Gagal Memuat Aplikasi',
                    text: 'Terjadi kesalahan saat memuat daftar aplikasi.',
                    confirmButtonColor: '#18181b'
                });
            }
        }
    },

    /**
     * Renders empty state
     */
    renderEmpty() {
        const container = document.getElementById('apps-container');
        if (!container) return;

        container.innerHTML = `
            <div class="col-span-full">
                <div class="bg-white rounded-2xl border border-zinc-200 p-8 text-center">
                    <i class="fas fa-exclamation-triangle text-5xl text-zinc-400 mb-4"></i>
                    <h3 class="text-xl font-bold text-zinc-900 mb-2">Tidak ada aplikasi tersedia</h3>
                    <p class="text-zinc-600 mb-4">Tidak ada aplikasi yang dapat diakses untuk role Anda saat ini.</p>
                    <button 
                        onclick="auth.logout()" 
                        class="rounded-2xl bg-zinc-900 text-white px-6 py-2 hover:bg-zinc-800 transition"
                    >
                        Kembali ke Login
                    </button>
                </div>
            </div>
        `;
    },

    /**
     * Renders the list of apps.
     * @param {Array} apps 
     */
    render(apps) {
        const container = document.getElementById('apps-container');
        if (!container) return;

        container.innerHTML = apps.map((app, index) => {
            const icon = app.icon || this.iconMap.default;
            const description = app.description || 'Akses aplikasi';

            return `
                <div class="app-card bg-white rounded-2xl border border-zinc-200 p-6 fade-in hover:border-zinc-300" 
                     style="animation-delay: ${index * 0.1}s"
                     onclick="window.location.href='${app.url}'">
                    <div class="text-center">
                        <div class="inline-flex items-center justify-center w-16 h-16 bg-gradient-to-br from-zinc-900 to-zinc-700 rounded-2xl mb-4">
                            <i class="${icon} text-2xl text-white"></i>
                        </div>
                        <h3 class="text-xl font-bold text-zinc-900 mb-2">${app.name}</h3>
                        <p class="text-zinc-600 text-sm mb-4 min-h-[40px]">${description}</p>
                        <div class="inline-flex items-center gap-2 text-zinc-900 font-semibold text-sm bg-zinc-100 px-4 py-2 rounded-xl">
                            <span>Buka Aplikasi</span>
                            <i class="fas fa-arrow-right"></i>
                        </div>
                    </div>
                </div>
            `;
        }).join('');
    }
};
