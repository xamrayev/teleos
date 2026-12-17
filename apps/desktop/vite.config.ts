import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';
import { viteSingleFile } from 'vite-plugin-singlefile';
import { fileURLToPath } from 'node:url';

// `@agentos/sdk` — repodagi TypeScript SDK manbasidan to'g'ridan-to'g'ri olinadi.
// `npm run build:single` bitta HTML faylga yig'adi.
export default defineConfig(({ mode }) => ({
  plugins: mode === 'single' ? [react(), viteSingleFile()] : [react()],
  resolve: { alias: { '@agentos/sdk': fileURLToPath(new URL('../../sdk/typescript/src/index.ts', import.meta.url)) } },
  server: { port: 1420, strictPort: true },
  clearScreen: false,
  build: { outDir: mode === 'single' ? 'dist-single' : 'dist', target: 'es2021' },
}));
