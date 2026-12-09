import { defineConfig, type Plugin } from 'vite';
import { copyFileSync, existsSync } from 'node:fs';
import { resolve } from 'node:path';

/**
 * Launch site (site/). `npm run site:dev` serves it; `npm run site:build` writes dist-site/, which is git-ignored and
 * not deployed by anything in this repository. The production custom domain file (repository-root CNAME,
 * parallaxla.com) is copied, untouched, into the output, so a later approved deployment keeps the domain.
 */
function preserveCname(): Plugin {
  return {
    name: 'site-preserve-cname',
    apply: 'build',
    closeBundle() {
      const src = resolve(__dirname, 'CNAME');
      if (!existsSync(src)) throw new Error('CNAME missing at repository root — refusing to build without it.');
      copyFileSync(src, resolve(__dirname, 'dist-site/CNAME'));
    },
  };
}

export default defineConfig({
  root: 'site',
  base: './',
  publicDir: 'public',
  build: {
    outDir: '../dist-site', emptyOutDir: true, target: 'es2022', chunkSizeWarningLimit: 1200,
    // index.html: the museum (MASTER PROMPT "From Imagination to Reality"); city.html: the earlier city, kept but unlinked
    rollupOptions: { input: { index: resolve(__dirname, 'site/index.html'), city: resolve(__dirname, 'site/city.html') } },
  },
  server: { port: 5190, fs: { allow: ['..'] } },
  preview: { port: 5191 },
  plugins: [preserveCname()],
});
