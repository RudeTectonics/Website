import { defineConfig } from 'vite';
import { resolve } from 'node:path';

/**
 * ARCHIVE: the earlier city and journey (site/city.html, site/src/{main,world,gateway,handoff,journey,...}.ts), kept for
 * future development and isolated from the museum. Its public files live in archive/city-public/ so the museum's build
 * carries none of them. `npm run city:dev` serves it at http://localhost:5192/city.html; `npm run city:build` writes
 * dist-city/ (git-ignored, deployed by nothing).
 */
export default defineConfig({
  root: 'site',
  base: './',
  publicDir: resolve(__dirname, 'archive/city-public'),
  build: {
    outDir: '../dist-city', emptyOutDir: true, target: 'es2022', chunkSizeWarningLimit: 1200,
    rollupOptions: { input: { city: resolve(__dirname, 'site/city.html') } },
  },
  server: { port: 5192, fs: { allow: ['..'] } },
});
