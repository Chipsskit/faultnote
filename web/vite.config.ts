import react from '@vitejs/plugin-react'
import { defineConfig } from 'vitest/config'

const api = process.env.FAULTNOTE_API ?? 'http://127.0.0.1:8000'

export default defineConfig({
  plugins: [react()],
  server: { proxy: { '/v1': api, '/healthz': api } },
  test: {
    environment: 'jsdom',
    include: ['src/**/*.test.{ts,tsx}'],
    setupFiles: './src/test/setup.ts',
    css: false,
    coverage: { include: ['src/**'], exclude: ['src/main.tsx', 'src/test/**'] },
  },
})
