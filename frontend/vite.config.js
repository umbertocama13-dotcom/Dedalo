import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

// https://vite.dev/config/
export default defineConfig({
  plugins: [react()],
  // Vitest reads its configuration from here, so tests use the same plugins as the app.
  test: {
    // jsdom simulates the browser (DOM, sessionStorage) inside Node.
    environment: 'jsdom',
    setupFiles: ['./vitest.setup.js'],
    // Tests sit next to the file they test: Component.jsx -> Component.test.jsx.
    include: ['src/**/*.test.{js,jsx}'],
    // Tests must never reach a real backend: a fixed address makes a forgotten mock fail loudly.
    env: { VITE_API_URL: 'http://backend.test' },
    // user-event simulates every keystroke: with all test files running in parallel the
    // default 5 s limit was exceeded by tests that are correct, just long.
    testTimeout: 20000,
  },
})
