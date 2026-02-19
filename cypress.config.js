const { defineConfig } = require("cypress");

module.exports = defineConfig({
    e2e: {
        baseUrl: 'http://localhost:8000', // Assuming FastAPI default port
        setupNodeEvents(on, config) {
            // implement node event listeners here
        },
        supportFile: false, // Simple setup for now
        specPattern: 'cypress/e2e/**/*.cy.{js,jsx,ts,tsx}',
        video: false,
        screenshotOnRunFailure: false,
    },
});
