/**
 * State Module
 * Manages global application state (Selected Depo, Filters, etc.)
 */

// Simple Event Bus for state changes
const listeners = {};

function emit(event, data) {
    if (listeners[event]) {
        listeners[event].forEach(callback => callback(data));
    }
}

export function subscribe(event, callback) {
    if (!listeners[event]) {
        listeners[event] = [];
    }
    listeners[event].push(callback);
}

// State Store
const state = {
    selectedDepo: localStorage.getItem('selected_depo') || 'ALL',
    selectedRegion: localStorage.getItem('selected_region') || 'ALL',
    user: null
};

export const State = {
    getDepo: () => state.selectedDepo,

    setDepo: (depoId) => {
        if (state.selectedDepo !== depoId) {
            console.log(`[STATE] Depo changed: ${state.selectedDepo} -> ${depoId}`);
            state.selectedDepo = depoId;
            localStorage.setItem('selected_depo', depoId);

            // Dispatch standard DOM event for existing legacy code compatibility
            window.dispatchEvent(new CustomEvent('depo-changed', {
                detail: { depoId: depoId }
            }));

            // Emit internal state event
            emit('depoChanged', depoId);
        }
    },

    getUser: () => state.user,
    setUser: (userData) => {
        state.user = userData;
        emit('userChanged', userData);
    }
};
