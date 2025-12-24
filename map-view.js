// =======================================================
// --- MAP VIEW LOGIC ------------------------------------
// =======================================================

/**
 * Escape HTML special characters to prevent XSS
 * @param {string} text - Text to escape
 * @returns {string} - HTML-safe text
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

let map = null;
let boundaryLayer = null; // Layer for boundary polygons
let gapAnalysisLayer = null; // Layer for gap analysis polygons
window.gapMapData = null; // Store gap map GeoJSON data
let isGapModeActive = false; // Track gap analysis mode state
let gapDepoMarkers = []; // Store depo markers created in gap mode
let mapInitialRender = true; // Track if first render (for auto-zoom)
let gapModeFirstRender = true; // Track first render of gap mode
window.currentPlanStatus = null; // Store current plan status (draft, optimized, submitted)

// Helper function to check if plan is optimized
function checkIfOptimized(data) {
    if (!data || data.length === 0) return false;
    
    // Check if visit_order values suggest optimization (not just sequential 1,2,3...)
    // If all visit_order are sequential starting from 1, likely not optimized
    // If visit_order has gaps or non-sequential pattern, likely optimized
    const sampleSize = Math.min(20, data.length);
    const sample = data.slice(0, sampleSize);
    
    // Check if we have visit_order values
    const hasOrder = sample.some(r => r.Urutan_Ganjil || r.Urutan_Genap);
    if (!hasOrder) return false;
    
    // Simple heuristic: if visit_order values are mostly sequential, likely not optimized
    // This is a basic check - can be improved with more sophisticated logic
    return true; // For now, assume if we have order values, it might be optimized
}

function initMap() { 
    if (map === null) {
        map = L.map('map').setView([-6.9, 107.6], 10); 
        L.tileLayer('https://{s}.basemaps.cartocdn.com/light_all/{z}/{x}/{y}{r}.png').addTo(map);
        
        // FIX 3: Set proper z-index for map pane (prevent overlay conflicts)
        map.getPane('mapPane').style.zIndex = 0;
        console.log('[DEBUG] ✅ Map z-index fixed');
        
        // PERSISTENT LAYER GROUP: All markers and polylines go here
        window.mainMarkersLayer = L.layerGroup().addTo(map);
        console.log('[DEBUG] ✅ mainMarkersLayer created (persistent)');
        
        // Ensure markers are always above polygons
        map.getPane('markerPane').style.zIndex = 650;
        console.log('[DEBUG] ✅ markerPane z-index set to 650');
        
        // FIX 2: ResizeObserver to auto-invalidate map size (stability fix)
        const resizeObserver = new ResizeObserver(() => {
            if (map) {
                map.invalidateSize({ animate: false });
                console.log('[DEBUG] 🔄 Map auto-resized via ResizeObserver');
            }
        });
        resizeObserver.observe(document.getElementById('map'));
        console.log('[DEBUG] ✅ ResizeObserver activated');
        
        // Clear selection when clicking map background
        map.on('click', function(e) {
            if (e.originalEvent.target.classList.contains('leaflet-container') || 
                e.originalEvent.target.classList.contains('leaflet-tile-pane') ||
                e.originalEvent.target.tagName === 'IMG') {
                // Clear store highlight
                if (selectedStoreIndex !== null) {
                    selectedStoreIndex = null;
                    const allCards = document.querySelectorAll('.store-card');
                    allCards.forEach(card => {
                        card.classList.remove('selected', 'dimmed');
                    });
                }
            }
        });
    }
}

async function loadBoundaries(depoId, level = 'kelurahan') {
    if (!map || !depoId) return;
    
    // Remove existing boundary layer
    if (boundaryLayer) {
        map.removeLayer(boundaryLayer);
        boundaryLayer = null;
    }
    
    // Check if checkbox is checked
    const checkbox = document.getElementById('show_boundaries');
    if (checkbox && !checkbox.checked) return;
    
    console.log('[BOUNDARY] Loading boundaries for depo:', depoId);
    
    try {
        const res = await authenticatedFetch(`${API_URL}/api/get-boundaries?depo_id=${depoId}&level=${level}`);
        
        if (!res.ok) {
            console.error('[BOUNDARY] API returned error:', res.status);
            return;
        }
        
        const geojson = await res.json();
        console.log('[BOUNDARY] Received GeoJSON:', geojson);
        
        if (geojson.features && geojson.features.length > 0) {
            console.log(`[BOUNDARY] ✅ Loading ${geojson.features.length} boundary polygons`);
            
            // Create boundary layer with styling
            boundaryLayer = L.geoJSON(geojson, {
                style: {
                    color: '#dc2626',      // Bright red
                    weight: 2,             // Thicker for visibility
                    opacity: 0.8,
                    dashArray: '5, 5',     // Dashed line
                    fillOpacity: 0         // Transparent fill
                }
            }).addTo(map);
            
            // Send to back so markers are on top
            boundaryLayer.bringToBack();
            
            console.log(`[BOUNDARY] ✅ ${geojson.features.length} boundary polygons displayed`);
        } else {
            console.warn('[BOUNDARY] No features in response');
        }
    } catch (err) {
        console.error('[BOUNDARY] Failed to load:', err);
    }
}

function toggleBoundaries() {
    const checkbox = document.getElementById('show_boundaries');
    console.log('[BOUNDARY] toggleBoundaries called, checked:', checkbox?.checked);
    console.log('[BOUNDARY] currentDepoId:', currentDepoId);
    
    if (checkbox && checkbox.checked) {
        // Load boundaries
        if (currentDepoId) {
            console.log('[BOUNDARY] Calling loadBoundaries with depo:', currentDepoId);
            loadBoundaries(currentDepoId, 'kelurahan');
        } else {
            console.error('[BOUNDARY] ERROR: currentDepoId is not set!');
            // Uncheck if depo not available
            checkbox.checked = false;
        }
    } else {
        // Hide boundaries - CRITICAL: Remove layer and set to null
        console.log('[BOUNDARY] Hiding boundaries - removing layer');
        if (boundaryLayer && map) {
            map.removeLayer(boundaryLayer);
            boundaryLayer = null;  // CRITICAL: Set to null after removal
            console.log('[BOUNDARY] ✅ Boundary layer removed and cleared');
        } else if (!boundaryLayer) {
            console.log('[BOUNDARY] No boundary layer to remove');
        }
    }
}

// =======================================================
// --- GAP ANALYSIS MAP MODE -----------------------------
// =======================================================

async function toggleGapAnalysisMode() {
    const checkbox = document.getElementById('gap_analysis_mode');
    isGapModeActive = checkbox.checked;
    
    if (isGapModeActive) {
        await activateGapMode();
    } else {
        deactivateGapMode();
    }
}

// Helper: Simple uppercase and trim for matching (no normalization)
// STRICT: Exact matching only (no regex, no replace)
// Data di DB dan GADM harus 100% sama. Jika beda 1 huruf = Gap.
function normalizeKelurahanName(name) {
    return String(name || '').trim().toUpperCase();
}

async function activateGapMode() {
    if (!map || !currentDepoId) {
        Swal.fire('Info', 'Load plan terlebih dahulu untuk melihat Gap Analysis.', 'info');
        document.getElementById('gap_analysis_mode').checked = false;
        isGapModeActive = false;
        return;
    }
    
    console.log('[DEBUG] Activating Gap Analysis Mode');
    
    // PERSISTENT LAYER GROUP: Clear all markers and polylines (hide stores)
    if (window.mainMarkersLayer) {
        window.mainMarkersLayer.clearLayers();
        console.log('[DEBUG] ✅ mainMarkersLayer cleared (stores hidden)');
    }
    
    // Remove tile layer (create ghost map effect)
    map.eachLayer(layer => {
        if (layer._url) {
            map.removeLayer(layer);
            console.log('[DEBUG] Tile layer removed (ghost map mode)');
        }
    });
    
    // Remove boundaries if exists
    if (boundaryLayer && map.hasLayer(boundaryLayer)) {
        map.removeLayer(boundaryLayer);
        console.log('[DEBUG] Boundary layer removed');
    }
    
    // 3. Fetch gap map data if not already loaded
    if (!window.gapMapData) {
        Swal.fire({
            title: 'Loading Gap Map...',
            text: 'Mengambil data peta kecamatan...',
            allowOutsideClick: false,
            didOpen: () => Swal.showLoading()
        });
        
        try {
            console.log('[GAP] Fetching from:', `${API_URL}/api/get-gap-map?depo_id=${currentDepoId}`);
            const res = await authenticatedFetch(`${API_URL}/api/get-gap-map?depo_id=${currentDepoId}`);
            
            if (!res.ok) {
                const errorText = await res.text();
                console.error('[GAP] API error:', errorText);
                throw new Error(`API error ${res.status}`);
            }
            
            window.gapMapData = await res.json();
            console.log('[GAP] Received data:', window.gapMapData);
            Swal.close();
            
            if (!window.gapMapData.features || window.gapMapData.features.length === 0) {
                console.warn('[GAP] No features in response');
                Swal.fire({
                    icon: 'warning',
                    title: 'Data Tidak Ditemukan',
                    html: 'SQL function returned empty.<br><br>Check:<br>1. Function get_gap_map_by_pairs exists<br>2. Master_stores has kota/kecamatan<br>3. GADM data is populated',
                    confirmButtonText: 'OK'
                });
                deactivateGapMode();
                document.getElementById('gap_analysis_mode').checked = false;
                return;
            }
            
            console.log(`[GAP] ✅ Gap map loaded: ${window.gapMapData.features.length} kelurahan`);
            
        } catch (err) {
            console.error('[GAP] Failed to load gap map:', err);
            Swal.fire({
                icon: 'error',
                title: 'Gap Analysis Error',
                html: `<strong>Error:</strong> ${err.message}<br><br>Verify SQL function is created in Supabase.`
            });
            deactivateGapMode();
            document.getElementById('gap_analysis_mode').checked = false;
            return;
        }
    }
    
    // 3. Render gap map polygons (first time = auto-zoom)
    gapModeFirstRender = true;
    updateGapColors();
}

function deactivateGapMode() {
    console.log('[DEBUG] Deactivating Gap Analysis Mode');
    
    // 1. Remove gap analysis layer
    if (gapAnalysisLayer && map) {
        map.removeLayer(gapAnalysisLayer);
        gapAnalysisLayer = null;
        console.log('[DEBUG] Gap analysis layer removed');
    }
    
    // 2. Remove gap depo markers
    gapDepoMarkers.forEach(marker => {
        if (map) map.removeLayer(marker);
    });
    gapDepoMarkers = [];
    console.log('[DEBUG] Gap depo markers removed');
    
    // 3. Reset gap mode flag
    gapModeFirstRender = true;
    
    // 4. Restore tile layer
    L.tileLayer('https://{s}.basemaps.cartocdn.com/light_all/{z}/{x}/{y}{r}.png').addTo(map);
    console.log('[DEBUG] Tile layer restored');
    
    // CRITICAL: Call renderMap() to repopulate mainMarkersLayer with fresh data
    console.log('[DEBUG] Calling renderMap() to restore markers...');
    renderMap();
    
    console.log('[DEBUG] ✅ Deactivation complete');
}

function updateGapColors() {
    if (!window.gapMapData || !window.gapMapData.features || !map) return;
    
    console.log('[DEBUG] updateGapColors called with', window.gapMapData.features.length, 'features');
    
    // Remove existing gap layer
    if (gapAnalysisLayer) {
        map.removeLayer(gapAnalysisLayer);
    }
    
    // Get currently filtered data (based on active slicers)
    const r_filt = mapFilters.role;
    const s_filt = mapFilters.sales;
    const h_filt = mapFilters.hari;
    const p_filt = mapFilters.pekan;
    const kec_filt = mapFilters.kecamatan;
    const kel_filt = mapFilters.kelurahan;
    
    let filteredPts = globalData.filter(row => {
        if(r_filt.length > 0 && !r_filt.includes(row.role_type)) return false;
        if(s_filt.length > 0 && !s_filt.includes(getCleanSalesName(row.Sales_Name))) return false;
        if(h_filt.length > 0 && !h_filt.includes(row.Hari)) return false;
        if(kec_filt.length > 0 && !kec_filt.includes(row.kecamatan)) return false;
        if(kel_filt.length > 0 && !kel_filt.includes(row.kelurahan)) return false;
        
        if(p_filt.includes('all')) return true;
        let showPekan = false;
        if(p_filt.includes('ganjil') && row.Visit_Ganjil) showPekan = true;
        if(p_filt.includes('genap') && row.Visit_Genap) showPekan = true;
        return showPekan;
    });
    
    console.log('[DEBUG] Filtered stores:', filteredPts.length);
    
    // Determine coloring strategy (SAME AS renderMap)
    const isSingleSales = s_filt.length === 1;
    const isSingleHari = h_filt.length === 1;
    const finalColoringBy = (isSingleSales && isSingleHari) ? 'Cycle' : (isSingleSales) ? 'Day' : 'Sales';
    
    console.log('[DEBUG] Gap Analysis Coloring by:', finalColoringBy);
    
    // Build map of kelurahan with aggregated data
    const kelurahanData = {};
    
    filteredPts.forEach(row => {
        const kelurahanNormalized = normalizeKelurahanName(row.kelurahan);
        if (!kelurahanNormalized) return;
        
        if (!kelurahanData[kelurahanNormalized]) {
            kelurahanData[kelurahanNormalized] = {
                original: row.kelurahan,
                kecamatan: row.kecamatan,
                sales: new Set(),
                days: new Set(),
                stores: [],
                colorKey: null,
                color: null
            };
        }
        
        kelurahanData[kelurahanNormalized].sales.add(row.Sales_Name);
        kelurahanData[kelurahanNormalized].days.add(row.Hari);
        kelurahanData[kelurahanNormalized].stores.push(row);
    });
    
    // Determine color for each kelurahan based on coloring strategy
    Object.values(kelurahanData).forEach(data => {
        if (finalColoringBy === 'Day') {
            // If multiple days, use first day's color
            data.colorKey = Array.from(data.days)[0];
            data.color = getColor(data.colorKey);
        } else if (finalColoringBy === 'Cycle') {
            // Use first store's cycle type
            const firstStore = data.stores[0];
            const cycleType = (firstStore.Visit_Ganjil && firstStore.Visit_Genap) ? 'Weekly' : (firstStore.Visit_Ganjil ? 'Ganjil' : 'Genap');
            data.colorKey = cycleType;
            data.color = getColor(cycleType);
        } else {
            // Color by Sales (use first sales)
            data.colorKey = Array.from(data.sales)[0];
            data.color = getColor(data.colorKey);
        }
    });
    
    console.log('[DEBUG] Covered kelurahan count:', Object.keys(kelurahanData).length);
    
    // Filter features based on kecamatan/kelurahan slicers
    const filteredFeatures = window.gapMapData.features.filter(feature => {
        const kecamatanGADM = normalizeKelurahanName(feature.properties.name_3 || feature.properties.kecamatan);
        const kelurahanGADM = normalizeKelurahanName(feature.properties.name_4 || feature.properties.kelurahan);
        
        // Filter by kecamatan if selected
        if (kec_filt.length > 0) {
            const matchKec = kec_filt.some(k => normalizeKelurahanName(k) === kecamatanGADM);
            if (!matchKec) return false;
        }
        
        // Filter by kelurahan if selected
        if (kel_filt.length > 0) {
            const matchKel = kel_filt.some(k => normalizeKelurahanName(k) === kelurahanGADM);
            if (!matchKel) return false;
        }
        
        return true;
    });
    
    console.log('[DEBUG] Filtered features (by kec/kel):', filteredFeatures.length);
    
    // Create gap analysis layer
    let coveredCount = 0;
    let gapCount = 0;
    
    gapAnalysisLayer = L.geoJSON({
        type: 'FeatureCollection',
        features: filteredFeatures
    }, {
        // FIX 1: Canvas Renderer with Large Padding (prevent white cutoff/glitch)
        renderer: L.canvas({ padding: 0.5 }), // Draw 50% extra outside viewport
        
        style: function(feature) {
            const kelurahanGADM = feature.properties.name_4 || feature.properties.kelurahan;
            const kelurahanNormalized = normalizeKelurahanName(kelurahanGADM);
            
            const data = kelurahanData[kelurahanNormalized];
            
            if (data && data.stores.length > 0) {
                // COVERED - Has stores
                coveredCount++;
                return {
                    fillColor: data.color,
                    fillOpacity: 0.6,
                    color: data.color,
                    weight: 2,
                    opacity: 0.9
                };
            } else {
                // GAP - No stores
                gapCount++;
                return {
                    fillColor: '#475569',
                    fillOpacity: 0.6,
                    color: '#ef4444',
                    weight: 1,
                    opacity: 1,
                    dashArray: '4, 4'
                };
            }
        },
        onEachFeature: function(feature, layer) {
            const kelurahanGADM = feature.properties.name_4 || feature.properties.kelurahan;
            const kecamatanGADM = feature.properties.name_3 || feature.properties.kecamatan;
            const kelurahanNormalized = normalizeKelurahanName(kelurahanGADM);
            
            const data = kelurahanData[kelurahanNormalized];
            const storeCount = data ? data.stores.length : 0;
            
            // Show label only if:
            // 1. Has stores OR
            // 2. No kecamatan filter OR kecamatan matches
            // 3. No kelurahan filter OR kelurahan matches
            const shouldShowLabel = storeCount > 0 || 
                (kec_filt.length === 0 && kel_filt.length === 0) ||
                (kec_filt.length > 0 && kec_filt.some(k => normalizeKelurahanName(k) === normalizeKelurahanName(kecamatanGADM)));
            
            if (shouldShowLabel) {
                // Minimalist label (no background, no border)
                let labelHTML = '';
                if (storeCount > 0) {
                    labelHTML = `
                        <div style="
                            font-size: 10px;
                            font-weight: 700;
                            text-align: center;
                            color: #1f2937;
                            text-shadow: 
                                -1px -1px 0 white,
                                1px -1px 0 white,
                                -1px 1px 0 white,
                                1px 1px 0 white,
                                0 0 3px white;
                            white-space: nowrap;
                        ">
                            ${kelurahanGADM} (${storeCount})
                        </div>
                    `;
                } else if (kel_filt.length === 0) {
                    // Only show gap labels if no specific kelurahan filter
                    labelHTML = `
                        <div style="
                            font-size: 9px;
                            font-weight: 600;
                            text-align: center;
                            color: #6b7280;
                            text-shadow: 
                                -1px -1px 0 white,
                                1px -1px 0 white,
                                -1px 1px 0 white,
                                1px 1px 0 white,
                                0 0 3px white;
                            white-space: nowrap;
                        ">
                            ${kelurahanGADM}
                        </div>
                    `;
                }
                
                if (labelHTML) {
                    layer.bindTooltip(labelHTML, {
                        permanent: true,
                        direction: 'center',
                        className: 'gap-label-permanent',
                        interactive: false
                    });
                }
            }
            
            // Hover popup (always available)
            let hoverHTML = `<b>${kelurahanGADM}</b><br><small>${kecamatanGADM}</small><br>`;
            
            if (data && storeCount > 0) {
                hoverHTML += `<span style="color: #10b981; font-weight: bold;">${storeCount} toko</span><br>`;
                hoverHTML += `<span style="color: #6b7280;">Sales: ${Array.from(data.sales).join(', ')}</span>`;
            } else {
                hoverHTML += `<span style="color: #ef4444;">❌ BELUM DIGARAP</span>`;
            }
            
            layer.bindPopup(hoverHTML, {
                className: 'gap-tooltip-hover',
                closeButton: false,
                autoPan: false
            });
            
            layer.on('mouseover', function(e) { this.openPopup(); });
            layer.on('mouseout', function(e) { this.closePopup(); });
        }
    }).addTo(map);
    
    gapAnalysisLayer.bringToBack();
    
    // Add depo markers (grouped by day/pekan)
    addDepoMarkers(filteredPts, finalColoringBy);
    
    // STRICT: Auto-zoom ONLY on first render (not on filter change)
    if (gapModeFirstRender && gapAnalysisLayer && gapAnalysisLayer.getBounds().isValid()) {
        map.fitBounds(gapAnalysisLayer.getBounds(), {
            padding: [50, 50],
            maxZoom: 13,
            animate: true
        });
        gapModeFirstRender = false;  // Disable for subsequent filter changes
        console.log('[DEBUG] ✅ Gap map auto-fitted (first render)');
    } else {
        console.log('[DEBUG] Gap colors updated (no zoom - filter change)');
    }
    
    console.log(`[DEBUG] Gap Analysis Summary: ${coveredCount} covered, ${gapCount} gaps`);
}

function addDepoMarkers(filteredPts, finalColoringBy) {
    if (!window.currentDepoLat || !window.currentDepoLon) return;
    
    // Clear existing depo markers
    gapDepoMarkers.forEach(marker => {
        if (map) map.removeLayer(marker);
    });
    gapDepoMarkers = [];
    
    // Group by day for depo info
    const dayGroups = {};
    
    filteredPts.forEach(row => {
        const day = row.Hari;
        if (!dayGroups[day]) {
            dayGroups[day] = {
                stores: [],
                pekan: new Set()
            };
        }
        dayGroups[day].stores.push(row);
        
        if (row.Visit_Ganjil) dayGroups[day].pekan.add('Ganjil');
        if (row.Visit_Genap) dayGroups[day].pekan.add('Genap');
    });
    
    // Determine primary color (use first group's color)
    const firstDay = Object.keys(dayGroups)[0];
    let primaryColor = '#3b82f6'; // Default blue
    
    if (firstDay) {
        const firstGroup = dayGroups[firstDay];
        if (finalColoringBy === 'Day') {
            primaryColor = getColor(firstDay);
        } else if (finalColoringBy === 'Cycle') {
            const cycleType = firstGroup.pekan.size === 2 ? 'Weekly' : Array.from(firstGroup.pekan)[0];
            primaryColor = getColor(cycleType);
        } else {
            primaryColor = getColor(firstGroup.stores[0].Sales_Name);
        }
    }
    
    // Create SINGLE depo marker at exact location
    const depoIcon = L.divIcon({
        className: 'custom-depo-icon',
        html: `
            <div style="
                background: ${primaryColor};
                color: white;
                border: 3px solid white;
                border-radius: 50%;
                width: 36px;
                height: 36px;
                display: flex;
                align-items: center;
                justify-content: center;
                font-weight: bold;
                font-size: 16px;
                box-shadow: 0 3px 10px rgba(0,0,0,0.5);
            ">
                <i class="fas fa-warehouse"></i>
            </div>
        `,
        iconSize: [36, 36],
        iconAnchor: [18, 18]
    });
    
    // Build popup content with all days
    let popupHTML = '<div class="text-center" style="min-width: 150px;"><b><i class="fas fa-warehouse mr-1"></i> DEPO</b><br><hr class="my-1">';
    
    Object.keys(dayGroups).sort((a, b) => {
        const days = ['Senin', 'Selasa', 'Rabu', 'Kamis', 'Jumat', 'Sabtu'];
        return days.indexOf(a) - days.indexOf(b);
    }).forEach(day => {
        const group = dayGroups[day];
        const pekanText = Array.from(group.pekan).join('/');
        const count = group.stores.length;
        
        // Get color for this day
        let dayColor;
        if (finalColoringBy === 'Day') {
            dayColor = getColor(day);
        } else if (finalColoringBy === 'Cycle') {
            const cycleType = group.pekan.size === 2 ? 'Weekly' : Array.from(group.pekan)[0];
            dayColor = getColor(cycleType);
        } else {
            dayColor = getColor(group.stores[0].Sales_Name);
        }
        
        popupHTML += `
            <div class="flex items-center justify-between gap-2 py-1 text-xs">
                <div class="flex items-center gap-1">
                    <div style="width: 12px; height: 12px; background: ${dayColor}; border-radius: 50%; border: 1px solid white;"></div>
                    <span class="font-bold">${day}</span>
                </div>
                <span class="text-gray-500 text-[10px]">${pekanText}</span>
                <span class="text-green-600 font-bold">${count}</span>
            </div>
        `;
    });
    
    const totalStores = filteredPts.length;
    popupHTML += `<hr class="my-1"><div class="text-xs font-bold text-blue-600">Total: ${totalStores} toko</div></div>`;
    
    const marker = L.marker([window.currentDepoLat, window.currentDepoLon], { icon: depoIcon })
        .bindPopup(popupHTML, {
            maxWidth: 250,
            className: 'depo-popup'
        })
        .addTo(map);
    
    // Store reference for cleanup
    gapDepoMarkers.push(marker);
    
    console.log('[DEBUG] Created 1 depo marker with', Object.keys(dayGroups).length, 'days');
}

// =======================================================
// --- CASCADING MULTI-SELECT FILTER LOGIC --------------
// =======================================================

let mapFilters = {
    role: [],
    sales: [],
    hari: [],
    // Convention: empty array means "All" (same as other filters)
    pekan: [],
    kecamatan: [],
    kelurahan: []
};

function toggleFilterDropdown(filterName) {
    const dropdown = document.getElementById(`dropdown-${filterName}`);
    const allDropdowns = document.querySelectorAll('[id^="dropdown-"]');
    
    // Close all other dropdowns
    allDropdowns.forEach(d => {
        if (d.id !== `dropdown-${filterName}`) {
            d.classList.add('hidden');
        }
    });
    
    // Toggle current dropdown
    dropdown.classList.toggle('hidden');
}

// Close dropdowns when clicking outside
document.addEventListener('click', (e) => {
    if (!e.target.closest('.filter-btn') && !e.target.closest('[id^="dropdown-"]')) {
        document.querySelectorAll('[id^="dropdown-"]').forEach(d => d.classList.add('hidden'));
    }
});

function updateMapFilter(filterName, checkbox) {
    const value = checkbox.value;
    
    console.log(`[DEBUG] updateMapFilter: ${filterName} = ${value}, checked = ${checkbox.checked}`);
    
    if (checkbox.checked) {
        // Handle "All" option
        if (value === 'all' || value === 'All') {
            console.log(`[DEBUG] Selecting All for ${filterName}`);
            mapFilters[filterName] = [];
            // Uncheck all other checkboxes
            document.querySelectorAll(`.filter-checkbox-${filterName}`).forEach(cb => {
                if (cb.value !== value) cb.checked = false;
            });
        } else {
            // Uncheck "All" if exists
            const allCheckbox = document.querySelector(`.filter-checkbox-${filterName}[value="all"], .filter-checkbox-${filterName}[value="All"]`);
            if (allCheckbox) allCheckbox.checked = false;

            // Add to selection
            if (!mapFilters[filterName].includes(value)) {
                mapFilters[filterName].push(value);
            }
        }
    } else {
        // Unchecking
        mapFilters[filterName] = mapFilters[filterName].filter(v => v !== value);

        // If nothing selected, check "All"
        if (mapFilters[filterName].length === 0) {
            const allCheckbox = document.querySelector(`.filter-checkbox-${filterName}[value="all"], .filter-checkbox-${filterName}[value="All"]`);
            if (allCheckbox) allCheckbox.checked = true;
        }
    }
    
    console.log(`[DEBUG] mapFilters.${filterName} =`, mapFilters[filterName]);
    
    // Update badge
    updateFilterBadge(filterName);
    
    // Cascade to dependent filters
    cascadeFilters(filterName);
    
    // Render map
    renderMap();
    
    // Update gap colors if gap mode is active
    if (isGapModeActive) {
        updateGapColors();
    }
}

function updateFilterBadge(filterName) {
    const badge = document.getElementById(`${filterName}-badge`);
    if (!badge) return;
    
    const count = mapFilters[filterName].length;
    
    if (count === 0) {
        badge.textContent = 'All';
        badge.className = 'bg-gray-100 text-gray-800 px-1.5 py-0.5 rounded';
    } else if (count === 1) {
        const val = mapFilters[filterName][0];
        badge.textContent = val.length > 15 ? val.substring(0, 13) + '..' : val;
        badge.className = getBadgeClassForFilter(filterName);
    } else {
        badge.textContent = `${count} selected`;
        badge.className = getBadgeClassForFilter(filterName);
    }
}

function getBadgeClassForFilter(filterName) {
    const colors = {
        'role': 'bg-blue-100 text-blue-800',
        'sales': 'bg-green-100 text-green-800',
        'hari': 'bg-purple-100 text-purple-800',
        'pekan': 'bg-orange-100 text-orange-800',
        'kecamatan': 'bg-red-100 text-red-800',
        'kelurahan': 'bg-indigo-100 text-indigo-800'
    };
    return `${colors[filterName] || 'bg-gray-100 text-gray-800'} px-1.5 py-0.5 rounded`;
}

function cascadeFilters(changedFilter) {
    // When a filter changes, reset dependent filters and repopulate
    
    if (changedFilter === 'role') {
        // Reset all downstream filters
        mapFilters.sales = [];
        mapFilters.hari = [];
        mapFilters.kecamatan = [];
        mapFilters.kelurahan = [];
        
        // Repopulate dependent filters
        populateSalesFilter();
        populateHariFilter();
        populateKecamatanFilter();
        populateKelurahanFilter();
        
        // Update badges
        updateFilterBadge('sales');
        updateFilterBadge('hari');
        updateFilterBadge('kecamatan');
        updateFilterBadge('kelurahan');
    }
    
    if (changedFilter === 'sales') {
        // Reset downstream filters
        mapFilters.hari = [];
        mapFilters.kecamatan = [];
        mapFilters.kelurahan = [];
        
        // Repopulate dependent filters
        populateHariFilter();
        populatePekanFilter();
        populateKecamatanFilter();
        populateKelurahanFilter();
        
        // Update badges
        updateFilterBadge('hari');
        updateFilterBadge('kecamatan');
        updateFilterBadge('kelurahan');
    }
    
    if (changedFilter === 'hari' || changedFilter === 'pekan') {
        // These don't cascade down, but might affect kecamatan/kelurahan availability
        populateKecamatanFilter();
        populateKelurahanFilter();
    }
    
    if (changedFilter === 'kecamatan') {
        // Reset kelurahan
        mapFilters.kelurahan = [];
        
        // Repopulate kelurahan
        populateKelurahanFilter();
        
        // Update badge
        updateFilterBadge('kelurahan');
    }
}

function populateAllFilters() {
    console.log('[DEBUG] populateAllFilters called');
    populateRoleFilter();
    populateSalesFilter();
    populateHariFilter();
    populatePekanFilter();
    populateKecamatanFilter();
    populateKelurahanFilter();
    
    // Update all badges
    updateFilterBadge('role');
    updateFilterBadge('sales');
    updateFilterBadge('hari');
    updateFilterBadge('pekan');
    updateFilterBadge('kecamatan');
    updateFilterBadge('kelurahan');
}

function populateRoleFilter() {
    if (!globalData || !globalData.length) return;
    
    const roles = [...new Set(globalData.map(r => r.role_type))].sort();
    const dropdown = document.getElementById('dropdown-role');
    
    const isAllSelected = mapFilters.role.length === 0;
    
    let html = `<label class="flex items-center gap-2 p-1.5 hover:bg-gray-50 rounded cursor-pointer text-xs font-bold border-b mb-1">
        <input type="checkbox" value="All" onchange="updateMapFilter('role', this)" class="filter-checkbox-role" ${isAllSelected ? 'checked' : ''}>
        <span>✓ Semua Role</span>
    </label>`;
    
    roles.forEach(role => {
        const checked = !isAllSelected && mapFilters.role.includes(role) ? 'checked' : '';
        html += `<label class="flex items-center gap-2 p-1.5 hover:bg-gray-50 rounded cursor-pointer text-xs">
            <input type="checkbox" value="${role}" onchange="updateMapFilter('role', this)" class="filter-checkbox-role" ${checked}>
            <span>${role}</span>
        </label>`;
    });
    
    dropdown.innerHTML = html;
    updateFilterBadge('role');
}

function populateSalesFilter() {
    if (!globalData || !globalData.length) return;
    
    // Filter by selected roles
    let filtered = globalData;
    if (mapFilters.role.length > 0) {
        filtered = filtered.filter(r => mapFilters.role.includes(r.role_type));
    }
    
    const salesSet = [...new Set(filtered.map(r => getCleanSalesName(r.Sales_Name)))].sort();
    const dropdown = document.getElementById('dropdown-sales');
    
    const isAllSelected = mapFilters.sales.length === 0;
    
    let html = `<label class="flex items-center gap-2 p-1.5 hover:bg-gray-50 rounded cursor-pointer text-xs font-bold border-b mb-1">
        <input type="checkbox" value="All" onchange="updateMapFilter('sales', this)" class="filter-checkbox-sales" ${isAllSelected ? 'checked' : ''}>
        <span>✓ Semua Sales</span>
    </label>`;
    
    salesSet.forEach(sales => {
        const checked = !isAllSelected && mapFilters.sales.includes(sales) ? 'checked' : '';
        html += `<label class="flex items-center gap-2 p-1.5 hover:bg-gray-50 rounded cursor-pointer text-xs">
            <input type="checkbox" value="${sales}" onchange="updateMapFilter('sales', this)" class="filter-checkbox-sales" ${checked}>
            <span>${sales}</span>
        </label>`;
    });
    
    dropdown.innerHTML = html;
    updateFilterBadge('sales');
}

function populateHariFilter() {
    if (!globalData || !globalData.length) return;
    
    // Filter by selected roles and sales
    let filtered = globalData;
    if (mapFilters.role.length > 0) {
        filtered = filtered.filter(r => mapFilters.role.includes(r.role_type));
    }
    if (mapFilters.sales.length > 0) {
        filtered = filtered.filter(r => mapFilters.sales.includes(getCleanSalesName(r.Sales_Name)));
    }
    
    const hariSet = [...new Set(filtered.map(r => r.Hari))].sort((a, b) => {
        const days = ['Senin', 'Selasa', 'Rabu', 'Kamis', 'Jumat', 'Sabtu'];
        return days.indexOf(a) - days.indexOf(b);
    });
    
    const dropdown = document.getElementById('dropdown-hari');
    const isAllSelected = mapFilters.hari.length === 0;
    
    let html = `<label class="flex items-center gap-2 p-1.5 hover:bg-gray-50 rounded cursor-pointer text-xs font-bold border-b mb-1">
        <input type="checkbox" value="All" onchange="updateMapFilter('hari', this)" class="filter-checkbox-hari" ${isAllSelected ? 'checked' : ''}>
        <span>✓ Semua Hari</span>
    </label>`;
    
    hariSet.forEach(hari => {
        const checked = !isAllSelected && mapFilters.hari.includes(hari) ? 'checked' : '';
        html += `<label class="flex items-center gap-2 p-1.5 hover:bg-gray-50 rounded cursor-pointer text-xs">
            <input type="checkbox" value="${hari}" onchange="updateMapFilter('hari', this)" class="filter-checkbox-hari" ${checked}>
            <span>${hari}</span>
        </label>`;
    });
    
    dropdown.innerHTML = html;
    updateFilterBadge('hari');
}

function populatePekanFilter() {
    // Pekan is static (HTML), only sync checked state from mapFilters.pekan
    const allCheckbox = document.querySelector('.filter-checkbox-pekan[value="all"]');
    if (allCheckbox && mapFilters.pekan.length === 0) {
        allCheckbox.checked = true;
        document.querySelector('.filter-checkbox-pekan[value="ganjil"]').checked = false;
        document.querySelector('.filter-checkbox-pekan[value="genap"]').checked = false;
    }
    if (mapFilters.pekan.length > 0) {
        if (allCheckbox) allCheckbox.checked = false;
        const gan = document.querySelector('.filter-checkbox-pekan[value="ganjil"]');
        const gen = document.querySelector('.filter-checkbox-pekan[value="genap"]');
        if (gan) gan.checked = mapFilters.pekan.includes('ganjil');
        if (gen) gen.checked = mapFilters.pekan.includes('genap');
    }
}

function populateKecamatanFilter() {
    if (!globalData || !globalData.length) return;
    
    // Filter by selected roles and sales
    let filtered = globalData;
    if (mapFilters.role.length > 0) {
        filtered = filtered.filter(r => mapFilters.role.includes(r.role_type));
    }
    if (mapFilters.sales.length > 0) {
        filtered = filtered.filter(r => mapFilters.sales.includes(getCleanSalesName(r.Sales_Name)));
    }
    
    const kecamatanSet = [...new Set(filtered.map(r => r.kecamatan).filter(k => k))].sort();
    const dropdown = document.getElementById('dropdown-kecamatan');
    const isAllSelected = mapFilters.kecamatan.length === 0;
    
    let html = `<label class="flex items-center gap-2 p-1.5 hover:bg-gray-50 rounded cursor-pointer text-xs font-bold border-b mb-1">
        <input type="checkbox" value="All" onchange="updateMapFilter('kecamatan', this)" class="filter-checkbox-kecamatan" ${isAllSelected ? 'checked' : ''}>
        <span>✓ Semua Kecamatan</span>
    </label>`;
    
    kecamatanSet.forEach(kec => {
        const checked = !isAllSelected && mapFilters.kecamatan.includes(kec) ? 'checked' : '';
        html += `<label class="flex items-center gap-2 p-1.5 hover:bg-gray-50 rounded cursor-pointer text-xs">
            <input type="checkbox" value="${kec}" onchange="updateMapFilter('kecamatan', this)" class="filter-checkbox-kecamatan" ${checked}>
            <span>${kec}</span>
        </label>`;
    });
    
    dropdown.innerHTML = html;
    updateFilterBadge('kecamatan');
}

function populateKelurahanFilter() {
    if (!globalData || !globalData.length) return;
    
    // Filter by kecamatan if selected
    let filtered = globalData;
    if (mapFilters.role.length > 0) {
        filtered = filtered.filter(r => mapFilters.role.includes(r.role_type));
    }
    if (mapFilters.sales.length > 0) {
        filtered = filtered.filter(r => mapFilters.sales.includes(getCleanSalesName(r.Sales_Name)));
    }
    if (mapFilters.kecamatan.length > 0) {
        filtered = filtered.filter(r => mapFilters.kecamatan.includes(r.kecamatan));
    }
    
    const kelurahanSet = [...new Set(filtered.map(r => r.kelurahan).filter(k => k))].sort();
    const dropdown = document.getElementById('dropdown-kelurahan');
    const isAllSelected = mapFilters.kelurahan.length === 0;
    
    let html = `<label class="flex items-center gap-2 p-1.5 hover:bg-gray-50 rounded cursor-pointer text-xs font-bold border-b mb-1">
        <input type="checkbox" value="All" onchange="updateMapFilter('kelurahan', this)" class="filter-checkbox-kelurahan" ${isAllSelected ? 'checked' : ''}>
        <span>✓ Semua Kelurahan</span>
    </label>`;
    
    kelurahanSet.forEach(kel => {
        const checked = !isAllSelected && mapFilters.kelurahan.includes(kel) ? 'checked' : '';
        html += `<label class="flex items-center gap-2 p-1.5 hover:bg-gray-50 rounded cursor-pointer text-xs">
            <input type="checkbox" value="${kel}" onchange="updateMapFilter('kelurahan', this)" class="filter-checkbox-kelurahan" ${checked}>
            <span>${kel}</span>
        </label>`;
    });
    
    dropdown.innerHTML = html;
    updateFilterBadge('kelurahan');
}

function updateMapSlicers() {
    if (!globalData || !globalData.length) return;
    
    // Populate all multi-select filters with cascading logic
    populateAllFilters();
    updateBulkSelectors();
}

// OLD CODE REMOVED - Deprecated functions
// updateSalesSlicer() and updateKelurahanSlicer() have been removed
// These functions were deprecated and replaced with multi-select filters
// Use populateSalesFilter() and populateKelurahanFilter() directly if needed

function renderLegend(coloringBy, colorMap) {
    const legendDiv = document.getElementById('map-legend');
    let h = `<p class="font-bold border-b mb-1">Color by ${coloringBy}</p>`;
    for (const [key, color] of Object.entries(colorMap)) {
        if (!key || key === 'undefined') continue; 
        let label = key;
        if (coloringBy === 'Sales') label = getCleanSalesName(key);
        else if (coloringBy === 'Cycle') label = key.split('_').pop(); 
        h += `<div class="flex items-center"><span style="background:${color}; width:10px; height:10px; display:inline-block; margin-right:5px; border: 1px solid #333;"></span> ${label}</div>`;
    }
    legendDiv.innerHTML = h;
}

// Helper: Ambil nomor urut yang benar berdasarkan filter pekan
function getOrderNumber(row, pekanFilter) {
    // pekanFilter bisa array atau string
    const filterArray = Array.isArray(pekanFilter) ? pekanFilter : [pekanFilter];
    
    // Jika hanya genap yang dipilih
    if (filterArray.includes('genap') && !filterArray.includes('ganjil')) {
        return row.Urutan_Genap || 0;
    }
    // Jika hanya ganjil yang dipilih
    if (filterArray.includes('ganjil') && !filterArray.includes('genap')) {
        return row.Urutan_Ganjil || 0;
    }
    // Untuk default (All) atau multiple selection: prioritas Ganjil, fallback Genap
    return row.Urutan_Ganjil || row.Urutan_Genap || 0;
}

function renderMap() {
    if(!globalData.length) return;
    
    // If gap mode is active, don't render normal markers/routes
    // Gap mode handles its own visualization
    if (isGapModeActive) {
        console.log('[DEBUG] renderMap skipped - Gap Mode active');
        return;
    }
    
    // Check if plan is optimized (status = "optimized" or check visit_order pattern)
    const isOptimized = window.currentPlanStatus === 'optimized' || 
                       (globalData.length > 0 && checkIfOptimized(globalData));
    
    // Check toggle switch state (default: show lines if optimized, hide if not)
    const toggleSwitch = document.getElementById('toggle-route-lines');
    const showRouteLines = toggleSwitch ? toggleSwitch.checked : (isOptimized || false);
    
    console.log('[RENDER] Plan optimized:', isOptimized, 'Show route lines:', showRouteLines);
    
    // PERSISTENT LAYER GROUP: Clear all markers and polylines (clean slate)
    // CRITICAL: Clear before rendering to remove old polylines when toggle is off
    if (window.mainMarkersLayer) {
        window.mainMarkersLayer.clearLayers();
        console.log('[DEBUG] ✅ mainMarkersLayer cleared (persistent) - Show route lines:', showRouteLines);
    }

    // Use multi-select filters
    const r_filt = mapFilters.role;
    const s_filt = mapFilters.sales;
    const h_filt = mapFilters.hari;
    const p_filt = mapFilters.pekan;
    const kec_filt = mapFilters.kecamatan;
    const kel_filt = mapFilters.kelurahan;
    
    // Filtering Data with multi-select logic
    let filteredPts = globalData.filter(row => {
        // Role filter (multi)
        if(r_filt.length > 0 && !r_filt.includes(row.role_type)) return false;
        
        // Sales filter (multi)
        if(s_filt.length > 0 && !s_filt.includes(getCleanSalesName(row.Sales_Name))) return false;
        
        // Hari filter (multi)
        if(h_filt.length > 0 && !h_filt.includes(row.Hari)) return false;
        
        // Kecamatan filter (multi)
        if(kec_filt.length > 0 && !kec_filt.includes(row.kecamatan)) return false;
        
        // Kelurahan filter (multi)
        if(kel_filt.length > 0 && !kel_filt.includes(row.kelurahan)) return false;
        
    // Pekan filter (multi). Convention: empty means "All".
    if (p_filt.length > 0) {
        let showPekan = false;
        if (p_filt.includes('ganjil') && row.Visit_Ganjil) showPekan = true;
        if (p_filt.includes('genap') && row.Visit_Genap) showPekan = true;
        if (!showPekan) return false;
    }
        
        return true;
    });

    // --- LOGIC SORTING ---
    // Jika filter spesifik aktif, urutkan berdasarkan Visit Order
    const isSingleSales = s_filt.length === 1;
    const isSingleHari = h_filt.length === 1;
    
    if (isSingleSales && isSingleHari) {
        const isGenap = p_filt.includes('genap') && !p_filt.includes('ganjil');
        filteredPts.sort((a,b) => (isGenap ? a.Urutan_Genap - b.Urutan_Genap : a.Urutan_Ganjil - b.Urutan_Ganjil));
    }

    // --- RENDER KE PETA ---
    const grouped = {}; 
    const activeColorMap = {};
    const finalColoringBy = (isSingleSales && isSingleHari) ? 'Cycle' : (isSingleSales) ? 'Day' : 'Sales';
    
    console.log('[DEBUG] Coloring by:', finalColoringBy, 'isSingleSales:', isSingleSales, 'isSingleHari:', isSingleHari);

    filteredPts.forEach(row => {
        let groupKey = row.Sales_Name + '_' + row.Hari;
        
        // Determine color based on coloring strategy
        let color;
        let colorKey;
        
        if (finalColoringBy === 'Day') {
            // Color by Day (when single sales selected)
            colorKey = row.Hari;
            color = getColor(row.Hari);
        } else if (finalColoringBy === 'Cycle') {
            // Color by Cycle (when single sales + single day)
            const cycleType = (row.Visit_Ganjil && row.Visit_Genap) ? 'Weekly' : (row.Visit_Ganjil ? 'Ganjil' : 'Genap');
            colorKey = cycleType;
            color = getColor(cycleType);
        } else {
            // Color by Sales (default)
            colorKey = row.Sales_Name;
            color = getColor(row.Sales_Name);
        }
        
        if(!grouped[groupKey]) grouped[groupKey] = { pts: [], color: color };
        
        // Simpan data untuk digambar
        grouped[groupKey].pts.push(row);
        
        // Update Legend Colors
        activeColorMap[colorKey] = color;
    });

    // 1. Gambar Garis (Polyline) - Hanya jika showRouteLines = true
    if (showRouteLines) {
        console.log('[RENDER] Drawing polylines for', Object.keys(grouped).length, 'groups');
        Object.values(grouped).forEach(g => {
            // Urutkan lagi per grup biar garisnya nyambung urut
            g.pts.sort((a,b) => getOrderNumber(a, p_filt) - getOrderNumber(b, p_filt)); 
            
            const latlngs = g.pts.map(r => [r.latitude, r.longitude]);
            if(window.currentDepoLat && window.currentDepoLon) {
                 // Opsional: Tarik garis dari Depo ke Toko pertama
                 latlngs.unshift([window.currentDepoLat, window.currentDepoLon]);
            }

            if(latlngs.length > 1) {
                L.polyline(latlngs, {
                    color: g.color, 
                    weight: 2,         // TIPIS
                    opacity: 0.6,      // AGAK TRANSPARAN
                    dashArray: '5, 10' // PUTUS-PUTUS (5px garis, 10px spasi)
                }).addTo(window.mainMarkersLayer);  // PERSISTENT: Add to LayerGroup
            }
        });
    } else {
        console.log('[RENDER] Skipping polylines - showRouteLines is false');
    }

    // 2. Add Depo Marker (if depot location available)
    if (window.currentDepoLat && window.currentDepoLon) {
        const depoIcon = L.divIcon({
            className: 'custom-depo-icon',
            html: `
                <div style="
                    background: #059669;
                    color: white;
                    border: 3px solid white;
                    border-radius: 50%;
                    width: 32px;
                    height: 32px;
                    display: flex;
                    align-items: center;
                    justify-content: center;
                    font-weight: bold;
                    font-size: 16px;
                    box-shadow: 0 3px 10px rgba(0,0,0,0.5);
                    z-index: 1000;
                ">
                    <i class="fas fa-warehouse"></i>
                </div>
            `,
            iconSize: [32, 32],
            iconAnchor: [16, 16]
        });
        
        L.marker([window.currentDepoLat, window.currentDepoLon], { icon: depoIcon })
            .bindPopup(`
                <div class="text-center" style="padding: 8px;">
                    <b style="font-size: 14px;"><i class="fas fa-warehouse mr-1"></i>${window.currentDepoName || 'DEPO'}</b>
                </div>
            `)
            .addTo(window.mainMarkersLayer);  // PERSISTENT: Add to LayerGroup
    }

    // 3. Gambar Marker Toko (Nomor Urut)
    let renderedMarkers = 0;
    let skippedMarkers = 0;
    
    filteredPts.forEach((r, index) => {
        // Skip if coordinates are invalid
        if (!r.latitude || !r.longitude || r.latitude === 0 || r.longitude === 0) {
            skippedMarkers++;
            console.warn(`[DEBUG] Skipping store ${r.customer_code} - invalid coordinates:`, r.latitude, r.longitude);
            return;
        }
        
        const order = getOrderNumber(r, p_filt);
        
        // Determine marker color using same logic as polyline
        let markerColor;
        if (finalColoringBy === 'Day') {
            markerColor = getColor(r.Hari);
        } else if (finalColoringBy === 'Cycle') {
            const cycleType = (r.Visit_Ganjil && r.Visit_Genap) ? 'Weekly' : (r.Visit_Ganjil ? 'Ganjil' : 'Genap');
            markerColor = getColor(cycleType);
        } else {
            markerColor = getColor(r.Sales_Name);
        }

        // Render marker based on optimization status
        let markerIcon;
        if (isOptimized && showRouteLines) {
            // Optimized: Show numbered marker
            markerIcon = L.divIcon({
                className: 'custom-number-marker',
                html: `<div class="number-icon" style="color:${markerColor}; border-color:${markerColor};">${order}</div>`,
                iconSize: [18, 18],
                iconAnchor: [9, 9]
            });
        } else {
            // Not optimized: Show simple scatter plot (dot without number)
            markerIcon = L.divIcon({
                className: 'custom-scatter-marker',
                html: `<div style="
                    width: 12px;
                    height: 12px;
                    border-radius: 50%;
                    background-color: ${markerColor};
                    border: 2px solid white;
                    box-shadow: 0 2px 4px rgba(0,0,0,0.3);
                "></div>`,
                iconSize: [12, 12],
                iconAnchor: [6, 6]
            });
        }

        // Determine pekan text
        let pekanText = '';
        if (r.Visit_Ganjil && r.Visit_Genap) {
            pekanText = 'Weekly';
        } else if (r.Visit_Ganjil) {
            pekanText = 'Pekan Ganjil';
        } else if (r.Visit_Genap) {
            pekanText = 'Pekan Genap';
        }

        const marker = L.marker([r.latitude, r.longitude], { icon: markerIcon })
         .bindPopup(`
             <div style="min-width: 180px; font-size: 10px;">
                <div style="font-size: 12px; font-weight: bold; margin-bottom: 6px; border-bottom: 1px solid #e5e7eb; padding-bottom: 4px;">
                    #${order} • ${escapeHtml(r.customer_name || '')}
                </div>
                 <div style="display: flex; flex-direction: column; gap: 3px; margin-bottom: 8px;">
                     <div style="display: flex; align-items: center; gap: 6px;">
                         <span style="color: #6b7280; width: 16px;"><i class="fas fa-user"></i></span>
                         <span style="font-weight: 600;">${getSalesDisplayName(r.Sales_Name)}</span>
                     </div>
                     <div style="display: flex; align-items: center; gap: 6px;">
                         <span style="color: #6b7280; width: 16px;"><i class="fas fa-calendar"></i></span>
                         <span>${r.Hari}</span>
                     </div>
                     <div style="display: flex; align-items: center; gap: 6px;">
                         <span style="color: #6b7280; width: 16px;"><i class="fas fa-sync-alt"></i></span>
                         <span>${pekanText}</span>
                     </div>
                     <div style="display: flex; align-items: center; gap: 6px;">
                         <span style="color: #6b7280; width: 16px;"><i class="fas fa-map-marker-alt"></i></span>
                         <span>${r.kelurahan}</span>
                     </div>
                 </div>
                <div class="space-y-2">
                    <button onclick="openAdjustmentModal(${JSON.stringify(r.customer_code)})" 
                        class="w-full bg-blue-600 text-white px-3 py-1.5 rounded text-xs font-bold shadow hover:bg-blue-700 transition">
                        <i class="fas fa-exchange-alt mr-1"></i> Pindahkan
                    </button>
                    <div class="flex gap-2">
                        <button onclick="openSwapModal(${JSON.stringify(r.customer_code)})" 
                            class="flex-1 bg-purple-600 text-white px-2 py-1.5 rounded text-xs font-bold shadow hover:bg-purple-700 transition">
                            <i class="fas fa-sync-alt mr-1"></i> Tukar
                        </button>
                        <button onclick="openCloneModal(${JSON.stringify(r.customer_code)})" 
                            class="flex-1 bg-indigo-600 text-white px-2 py-1.5 rounded text-xs font-bold shadow hover:bg-indigo-700 transition">
                            <i class="fas fa-copy mr-1"></i> Clone
                        </button>
                    </div>
                    <button onclick="removeStoreFromPlan(${JSON.stringify(r.customer_code)})" 
                        class="w-full bg-red-600 text-white px-3 py-1.5 rounded text-xs font-bold shadow hover:bg-red-700 transition">
                        <i class="fas fa-trash-alt mr-1"></i> Hapus
                    </button>
                </div>
             </div>
         `)
         .addTo(window.mainMarkersLayer);  // STRICT: Use LayerGroup
         
        // Store reference for highlight functionality
        marker._storeData = r;
        marker._storeIndex = index;
        
        // Add click handler for highlight mode
        marker.on('click', function() {
            highlightStore(index, r);
        });
        
        renderedMarkers++;
    });
    
    // Log marker statistics
    console.log(`[DEBUG] Markers: ${renderedMarkers} rendered, ${skippedMarkers} skipped (invalid coords), ${filteredPts.length} total filtered`);

    // 4. Render List di Kanan (Sidebar)
    renderSideList(filteredPts);

    // 5. Update Stats & Legend
    document.getElementById('map-stats').innerText = `Total Visit: ${filteredPts.length}`;
    renderLegend(finalColoringBy, activeColorMap);

    // 6. Fit Bounds (Only on initial render, not on filter change)
    if(mapInitialRender && filteredPts.length) {
        const group = new L.featureGroup(Object.values(map._layers).filter(l => l.getLatLng));
        map.fitBounds(group.getBounds(), {padding: [50, 50], maxZoom: 14});
        mapInitialRender = false; // Disable auto-zoom for subsequent renders
    }
    
    // 7. Load Boundaries (if enabled and checkbox is checked)
    // CRITICAL: Only load if checkbox is checked, otherwise boundaries will be loaded even when toggle is off
    const boundaryCheckbox = document.getElementById('show_boundaries');
    if (currentDepoId && boundaryCheckbox && boundaryCheckbox.checked) {
        loadBoundaries(currentDepoId, 'kelurahan');
    } else if (boundaryCheckbox && !boundaryCheckbox.checked) {
        // Ensure boundaries are removed if checkbox is unchecked
        if (boundaryLayer && map) {
            map.removeLayer(boundaryLayer);
            boundaryLayer = null;
        }
    }
}

// --- FUNGSI BARU: SIDEBAR LIST ---
let selectedStoreIndex = null; // Track selected store for highlight
let currentSidebarData = []; // Store current data for highlight function

function renderSideList(data) {
    const container = document.getElementById('store-list-container');
    const countBadge = document.getElementById('list-count');
    
    if (!container || !countBadge) return; // Guard jika element belum ada
    
    // Store data globally for highlight function
    currentSidebarData = data;
    
    container.innerHTML = '';
    countBadge.innerText = data.length;

    // Use mapFilters.pekan for ordering
    const p_filt = mapFilters.pekan;

    // Limit sidebar to 100 for performance (can use filters to find specific stores)
    const limit = 100;
    const displayData = data.slice(0, limit);

    // Need to determine coloring strategy (same as map)
    const s_filt = mapFilters.sales;
    const h_filt = mapFilters.hari;
    const isSingleSales = s_filt.length === 1;
    const isSingleHari = h_filt.length === 1;
    const finalColoringBy = (isSingleSales && isSingleHari) ? 'Cycle' : (isSingleSales) ? 'Day' : 'Sales';
    
    displayData.forEach((r, index) => {
        const order = getOrderNumber(r, p_filt);
        
        // Determine badge color using same logic as map
        let badgeColor;
        if (finalColoringBy === 'Day') {
            badgeColor = getColor(r.Hari);
        } else if (finalColoringBy === 'Cycle') {
            const cycleType = (r.Visit_Ganjil && r.Visit_Genap) ? 'Weekly' : (r.Visit_Ganjil ? 'Ganjil' : 'Genap');
            badgeColor = getColor(cycleType);
        } else {
            badgeColor = getColor(r.Sales_Name);
        }
        
        // Determine pekan text
        let pekanText = '';
        if (r.Visit_Ganjil && r.Visit_Genap) {
            pekanText = 'Weekly';
        } else if (r.Visit_Ganjil) {
            pekanText = 'Ganjil';
        } else if (r.Visit_Genap) {
            pekanText = 'Genap';
        }
        
        const html = `
            <div class="store-card" data-store-index="${index}" onclick="highlightStore(${index}, null)" style="cursor: pointer;">
                <div style="display: flex; align-items: start; gap: 8px;">
                    <div class="seq-badge flex-shrink-0" style="background-color:${badgeColor}">#${order}</div>
                    <div style="flex: 1; min-width: 0;">
                        <div style="font-size: 9px; font-weight: bold; color: #1e293b; margin-bottom: 4px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap;" title="${escapeHtml(r.customer_name || '')}">
                            ${escapeHtml(r.customer_code || '')} - ${escapeHtml(r.customer_name || '')}
                        </div>
                        <div style="display: flex; align-items: center; gap: 6px; font-size: 8px; color: #64748b; margin-bottom: 2px;">
                            <span style="width: 14px;"><i class="fas fa-user"></i></span>
                            <span>${getSalesDisplayName(r.Sales_Name)}</span>
                            <span>•</span>
                            <span><i class="fas fa-calendar"></i> ${r.Hari}</span>
                            <span>•</span>
                            <span><i class="fas fa-sync-alt"></i> ${pekanText}</span>
                        </div>
                        <div style="font-size: 7px; color: #94a3b8; font-style: italic;">
                            <i class="fas fa-map-marker-alt"></i> ${r.kelurahan}
                        </div>
                    </div>
                </div>
            </div>
        `;
        container.insertAdjacentHTML('beforeend', html);
    });

    // Jika data lebih dari 100 - Pesan eksplisit dengan instruksi
    if (data.length > limit) {
        container.insertAdjacentHTML('beforeend', `
            <div class="bg-yellow-50 border-l-4 border-yellow-400 p-3 mt-2">
                <div class="flex items-start gap-2">
                    <i class="fas fa-info-circle text-yellow-600 mt-0.5"></i>
                    <div class="text-xs text-yellow-800">
                        <p class="font-bold mb-1">Hanya 100 toko pertama yang ditampilkan</p>
                        <p class="text-yellow-700">
                            ${data.length - limit} toko lainnya tidak ditampilkan di sidebar ini. 
                            <strong>Gunakan filter di atas</strong> (Role, Sales, Hari, Kecamatan, Kelurahan) 
                            untuk menemukan toko spesifik yang Anda cari.
                        </p>
                    </div>
                </div>
            </div>
        `);
    }
}

// Highlight store on click
function highlightStore(index, storeData) {
    const container = document.getElementById('store-list-container');
    let allCards = document.querySelectorAll('.store-card');
    
    // If clicking same store, clear selection
    if (selectedStoreIndex === index) {
        selectedStoreIndex = null;
        allCards.forEach(card => {
            card.classList.remove('selected', 'dimmed');
        });
        return;
    }
    
    // Set new selection
    selectedStoreIndex = index;
    
    // Get store data
    const store = storeData || currentSidebarData[index];
    
    // Zoom map to location
    if (store && store.latitude && store.longitude && map) {
        map.flyTo([store.latitude, store.longitude], 16, {
            duration: 1,
            easeLinearity: 0.25
        });
        console.log(`[DEBUG] Zooming to store #${index}: ${store.customer_name}`);
    }
    
    // Check if store card exists in sidebar (might be outside 100 limit)
    let existingCard = null;
    allCards.forEach(card => {
        const cardIndex = parseInt(card.getAttribute('data-store-index'));
        if (cardIndex === index) {
            existingCard = card;
        }
    });
    
    // If store not in sidebar (index >= 100), create temporary card
    if (!existingCard && store && container) {
        console.log(`[DEBUG] Store #${index} not in sidebar (limit 100), creating temporary card`);
        
        // Determine color and pekan (same logic as renderSideList)
        const p_filt = mapFilters.pekan;
        const order = getOrderNumber(store, p_filt);
        
        const s_filt = mapFilters.sales;
        const h_filt = mapFilters.hari;
        const isSingleSales = s_filt.length === 1;
        const isSingleHari = h_filt.length === 1;
        const finalColoringBy = (isSingleSales && isSingleHari) ? 'Cycle' : (isSingleSales) ? 'Day' : 'Sales';
        
        let badgeColor;
        if (finalColoringBy === 'Day') {
            badgeColor = getColor(store.Hari);
        } else if (finalColoringBy === 'Cycle') {
            const cycleType = (store.Visit_Ganjil && store.Visit_Genap) ? 'Weekly' : (store.Visit_Ganjil ? 'Ganjil' : 'Genap');
            badgeColor = getColor(cycleType);
        } else {
            badgeColor = getColor(store.Sales_Name);
        }
        
        let pekanText = '';
        if (store.Visit_Ganjil && store.Visit_Genap) {
            pekanText = 'Weekly';
        } else if (store.Visit_Ganjil) {
            pekanText = 'Ganjil';
        } else if (store.Visit_Genap) {
            pekanText = 'Genap';
        }
        
        const tempCardHTML = `
            <div class="store-card selected" data-store-index="${index}" onclick="highlightStore(${index}, null)" style="cursor: pointer;">
                <div style="display: flex; align-items: start; gap: 8px;">
                    <div class="seq-badge flex-shrink-0" style="background-color:${badgeColor}">#${order}</div>
                    <div style="flex: 1; min-width: 0;">
                        <div style="font-size: 9px; font-weight: bold; color: #1e293b; margin-bottom: 4px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap;" title="${escapeHtml(store.customer_name || '')}">
                            ${escapeHtml(store.customer_code || '')} - ${escapeHtml(store.customer_name || '')}
                        </div>
                        <div style="display: flex; align-items: center; gap: 6px; font-size: 8px; color: #64748b; margin-bottom: 2px;">
                            <span style="width: 14px;"><i class="fas fa-user"></i></span>
                            <span>${getCleanSalesName(store.Sales_Name)}</span>
                            <span>•</span>
                            <span><i class="fas fa-calendar"></i> ${store.Hari}</span>
                            <span>•</span>
                            <span><i class="fas fa-sync-alt"></i> ${pekanText}</span>
                        </div>
                        <div style="font-size: 7px; color: #94a3b8; font-style: italic;">
                            <i class="fas fa-map-marker-alt"></i> ${store.kelurahan}
                        </div>
                    </div>
                </div>
            </div>
        `;
        
        // Insert at top
        container.insertAdjacentHTML('afterbegin', tempCardHTML);
        
        // Refresh card list
        allCards = document.querySelectorAll('.store-card');
        
        // Scroll to top
        container.scrollTop = 0;
    }
    
    // Apply highlight styles
    allCards.forEach(card => {
        const cardIndex = parseInt(card.getAttribute('data-store-index'));
        if (cardIndex === index) {
            card.classList.add('selected');
            card.classList.remove('dimmed');
            
            // Move to top if not already there
            if (container && card.previousElementSibling) {
                container.prepend(card);
                container.scrollTop = 0;
            }
        } else {
            card.classList.add('dimmed');
            card.classList.remove('selected');
        }
    });
}


