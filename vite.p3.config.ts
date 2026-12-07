import { defineConfig } from 'vite';

/**
 * Phase 3 real-time hero scene (lab page, not part of the production site). `npm run lab:p3` serves lab/p3; a build
 * goes to dist-p3/, which is git-ignored and never deployed.
 */
export default defineConfig({
  root: 'lab/p3',
  base: './',
  publicDir: 'assets',
  build: { outDir: '../../dist-p3', emptyOutDir: true, target: 'es2022', chunkSizeWarningLimit: 1200 },
  server: { port: 5183 },
});
