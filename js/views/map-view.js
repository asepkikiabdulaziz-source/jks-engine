/**
 * Map View Module
 * Handles Leaflet map interactions, Gap Analysis, and Map Filtering.
 * Extracted from map-view.js (Legacy)
 */

import { authenticatedFetch } from '../api.js';
import { State } from '../state.js';
import { fetchRoadGeometryForGroups } from '../services/routing.js';

// Module State
let map = null;
let boundaryLayer = null;
let gapAnalysisLayer = null;
let gapDepoMarkers = [];
let mapFilters = {
    role: [],
    sales: [],
    hari: [],
    pekan: [],
    kecamatan: [],
    kelurahan: []
};
let isGapModeActive = false;
let gapModeFirstRender = true;
let mapInitialRender = true;

// Constants
const TILE_LAYER_URL = 'https://{s}.basemaps.cartocdn.com/light_all/{z}/{x}/{y}{r}.png';

// Helpers
function escapeHtml(text) {
    if (!text) return text;
    return String(text)
        .replace(/&/g, "&amp;")
        .replace(/</g, "&lt;")
        .replace(/>/g, "&gt;")
        .replace(/"/g, "&quot;")
        .replace(/'/g, "&#039;");
}

function normalizeKelurahanName(name) {
    return String(name || '').trim().toUpperCase();
}

function checkIfOptimized(data) {
    if (!data || data.length === 0) return false;
    const sampleSize = Math.min(20, data.length);
    const sample = data.slice(0, sampleSize);
    return sample.some(r => r.Urutan_Ganjil || r.Urutan_Genap);
}

function getOrderNumber(row, pekanFilter) {
    const filterArray = Array.isArray(pekanFilter) ? pekanFilter : [pekanFilter];
    if (filterArray.includes('genap') && !filterArray.includes('ganjil')) return row.Urutan_Genap || 0;
    if (filterArray.includes('ganjil') && !filterArray.includes('genap')) return row.Urutan_Ganjil || 0;
    return row.Urutan_Ganjil || row.Urutan_Genap || 0;
}

function getColor(key) {
    if (typeof window.getColor === 'function') return window.getColor(key);
    // Fallback: palette sama dengan utils.js untuk konsistensi
    const colors = ['#ef4444', '#3b82f6', '#10b981', '#f59e0b', '#8b5cf6', '#ec4899', '#14b8a6', '#f97316', '#6366f1', '#84cc16', '#e11d48', '#0ea5e9', '#22c55e', '#eab308', '#a855f7', '#f43f5e', '#06b6d4', '#4ade80', '#fbbf24', '#78716c', '#dc2626', '#2563eb', '#059669', '#d97706', '#7c3aed'];
    let hash = 0;
    for (let i = 0; i < key.length; i++) hash = key.charCodeAt(i) + ((hash << 5) - hash);
    return colors[Math.abs(hash) % colors.length];
}

function getCleanSalesName(name) {
    if (typeof window.getCleanSalesName === 'function') return window.getCleanSalesName(name);
    return name || '';
}

function getSalesDisplayName(name) {
    if (typeof window.getSalesDisplayName === 'function') return window.getSalesDisplayName(name);
    return name || '';
}

// Side List Variables
let selectedStoreIndex = null;
let currentSidebarData = [];

export const MapView = {
    init: async () => {
        if (map !== null) {
            console.log('[MAP-VIEW] Map already initialized');
            return;
        }

        // Check if Leaflet is loaded
        if (typeof L === 'undefined') {
            console.error('[MAP-VIEW] Leaflet library not loaded! Waiting...');
            // Wait for Leaflet to load
            let attempts = 0;
            while (typeof L === 'undefined' && attempts < 50) {
                await new Promise(resolve => setTimeout(resolve, 100));
                attempts++;
            }
            if (typeof L === 'undefined') {
                throw new Error('Leaflet library failed to load after 5 seconds');
            }
        }

        // Check if map container exists
        const mapContainer = document.getElementById('map');
        if (!mapContainer) {
            throw new Error('Map container #map not found in DOM');
        }

        console.log('[MAP-VIEW] Initializing Map...');
        console.log('[MAP-VIEW] Map container dimensions:', {
            width: mapContainer.offsetWidth,
            height: mapContainer.offsetHeight,
            visible: mapContainer.offsetParent !== null
        });

        map = L.map('map').setView([-6.9, 107.6], 10);

        // Expose global map for legacy compatibility
        window.map = map;

        L.tileLayer(TILE_LAYER_URL).addTo(map);
        
        console.log('[MAP-VIEW] Map initialized successfully');

        map.getPane('mapPane').style.zIndex = 0;

        // Persistent Layer Group
        window.mainMarkersLayer = L.layerGroup().addTo(map);
        window.routeLinesLayer = L.layerGroup().addTo(map);
        map.getPane('markerPane').style.zIndex = 650;

        // Ensure map container has proper height
        if (mapContainer.offsetHeight < 100) {
            console.warn('[MAP-VIEW] Map container height is too small:', mapContainer.offsetHeight);
            // Try to set minimum height
            mapContainer.style.minHeight = '400px';
            // Force resize after a short delay
            setTimeout(() => {
                if (map) map.invalidateSize();
            }, 100);
        }

        const resizeObserver = new ResizeObserver(() => {
            if (map) map.invalidateSize({ animate: false });
        });
        const mapEl = document.getElementById('map');
        if (mapEl) resizeObserver.observe(mapEl);

        map.on('click', function (e) {
            if (e.originalEvent.target.classList.contains('leaflet-container') ||
                e.originalEvent.target.classList.contains('leaflet-tile-pane') ||
                e.originalEvent.target.tagName === 'IMG') {

                if (selectedStoreIndex !== null) {
                    selectedStoreIndex = null;
                    document.querySelectorAll('.store-card').forEach(c => c.classList.remove('selected', 'dimmed'));
                }
            }
        });
    },

    loadBoundaries: async (level = 'kelurahan') => {
        if (!map) return;
        const depoId = State.getDepo();
        if (!depoId || depoId === 'ALL') return;

        if (boundaryLayer) {
            map.removeLayer(boundaryLayer);
            boundaryLayer = null;
        }

        const checkbox = document.getElementById('show_boundaries');
        if (checkbox && !checkbox.checked) return;

        try {
            console.log('[MAP-VIEW] Loading boundaries for:', depoId);
            const res = await authenticatedFetch(`/api/get-boundaries?depo_id=${depoId}&level=${level}`);
            if (!res.ok) throw new Error(`API Error ${res.status}`);

            const geojson = await res.json();

            if (geojson.features && geojson.features.length > 0) {
                boundaryLayer = L.geoJSON(geojson, {
                    style: {
                        color: '#dc2626',
                        weight: 2,
                        opacity: 0.8,
                        dashArray: '5, 5',
                        fillOpacity: 0
                    }
                }).addTo(map);
                boundaryLayer.bringToBack();
            }
        } catch (err) {
            console.error('[MAP-VIEW] Failed to load boundaries:', err);
        }
    },

    toggleBoundaries: () => {
        const checkbox = document.getElementById('show_boundaries');
        if (checkbox && checkbox.checked) {
            MapView.loadBoundaries();
        } else {
            if (boundaryLayer && map) {
                map.removeLayer(boundaryLayer);
                boundaryLayer = null;
            }
        }
    },

    toggleGapAnalysisMode: async () => {
        const checkbox = document.getElementById('gap_analysis_mode');
        isGapModeActive = checkbox.checked;

        if (isGapModeActive) {
            await MapView.activateGapMode();
        } else {
            MapView.deactivateGapMode();
        }
    },

    activateGapMode: async () => {
        const depoId = State.getDepo();
        if (!map || !depoId) {
            Swal.fire('Info', 'Load plan terlebih dahulu (atau pilih depo).', 'info');
            const cb = document.getElementById('gap_analysis_mode');
            if (cb) cb.checked = false;
            isGapModeActive = false;
            return;
        }

        if (window.mainMarkersLayer) window.mainMarkersLayer.clearLayers();

        map.eachLayer(layer => {
            if (layer._url) map.removeLayer(layer);
        });

        if (boundaryLayer && map.hasLayer(boundaryLayer)) {
            map.removeLayer(boundaryLayer);
        }

        if (!window.gapMapData) {
            Swal.fire({ title: 'Loading Gap Map...', didOpen: () => Swal.showLoading() });

            try {
                const res = await authenticatedFetch(`/api/get-gap-map?depo_id=${depoId}`);
                if (!res.ok) throw new Error(await res.text());

                window.gapMapData = await res.json();
                Swal.close();

                if (!window.gapMapData.features?.length) {
                    Swal.fire('Data Tidak Ditemukan', 'Gap map data is empty', 'warning');
                    MapView.deactivateGapMode();
                    return;
                }
            } catch (err) {
                console.error(err);
                Swal.fire('Error', 'Failed to load gap map', 'error');
                MapView.deactivateGapMode();
                return;
            }
        }

        gapModeFirstRender = true;
        MapView.updateGapColors();
    },

    deactivateGapMode: () => {
        if (gapAnalysisLayer && map) {
            map.removeLayer(gapAnalysisLayer);
            gapAnalysisLayer = null;
        }

        gapDepoMarkers.forEach(m => map && map.removeLayer(m));
        gapDepoMarkers = [];

        L.tileLayer(TILE_LAYER_URL).addTo(map);
        MapView.renderMap();
    },

    updateGapColors: () => {
        if (!window.gapMapData || !map) return;
        if (gapAnalysisLayer) map.removeLayer(gapAnalysisLayer);

        const dataRows = window.globalData || [];
        const { role: r_filt, sales: s_filt, hari: h_filt, pekan: p_filt, kecamatan: kec_filt, kelurahan: kel_filt } = mapFilters;

        let filteredPts = dataRows.filter(row => {
            if (r_filt.length > 0 && !r_filt.includes(row.role_type)) return false;
            if (s_filt.length > 0 && !s_filt.includes(getCleanSalesName(row.Sales_Name))) return false;
            if (h_filt.length > 0 && !h_filt.includes(row.Hari)) return false;
            if (kec_filt.length > 0 && !kec_filt.includes(row.kecamatan)) return false;
            if (kel_filt.length > 0 && !kel_filt.includes(row.kelurahan)) return false;

            if (p_filt.length > 0) {
                if (p_filt.includes('all')) return true; // Fix logic: all overrides others or checks all? Assuming checks all if logic from legacy
                let show = false;
                if (p_filt.includes('ganjil') && row.Visit_Ganjil) show = true;
                if (p_filt.includes('genap') && row.Visit_Genap) show = true;
                if (!show) return false;
            }
            return true;
        });

        const isSingleSales = s_filt.length === 1;
        const isSingleHari = h_filt.length === 1;
        const finalColoringBy = (isSingleSales && isSingleHari) ? 'Cycle' : (isSingleSales) ? 'Day' : 'Sales';

        const kelurahanData = {};
        filteredPts.forEach(row => {
            const kn = normalizeKelurahanName(row.kelurahan);
            if (!kn) return;
            if (!kelurahanData[kn]) kelurahanData[kn] = { sales: new Set(), days: new Set(), stores: [] };
            kelurahanData[kn].sales.add(row.Sales_Name);
            kelurahanData[kn].days.add(row.Hari);
            kelurahanData[kn].stores.push(row);
        });

        Object.values(kelurahanData).forEach(data => {
            if (finalColoringBy === 'Day') {
                data.color = getColor(Array.from(data.days)[0]);
            } else if (finalColoringBy === 'Cycle') {
                const fs = data.stores[0];
                const type = (fs.Visit_Ganjil && fs.Visit_Genap) ? 'Weekly' : (fs.Visit_Ganjil ? 'Ganjil' : 'Genap');
                data.color = getColor(type);
            } else {
                data.color = getColor(Array.from(data.sales)[0]);
            }
        });

        const filteredFeatures = window.gapMapData.features.filter(f => {
            const kG = normalizeKelurahanName(f.properties.name_3 || f.properties.kecamatan);
            const lG = normalizeKelurahanName(f.properties.name_4 || f.properties.kelurahan);
            if (kec_filt.length > 0 && !kec_filt.some(k => normalizeKelurahanName(k) === kG)) return false;
            if (kel_filt.length > 0 && !kel_filt.some(k => normalizeKelurahanName(k) === lG)) return false;
            return true;
        });

        gapAnalysisLayer = L.geoJSON({ type: 'FeatureCollection', features: filteredFeatures }, {
            renderer: L.canvas({ padding: 0.5 }),
            style: (f) => {
                const lG = normalizeKelurahanName(f.properties.name_4 || f.properties.kelurahan);
                const data = kelurahanData[lG];
                if (data && data.stores.length > 0) {
                    return { fillColor: data.color, fillOpacity: 0.6, color: data.color, weight: 2, opacity: 0.9 };
                } else {
                    return { fillColor: '#475569', fillOpacity: 0.6, color: '#ef4444', weight: 1, opacity: 1, dashArray: '4, 4' };
                }
            },
            onEachFeature: (f, layer) => {
                // ... Tooltip logic simplified ...
                const lG = f.properties.name_4 || f.properties.kelurahan;
                layer.bindPopup(`<b>${lG}</b>`);
            }
        }).addTo(map);
        gapAnalysisLayer.bringToBack();

        // Depo Markers
        MapView.addDepoMarkers(filteredPts, finalColoringBy);

        if (gapModeFirstRender && gapAnalysisLayer.getBounds().isValid()) {
            map.fitBounds(gapAnalysisLayer.getBounds());
            gapModeFirstRender = false;
        }
    },

    addDepoMarkers: (filteredPts, finalColoringBy) => {
        if (!window.currentDepoLat || !window.currentDepoLon) return;
        gapDepoMarkers.forEach(m => map && map.removeLayer(m));
        gapDepoMarkers = [];

        // Simple marker for now
        const depoIcon = L.divIcon({
            className: 'custom-depo-icon',
            html: `<div style="background: #059669; color: white; border: 3px solid white; border-radius: 50%; width: 32px; height: 32px; display: flex; align-items: center; justify-content: center;"><i class="fas fa-warehouse"></i></div>`,
            iconSize: [32, 32], iconAnchor: [16, 16]
        });
        const m = L.marker([window.currentDepoLat, window.currentDepoLon], { icon: depoIcon }).addTo(map);
        gapDepoMarkers.push(m);
    },

    toggleFilterDropdown: (name) => {
        const id = `dropdown-${name}`;
        const el = document.getElementById(id);
        const all = document.querySelectorAll('[id^="dropdown-"]');
        all.forEach(d => { if (d.id !== id) d.classList.add('hidden'); });
        if (el) el.classList.toggle('hidden');
        
        // Initialize click-outside handler if not already done
        if (!MapView._clickOutsideHandlerInitialized) {
            MapView._initClickOutsideHandler();
        }
    },

    closeAllFilterDropdowns: () => {
        const all = document.querySelectorAll('[id^="dropdown-"]');
        all.forEach(d => d.classList.add('hidden'));
    },

    _initClickOutsideHandler: () => {
        if (MapView._clickOutsideHandlerInitialized) return;
        MapView._clickOutsideHandlerInitialized = true;
        
        // Add click event listener to document to close dropdowns when clicking outside
        document.addEventListener('click', (e) => {
            // Check if click is inside a dropdown or on a filter button
            const clickedElement = e.target;
            
            // Check if click is inside any dropdown container
            const isInsideDropdown = clickedElement.closest('[id^="dropdown-"]');
            
            // Check if click is on filter button (including the button itself and its children like icons)
            const isFilterButton = clickedElement.closest('button[onclick*="toggleFilterDropdown"]') || 
                                   clickedElement.closest('button')?.getAttribute('onclick')?.includes('toggleFilterDropdown');
            
            // Check if click is on checkbox or its label (label contains checkbox)
            const isFilterCheckbox = clickedElement.closest('.filter-checkbox-role, .filter-checkbox-sales, .filter-checkbox-hari, .filter-checkbox-pekan, .filter-checkbox-kecamatan, .filter-checkbox-kelurahan') ||
                                     clickedElement.closest('label')?.querySelector('.filter-checkbox-role, .filter-checkbox-sales, .filter-checkbox-hari, .filter-checkbox-pekan, .filter-checkbox-kecamatan, .filter-checkbox-kelurahan');
            
            // Don't close if clicking inside dropdown, on filter button, or on checkbox/label
            if (isInsideDropdown || isFilterButton || isFilterCheckbox) {
                return;
            }
            
            // Close all dropdowns
            MapView.closeAllFilterDropdowns();
        }, true); // Use capture phase to catch clicks early
    },

    updateMapFilter: (type, checkbox) => {
        const val = checkbox.value;
        const checked = checkbox.checked;

        if (checked) {
            if (val === 'all' || val === 'All') {
                mapFilters[type] = [];
                document.querySelectorAll(`.filter-checkbox-${type}`).forEach(cb => {
                    if (cb.value !== val) cb.checked = false;
                });
            } else {
                if (!mapFilters[type].includes(val)) mapFilters[type].push(val);
                const allCb = document.querySelector(`.filter-checkbox-${type}[value="all"], .filter-checkbox-${type}[value="All"]`);
                if (allCb) allCb.checked = false;
            }
        } else {
            mapFilters[type] = mapFilters[type].filter(v => v !== val);
            if (mapFilters[type].length === 0) {
                const allCb = document.querySelector(`.filter-checkbox-${type}[value="all"], .filter-checkbox-${type}[value="All"]`);
                if (allCb) allCb.checked = true;
            }
        }

        MapView.updateFilterBadge(type);
        MapView.cascadeFilters(type);

        if (isGapModeActive) {
            MapView.updateGapColors();
        } else {
            MapView.renderMap();
        }
    },

    updateFilterBadge: (type) => {
        const badge = document.getElementById(`${type}-badge`);
        if (!badge) return;
        const count = mapFilters[type].length;
        badge.textContent = count === 0 ? 'All' : `${count} selected`;

        const colors = {
            'role': 'bg-blue-100 text-blue-800',
            'sales': 'bg-green-100 text-green-800',
            'hari': 'bg-purple-100 text-purple-800',
            'pekan': 'bg-orange-100 text-orange-800',
            'kecamatan': 'bg-red-100 text-red-800',
            'kelurahan': 'bg-indigo-100 text-indigo-800'
        };
        badge.className = `${colors[type] || 'bg-gray-100'} px-1.5 py-0.5 rounded`;
    },

    cascadeFilters: (changed) => {
        // Logic to clear downstream filters and repopulate them
        // Implementation similar to legacy but calling MapView.populate* methods
        if (changed === 'role') {
            mapFilters.sales = []; mapFilters.hari = []; mapFilters.kecamatan = []; mapFilters.kelurahan = [];
            MapView.populateSalesFilter(); MapView.populateHariFilter(); MapView.populateKecamatanFilter(); MapView.populateKelurahanFilter();
            ['sales', 'hari', 'kecamatan', 'kelurahan'].forEach(f => MapView.updateFilterBadge(f));
        }
        if (changed === 'sales') {
            mapFilters.hari = []; mapFilters.kecamatan = []; mapFilters.kelurahan = [];
            MapView.populateHariFilter(); MapView.populatePekanFilter(); MapView.populateKecamatanFilter(); MapView.populateKelurahanFilter();
            ['hari', 'kecamatan', 'kelurahan'].forEach(f => MapView.updateFilterBadge(f));
        }
        if (changed === 'hari' || changed === 'pekan') {
            MapView.populateKecamatanFilter(); MapView.populateKelurahanFilter();
        }
        if (changed === 'kecamatan') {
            mapFilters.kelurahan = [];
            MapView.populateKelurahanFilter();
            MapView.updateFilterBadge('kelurahan');
        }
    },

    // Populate methods
    populateAllFilters: () => {
        MapView.populateRoleFilter();
        MapView.populateSalesFilter();
        MapView.populateHariFilter();
        MapView.populatePekanFilter();
        MapView.populateKecamatanFilter();
        MapView.populateKelurahanFilter();
        ['role', 'sales', 'hari', 'pekan', 'kecamatan', 'kelurahan'].forEach(f => MapView.updateFilterBadge(f));
    },

    getFilteredData: () => {
        if (!window.globalData) return [];
        const { role: r_filt, sales: s_filt, hari: h_filt, pekan: p_filt, kecamatan: kec_filt, kelurahan: kel_filt } = mapFilters;

        return window.globalData.filter(row => {
            if (r_filt.length > 0 && !r_filt.includes(row.role_type)) return false;
            if (s_filt.length > 0 && !s_filt.includes(getCleanSalesName(row.Sales_Name))) return false;
            if (h_filt.length > 0 && !h_filt.includes(row.Hari)) return false;
            if (kec_filt.length > 0 && !kec_filt.includes(row.kecamatan)) return false;
            if (kel_filt.length > 0 && !kel_filt.includes(row.kelurahan)) return false;
            if (p_filt.length > 0) {
                if (p_filt.includes('ganjil') && !row.Visit_Ganjil && !p_filt.includes('all')) return false;
                if (p_filt.includes('genap') && !row.Visit_Genap && !p_filt.includes('all')) return false;
            }
            return true;
        });
    },

    populateRoleFilter: () => {
        if (!window.globalData || !window.globalData.length) return;
        const roles = [...new Set(window.globalData.map(r => r.role_type))].sort();
        const dropdown = document.getElementById('dropdown-role');
        if (!dropdown) return;
        const isAllSelected = mapFilters.role.length === 0;
        let html = `<label class="flex items-center gap-2 p-1.5 hover:bg-gray-50 rounded cursor-pointer text-xs font-bold border-b mb-1"><input type="checkbox" value="All" onchange="window.updateMapFilter('role', this)" class="filter-checkbox-role" ${isAllSelected ? 'checked' : ''}><span>✓ Semua Role</span></label>`;
        roles.forEach(role => {
            const checked = !isAllSelected && mapFilters.role.includes(role) ? 'checked' : '';
            html += `<label class="flex items-center gap-2 p-1.5 hover:bg-gray-50 rounded cursor-pointer text-xs"><input type="checkbox" value="${role}" onchange="window.updateMapFilter('role', this)" class="filter-checkbox-role" ${checked}><span>${role}</span></label>`;
        });
        dropdown.innerHTML = html;
        MapView.updateFilterBadge('role');
    },

    populateSalesFilter: () => {
        if (!window.globalData || !window.globalData.length) return;
        let filtered = window.globalData;
        if (mapFilters.role.length > 0) filtered = filtered.filter(r => mapFilters.role.includes(r.role_type));

        const salesSet = [...new Set(filtered.map(r => getCleanSalesName(r.Sales_Name)))].sort();
        const dropdown = document.getElementById('dropdown-sales');
        if (!dropdown) return;
        const isAllSelected = mapFilters.sales.length === 0;
        let html = `<label class="flex items-center gap-2 p-1.5 hover:bg-gray-50 rounded cursor-pointer text-xs font-bold border-b mb-1"><input type="checkbox" value="All" onchange="window.updateMapFilter('sales', this)" class="filter-checkbox-sales" ${isAllSelected ? 'checked' : ''}><span>✓ Semua Sales</span></label>`;
        salesSet.forEach(s => {
            const checked = !isAllSelected && mapFilters.sales.includes(s) ? 'checked' : '';
            html += `<label class="flex items-center gap-2 p-1.5 hover:bg-gray-50 rounded cursor-pointer text-xs"><input type="checkbox" value="${s}" onchange="window.updateMapFilter('sales', this)" class="filter-checkbox-sales" ${checked}><span>${s}</span></label>`;
        });
        dropdown.innerHTML = html;
        MapView.updateFilterBadge('sales');
    },

    populateHariFilter: () => {
        if (!window.globalData || !window.globalData.length) return;
        let filtered = window.globalData;
        if (mapFilters.role.length > 0) filtered = filtered.filter(r => mapFilters.role.includes(r.role_type));
        if (mapFilters.sales.length > 0) filtered = filtered.filter(r => mapFilters.sales.includes(getCleanSalesName(r.Sales_Name)));

        const hariSet = [...new Set(filtered.map(r => r.Hari))].sort((a, b) => {
            const days = ['Senin', 'Selasa', 'Rabu', 'Kamis', 'Jumat', 'Sabtu'];
            return days.indexOf(a) - days.indexOf(b);
        });

        const dropdown = document.getElementById('dropdown-hari');
        if (!dropdown) return;
        const isAllSelected = mapFilters.hari.length === 0;
        let html = `<label class="flex items-center gap-2 p-1.5 hover:bg-gray-50 rounded cursor-pointer text-xs font-bold border-b mb-1"><input type="checkbox" value="All" onchange="window.updateMapFilter('hari', this)" class="filter-checkbox-hari" ${isAllSelected ? 'checked' : ''}><span>✓ Semua Hari</span></label>`;
        hariSet.forEach(h => {
            const checked = !isAllSelected && mapFilters.hari.includes(h) ? 'checked' : '';
            html += `<label class="flex items-center gap-2 p-1.5 hover:bg-gray-50 rounded cursor-pointer text-xs"><input type="checkbox" value="${h}" onchange="window.updateMapFilter('hari', this)" class="filter-checkbox-hari" ${checked}><span>${h}</span></label>`;
        });
        dropdown.innerHTML = html;
        MapView.updateFilterBadge('hari');
    },

    populatePekanFilter: () => {
        const allCheckbox = document.querySelector('.filter-checkbox-pekan[value="all"]');
        if (allCheckbox && mapFilters.pekan.length === 0) {
            allCheckbox.checked = true;
            document.querySelectorAll('.filter-checkbox-pekan:not([value="all"])').forEach(c => c.checked = false);
        } else if (mapFilters.pekan.length > 0) {
            if (allCheckbox) allCheckbox.checked = false;
            document.querySelectorAll('.filter-checkbox-pekan').forEach(c => c.checked = mapFilters.pekan.includes(c.value));
        }
    },

    populateKecamatanFilter: () => {
        if (!window.globalData || !window.globalData.length) return;
        let filtered = window.globalData;
        if (mapFilters.role.length > 0) filtered = filtered.filter(r => mapFilters.role.includes(r.role_type));
        if (mapFilters.sales.length > 0) filtered = filtered.filter(r => mapFilters.sales.includes(getCleanSalesName(r.Sales_Name)));

        const kecSet = [...new Set(filtered.map(r => r.kecamatan).filter(k => k))].sort();
        const dropdown = document.getElementById('dropdown-kecamatan');
        if (!dropdown) return;
        const isAllSelected = mapFilters.kecamatan.length === 0;
        let html = `<label class="flex items-center gap-2 p-1.5 hover:bg-gray-50 rounded cursor-pointer text-xs font-bold border-b mb-1"><input type="checkbox" value="All" onchange="window.updateMapFilter('kecamatan', this)" class="filter-checkbox-kecamatan" ${isAllSelected ? 'checked' : ''}><span>✓ Semua Kecamatan</span></label>`;
        kecSet.forEach(k => {
            const checked = !isAllSelected && mapFilters.kecamatan.includes(k) ? 'checked' : '';
            html += `<label class="flex items-center gap-2 p-1.5 hover:bg-gray-50 rounded cursor-pointer text-xs"><input type="checkbox" value="${k}" onchange="window.updateMapFilter('kecamatan', this)" class="filter-checkbox-kecamatan" ${checked}><span>${k}</span></label>`;
        });
        dropdown.innerHTML = html;
        MapView.updateFilterBadge('kecamatan');
    },

    populateKelurahanFilter: () => {
        if (!window.globalData || !window.globalData.length) return;
        let filtered = window.globalData;
        if (mapFilters.role.length > 0) filtered = filtered.filter(r => mapFilters.role.includes(r.role_type));
        if (mapFilters.sales.length > 0) filtered = filtered.filter(r => mapFilters.sales.includes(getCleanSalesName(r.Sales_Name)));
        if (mapFilters.kecamatan.length > 0) filtered = filtered.filter(r => mapFilters.kecamatan.includes(r.kecamatan));

        const kelSet = [...new Set(filtered.map(r => r.kelurahan).filter(k => k))].sort();
        const dropdown = document.getElementById('dropdown-kelurahan');
        if (!dropdown) return;
        const isAllSelected = mapFilters.kelurahan.length === 0;
        let html = `<label class="flex items-center gap-2 p-1.5 hover:bg-gray-50 rounded cursor-pointer text-xs font-bold border-b mb-1"><input type="checkbox" value="All" onchange="window.updateMapFilter('kelurahan', this)" class="filter-checkbox-kelurahan" ${isAllSelected ? 'checked' : ''}><span>✓ Semua Kelurahan</span></label>`;
        kelSet.forEach(k => {
            const checked = !isAllSelected && mapFilters.kelurahan.includes(k) ? 'checked' : '';
            html += `<label class="flex items-center gap-2 p-1.5 hover:bg-gray-50 rounded cursor-pointer text-xs"><input type="checkbox" value="${k}" onchange="window.updateMapFilter('kelurahan', this)" class="filter-checkbox-kelurahan" ${checked}><span>${k}</span></label>`;
        });
        dropdown.innerHTML = html;
        MapView.updateFilterBadge('kelurahan');
    },

    renderMap: () => {
        if (!window.globalData || !window.globalData.length) {
            console.log('[MAP-VIEW] renderMap: No data to render. globalData:', window.globalData ? 'exists but empty' : 'not set');
            // Clear existing markers but keep map visible
            if (window.mainMarkersLayer) window.mainMarkersLayer.clearLayers();
            // Update stats
            const statsEl = document.getElementById('map-stats');
            if (statsEl) statsEl.innerText = 'Total Visit: 0 (No plan loaded)';
            return;
        }
        if (isGapModeActive) return;
        
        console.log('[MAP-VIEW] renderMap: Rendering', window.globalData.length, 'stores');

        const filteredPts = MapView.getFilteredData();
        const { sales: s_filt, hari: h_filt, pekan: p_filt } = mapFilters;

        // Sorting
        const isSingleSales = s_filt.length === 1;
        const isSingleHari = h_filt.length === 1;
        if (isSingleSales && isSingleHari) {
            const isGenap = p_filt.includes('genap') && !p_filt.includes('ganjil');
            filteredPts.sort((a, b) => (isGenap ? a.Urutan_Genap - b.Urutan_Genap : a.Urutan_Ganjil - b.Urutan_Ganjil));
        }

        const isOptimized = window.currentPlanStatus === 'optimized' || checkIfOptimized(window.globalData);
        const toggleSwitch = document.getElementById('toggle-route-lines');
        const showRouteLines = toggleSwitch ? toggleSwitch.checked : (isOptimized || false);

        if (window.mainMarkersLayer) window.mainMarkersLayer.clearLayers();
        if (window.routeLinesLayer) window.routeLinesLayer.clearLayers();

        const finalColoringBy = (isSingleSales && isSingleHari) ? 'Cycle' : (isSingleSales) ? 'Day' : 'Sales';

        // Grouping for polylines
        const grouped = {};

        filteredPts.forEach(row => {
            const groupKey = row.Sales_Name + '_' + row.Hari;
            let color = finalColoringBy === 'Day' ? getColor(row.Hari) : finalColoringBy === 'Cycle' ? getColor((row.Visit_Ganjil && row.Visit_Genap) ? 'Weekly' : row.Visit_Ganjil ? 'Ganjil' : 'Genap') : getColor(row.Sales_Name);
            if (!grouped[groupKey]) grouped[groupKey] = { pts: [], color: color };
            grouped[groupKey].pts.push(row);
        });

        if (showRouteLines) {
            const routeLayer = window.routeLinesLayer || window.mainMarkersLayer;
            const groupsForRouting = Object.values(grouped).map(g => {
                g.pts.sort((a, b) => getOrderNumber(a, p_filt) - getOrderNumber(b, p_filt));
                const latlngs = g.pts.map(r => [r.latitude, r.longitude]);
                if (window.currentDepoLat && window.currentDepoLon) latlngs.unshift([window.currentDepoLat, window.currentDepoLon]);
                return { latlngs, color: g.color };
            }).filter(g => g.latlngs.length > 1);

            // Draw straight lines immediately (instant feedback)
            groupsForRouting.forEach(g => {
                L.polyline(g.latlngs, { color: g.color, weight: 2, opacity: 0.6, dashArray: '5, 10' }).addTo(routeLayer);
            });

            // Async: fetch road geometry dan ganti dengan rute mengikuti jalan raya (jika toggle aktif)
            const roadFollowCheck = document.getElementById('toggle-road-following');
            const useRoadGeometry = !roadFollowCheck || roadFollowCheck.checked;
            if (groupsForRouting.length > 0 && useRoadGeometry) {
                fetchRoadGeometryForGroups(groupsForRouting, { useProxy: true }).then(roadGroups => {
                    const stillShow = document.getElementById('toggle-route-lines')?.checked;
                    if (!stillShow || !window.routeLinesLayer) return;
                    window.routeLinesLayer.clearLayers();
                    roadGroups.forEach(g => {
                        if (g.latlngs.length > 1) {
                            L.polyline(g.latlngs, { color: g.color, weight: 3, opacity: 0.8 }).addTo(window.routeLinesLayer);
                        }
                    });
                }).catch(() => { /* Tetap pakai garis lurus */ });
            }
        }

        // Depo Marker
        if (window.currentDepoLat && window.currentDepoLon) {
            const depoIcon = L.divIcon({
                className: 'custom-depo-icon',
                html: `<div style="background: #059669; color: white; border: 3px solid white; border-radius: 50%; width: 32px; height: 32px; display: flex; align-items: center; justify-content: center;"><i class="fas fa-warehouse"></i></div>`,
                iconSize: [32, 32], iconAnchor: [16, 16]
            });
            L.marker([window.currentDepoLat, window.currentDepoLon], { icon: depoIcon }).bindPopup(`<b>${window.currentDepoName || 'DEPO'}</b>`).addTo(window.mainMarkersLayer);
        }

        // Store Markers
        filteredPts.forEach((r, index) => {
            if (!r.latitude || !r.longitude) return;
            const order = getOrderNumber(r, p_filt);

            let markerColor = finalColoringBy === 'Day' ? getColor(r.Hari) : finalColoringBy === 'Cycle' ? getColor((r.Visit_Ganjil && r.Visit_Genap) ? 'Weekly' : r.Visit_Ganjil ? 'Ganjil' : 'Genap') : getColor(r.Sales_Name);

            let markerIcon;
            if (isOptimized && showRouteLines) {
                markerIcon = L.divIcon({ className: 'custom-number-marker', html: `<div class="number-icon" style="color:${markerColor}; border-color:${markerColor};">${order}</div>`, iconSize: [18, 18], iconAnchor: [9, 9] });
            } else {
                markerIcon = L.divIcon({ className: 'custom-scatter-marker', html: `<div style="width: 12px; height: 12px; border-radius: 50%; background-color: ${markerColor}; border: 2px solid white;"></div>`, iconSize: [12, 12], iconAnchor: [6, 6] });
            }

            // Build popup content (matching previous version format)
            const pekanText = (r.Visit_Ganjil && r.Visit_Genap) ? 'Weekly' : (r.Visit_Ganjil ? 'Ganjil' : 'Genap');
            const popupContent = `
                <div style="min-width: 200px; padding: 8px;">
                    <div style="margin-bottom: 12px;">
                        <b style="font-size: 14px; color: #111827;">#${order} ${escapeHtml(r.customer_name)}</b>
                    </div>
                    <div style="font-size: 12px; color: #6b7280; margin-bottom: 12px; line-height: 1.6;">
                        <div style="display: flex; align-items: center; gap: 6px; margin-bottom: 4px;">
                            <span style="color: #6b7280; width: 16px;"><i class="fas fa-user"></i></span>
                            <span>${escapeHtml(r.Sales_Name)}</span>
                        </div>
                        <div style="display: flex; align-items: center; gap: 6px; margin-bottom: 4px;">
                            <span style="color: #6b7280; width: 16px;"><i class="fas fa-calendar-day"></i></span>
                            <span>${escapeHtml(r.Hari)}</span>
                        </div>
                        <div style="display: flex; align-items: center; gap: 6px; margin-bottom: 4px;">
                            <span style="color: #6b7280; width: 16px;"><i class="fas fa-sync-alt"></i></span>
                            <span>${pekanText}</span>
                        </div>
                        <div style="display: flex; align-items: center; gap: 6px;">
                            <span style="color: #6b7280; width: 16px;"><i class="fas fa-map-marker-alt"></i></span>
                            <span>${escapeHtml(r.kelurahan || '')}</span>
                        </div>
                    </div>
                    <button onclick="if(window.openAdjustmentModal) { window.openAdjustmentModal('${r.customer_code}'); if(window.map && window.map.closePopup) window.map.closePopup(); }" 
                        style="width: 100%; padding: 8px 12px; background: #2563eb; color: white; border: none; border-radius: 6px; cursor: pointer; font-size: 12px; font-weight: 600; text-align: center; box-shadow: 0 1px 2px rgba(0,0,0,0.1); transition: background 0.2s;"
                        onmouseover="this.style.background='#1d4ed8'" 
                        onmouseout="this.style.background='#2563eb'">
                        <i class="fas fa-exchange-alt" style="margin-right: 6px;"></i> Pindahkan
                    </button>
                </div>
            `;

            const marker = L.marker([r.latitude, r.longitude], { icon: markerIcon })
                .bindPopup(popupContent, { maxWidth: 250 })
                .addTo(window.mainMarkersLayer);

            marker.on('click', () => MapView.highlightStore(index, r));
        });

        // Toko tidak masuk plan (overlay)
        const notInPlan = window.globalDataNotInPlan || [];
        if (notInPlan.length > 0 && window.mainMarkersLayer) {
            const notInPlanColor = '#dc2626';
            notInPlan.forEach((r) => {
                if (!r.latitude || !r.longitude) return;
                const icon = L.divIcon({
                    className: 'custom-not-in-plan-marker',
                    html: `<div style="width: 14px; height: 14px; border-radius: 50%; background-color: rgba(220,38,38,0.4); border: 2px solid ${notInPlanColor};"></div>`,
                    iconSize: [14, 14],
                    iconAnchor: [7, 7]
                });
                const popupContent = `
                    <div style="min-width: 180px; padding: 8px;">
                        <div style="margin-bottom: 8px;">
                            <span style="font-size: 11px; background: #fef2f2; color: #dc2626; padding: 2px 6px; border-radius: 4px;">Tidak masuk plan</span>
                        </div>
                        <b style="font-size: 13px;">${escapeHtml(r.customer_name || r.customer_code)}</b>
                        <div style="font-size: 11px; color: #6b7280; margin-top: 4px;">${escapeHtml(r.kelurahan || '')}${r.kecamatan ? ' · ' + escapeHtml(r.kecamatan) : ''}</div>
                    </div>
                `;
                L.marker([r.latitude, r.longitude], { icon })
                    .bindPopup(popupContent, { maxWidth: 250 })
                    .addTo(window.mainMarkersLayer);
            });
        }

        // Sidebar
        MapView.renderSideList(filteredPts);

        document.getElementById('map-stats').innerText = `Total Visit: ${filteredPts.length}`;

        if (mapInitialRender && filteredPts.length) {
            const group = new L.featureGroup(Object.values(map._layers).filter(l => l.getLatLng));
            map.fitBounds(group.getBounds(), { padding: [50, 50], maxZoom: 14 });
            mapInitialRender = false;
        }

        MapView.toggleBoundaries(); // Check if boundary needs loading
    },

    renderSideList: (data) => {
        const container = document.getElementById('store-list-container');
        const countBadge = document.getElementById('list-count');
        if (!container || !countBadge) return;

        currentSidebarData = data;
        container.innerHTML = '';
        countBadge.innerText = data.length;

        const limit = 100;
        const displayData = data.slice(0, limit);

        displayData.forEach((r, index) => {
            // ... simplified rendering ...
            const html = `<div class="store-card" onclick="window.highlightStore(${index})" style="cursor: pointer; padding: 4px; border-bottom: 1px solid #f0f0f0;">${escapeHtml(r.customer_name)}</div>`;
            container.insertAdjacentHTML('beforeend', html);
        });
    },

    highlightStore: (index, storeData) => {
        const store = storeData || currentSidebarData[index];
        if (store && store.latitude && map) {
            map.flyTo([store.latitude, store.longitude], 16);
            selectedStoreIndex = index;
            // Update sidebar visual UI...
        }
    }
};

// Global Exposure for Legacy
window.initMap = MapView.init;
window.renderMap = MapView.renderMap;
window.toggleBoundaries = MapView.toggleBoundaries;
window.toggleGapAnalysisMode = MapView.toggleGapAnalysisMode;
window.toggleFilterDropdown = MapView.toggleFilterDropdown;
window.closeAllFilterDropdowns = MapView.closeAllFilterDropdowns; // Expose for manual closing
window.updateMapFilter = MapView.updateMapFilter;
window.highlightStore = MapView.highlightStore;
window.populateAllFilters = MapView.populateAllFilters;
window.updateMapSlicers = MapView.populateAllFilters; // Alias
