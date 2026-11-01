import { defineConfig } from 'vite'
import vue from '@vitejs/plugin-vue'
import AutoImport from 'unplugin-auto-import/vite'
import Components from 'unplugin-vue-components/vite'
import { ElementPlusResolver } from 'unplugin-vue-components/resolvers'
import { fileURLToPath, URL } from 'node:url'

export default defineConfig({
  plugins: [
    vue(),
    AutoImport({ resolvers: [ElementPlusResolver()] }),
    Components({ resolvers: [ElementPlusResolver()] }),
  ],
  resolve: {
    alias: { '@': fileURLToPath(new URL('./src', import.meta.url)) },
  },
  server: {
    // 必须显式绑 127.0.0.1：不写 host 时 vite 用 'localhost'，
    // Node 22 下 localhost 优先解析为 ::1，导致只监听 [::1]:5173，
    // 浏览器访问 http://127.0.0.1:5173/ 会连接被拒。
    host: '127.0.0.1',
    port: 5173,
    strictPort: true,
    proxy: {
      '/api': { target: 'http://127.0.0.1:9000', changeOrigin: true },
      '/uploads': { target: 'http://127.0.0.1:9000', changeOrigin: true },
    },
  },
})
