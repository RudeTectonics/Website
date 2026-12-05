import { defineConfig, type Plugin } from 'vite';
import { copyFileSync, existsSync } from 'node:fs';
import { resolve } from 'node:path';

/**
 * Preserve the production custom domain: the repository-root CNAME (parallaxla.com)
 * is copied, untouched, into every build output.
 */
function preserveCname(): Plugin {
  return {
    name: 'parallax-preserve-cname',
    apply: 'build',
    closeBundle() {
      const src = resolve(__dirname, 'CNAME');
      if (!existsSync(src)) throw new Error('CNAME missing at repository root — refusing to build without it.');
      copyFileSync(src, resolve(__dirname, 'dist/CNAME'));
    },
  };
}

export default defineConfig({
  root: 'app',
  base: './',
  publicDir: 'public',
  build: {
    outDir: '../dist',
    emptyOutDir: true,
    target: 'es2022',
    chunkSizeWarningLimit: 1200,
  },
  plugins: [preserveCname()],
});
