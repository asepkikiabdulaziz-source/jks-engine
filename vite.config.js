import { defineConfig } from 'vite';
import viteCompression from 'vite-plugin-compression';

export default defineConfig({
    plugins: [
        viteCompression({
            verbose: true,
            disable: false,
            threshold: 10240, // Compress files larger than 10kb
            algorithm: 'gzip',
            ext: '.gz',
        })
    ],
    server: {
        // Proxy API requests to backend
        proxy: {
            '/api': {
                target: 'http://127.0.0.1:8000',
                changeOrigin: true,
                secure: false,
            }
        }
    },
    // Ensure preview server also proxies API requests
    preview: {
        proxy: {
            '/api': {
                target: 'http://127.0.0.1:8000',
                changeOrigin: true,
                secure: false,
            }
        },
        port: 4173
    },
    build: {
        // Output directory for production build
        outDir: 'dist',
        rollupOptions: {
            input: {
                main: 'dashboard.html',
                login: 'login.html',
                portal: 'portal.html',
                hr: 'hr-dashboard.html',
                permission: 'permission-management.html'
            }
        }
    }
});
