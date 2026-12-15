import { defineConfig, loadEnv } from 'vite'
import tailwind from '@tailwindcss/vite'
import vue from '@vitejs/plugin-vue'

export default defineConfig(({ mode }) => {
  const env = loadEnv(mode, '.', 'VITE_')
  const proxy = { '/api/v1': { target: env.VITE_API_PROXY_TARGET || 'http://127.0.0.1:8000', changeOrigin: true, ws: true } }
  return {
    plugins: [vue(), tailwind()],
    server: { proxy },
    preview: { proxy },
    build: {
      rollupOptions: {
        output: {
          manualChunks(id) {
            if (!id.includes('node_modules')) return
            if (id.includes('@volcengine/rtc')) return 'vendor-rtc'
            if (id.includes('@mediapipe/tasks-vision')) return 'vendor-mediapipe'
            if (id.includes('three')) return 'vendor-three'
            if (id.includes('echarts') || id.includes('zrender')) return 'vendor-echarts'
            if (id.includes('lucide-vue-next')) return 'vendor-icons'
            if (id.includes('vue-router') || id.includes('pinia') || id.includes('@vue') || id.includes('/vue/')) return 'vendor-vue'
          },
        },
      },
    },
  }
})
