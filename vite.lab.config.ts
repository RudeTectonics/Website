import { defineConfig } from 'vite';

/**
 * Development lab pages (not part of the production site). `npm run lab` serves lab/handoff; the production build
 * (vite.config.ts, root app/) never includes lab/. The app's public assets (vegetation GLBs) are reused as publicDir.
 * A lab build goes to dist-lab/, which is git-ignored and never deployed.
 */
export default defineConfig({
  root: 'lab/handoff',
  base: './',
  publicDir: '../../app/public',
  build: { outDir: '../../dist-lab', emptyOutDir: true, target: 'es2022', chunkSizeWarningLimit: 1200 },
  server: { port: 5180 },
});
