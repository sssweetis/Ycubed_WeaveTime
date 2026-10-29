import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

// https://vite.dev/config/
export default defineConfig({
  plugins: [react()],
  build: {
    // 线框阶段包含完整 Ant Design 组件，先放宽单包体积提示；接入路由后再拆包。
    chunkSizeWarningLimit: 700,
  },
})
