import { defineConfig, loadEnv } from 'vite'
import { fileURLToPath } from 'node:url'
import vue from '@vitejs/plugin-vue'

export default defineConfig(({ mode: viteMode }) => {
  const mode = ['admin', 'mobile'].includes(process.env.VITE_APP_MODE)
    ? process.env.VITE_APP_MODE
    : 'user'
  // 启动命令里的环境变量优先，其次读取 .env / .env.local
  const env = loadEnv(viteMode, process.cwd(), '')
  const apiBase = process.env.VITE_API_BASE_URL || env.VITE_API_BASE_URL || ''
  return {
    plugins: [vue()],
    resolve: {
      alias: {
        '@app-routes': fileURLToPath(new URL(`./src/router/routes.${mode}.js`, import.meta.url))
      }
    },
    define: {
      'import.meta.env.VITE_APP_MODE': JSON.stringify(mode),
      // 允许启动或构建时通过环境变量指定后端地址，便于本机前端联动云端后端
      'import.meta.env.VITE_API_BASE_URL': JSON.stringify(apiBase)
    },
    server: {
      host: '0.0.0.0',
      proxy: {
        '/api': {
          target: 'http://127.0.0.1:8004',
          changeOrigin: true
        }
      }
    }
  }
})
