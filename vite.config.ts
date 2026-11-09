import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

// https://vite.dev/config/
export default defineConfig({
  plugins: [react()],
  server: {
    // 开发期把 /api/plan 转发到本地后端适配层；生产环境由同源反向代理处理。
    proxy: {
      '/api': {
        target: 'http://127.0.0.1:8000',
        changeOrigin: true,
      },
    },
  },
  build: {
    // 线框阶段包含完整 Ant Design 组件，先放宽单包体积提示；接入路由后再拆包。
    chunkSizeWarningLimit: 700,
  },
})
