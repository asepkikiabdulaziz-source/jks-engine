describe('NabatiCuan Application Smoke Test', () => {
    beforeEach(() => {
        // Visit the application
        // Note: Assuming the app is served at root. If it's served via dashboard.html, we might need a specific route.
        // Given it's a dashboard-ui, we might visit the dashboard directly if there is no login or token is required.
        // But usually there is a login flow.
        // Based on `login.html`, likely flow: login -> dashboard.

        // For now, let's try to visit dashboard.html directly. 
        // Ideally we should mock authentication or go through login.
    });

    it('loads the dashboard page', () => {
        // We assume the app is running on localhost:8000
        cy.visit('/dashboard.html');

        // Check if key elements exist
        cy.get('body').should('be.visible');

        // Check if Sidebar exists
        cy.get('aside').should('exist');

        // Open Map View to initialize Leaflet
        cy.get('#menu-map-parent').click();
        cy.get('#menu-map').click();

        // Check if Map is initialized (Leaflet container)
        cy.get('.leaflet-container', { timeout: 10000 }).should('exist');

        // Check if new modules are loaded (e.g., specific ID from Salesman View or Customer View)
        // Legacy element but populated by new module?
        cy.get('#menu-salesman').should('exist');
    });

    it('can switch tabs', () => {
        cy.visit('/dashboard.html');

        // Click Salesman Menu
        cy.get('#menu-salesman').click();

        // Verify Salesman View is shown
        cy.get('#view-salesman').should('not.have.class', 'hidden');
        cy.get('#view-customer').should('have.class', 'hidden');

        // Click Customer Menu
        cy.get('#menu-customer').click();

        // Verify Customer View is shown
        cy.get('#view-customer').should('not.have.class', 'hidden');
        cy.get('#view-salesman').should('have.class', 'hidden');
    });

    it('loads map view and interacts with filters', () => {
        cy.visit('/dashboard.html');

        // Open Map View
        cy.get('#menu-map-parent').click();
        cy.get('#menu-map').click();

        // Check if filter badges exist (from new MapView module)
        cy.get('#role-badge').should('exist');
        cy.get('#sales-badge').should('exist');
    });

    it('loads matrix view and verifies module content', () => {
        cy.visit('/dashboard.html');

        // Check global exposure of MatrixView functions
        cy.window().then((win) => {
            expect(win.renderMatrix).to.be.a('function');
            expect(win.switchMatrixView).to.be.a('function');
            expect(win.exportToExcel).to.be.a('function');
        });

        // Note: Matrix View might need data to render.
        // We can just verify the containers exist for now.
        cy.get('#matrix-container').should('exist');
        cy.get('#kelurahan-matrix-container').should('exist');
    });
});
