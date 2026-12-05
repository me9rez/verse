import vue from '@vitejs/plugin-vue'
import { defineConfig } from 'vitest/config'

export default defineConfig({
  plugins: [vue()],
  server: {
    // mygo 开发时窗口直接加载这个地址（见 README 的 pnpm dev）
    port: 5180,
    strictPort: true,
    watch: { ignored: ['**/dist/**', '**/build/**'] },
  },
  build: {
    outDir: 'dist',
    emptyOutDir: true,
    target: 'es2022',
    sourcemap: false,
  },
  test: {
    include: ['test/**/*.test.ts'],
    environment: 'node',
  },
})
