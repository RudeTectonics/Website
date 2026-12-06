import { defineConfig } from 'vite';

/**
 * City 2 real-time comparison lab (not part of the production site). `npx vite --config vite.city2.config.ts`
 * serves lab/city2; a build goes to dist-city2/, which is git-ignored and never deployed.
 */
export default defineConfig({
  root: 'lab/city2',
  base: './',
  publicDir: false,
  build: { outDir: '../../dist-city2', emptyOutDir: true, target: 'es2022', chunkSizeWarningLimit: 1200 },
  server: { port: 5181 },
});
