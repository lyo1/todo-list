import axios from 'axios'
import router from '../router'

/**
 * 解析后端 API 基地址：
 *  - 配置了 VITE_API_BASE_URL 时使用它（去掉末尾斜杠）；
 *    设为空字符串表示后端与前端同源，走相对路径。
 *  - 未配置时默认本地开发后端 http://localhost:8000。
 *
 * 生产构建示例：
 *   VITE_API_BASE_URL=https://your-backend.example.com npm run build
 */
function resolveApiBase(): string {
  const envBase = import.meta.env.VITE_API_BASE_URL
  if (typeof envBase === 'string') {
    return envBase.replace(/\/+$/, '')
  }
  return 'http://localhost:8000'
}

export const API_BASE = resolveApiBase()

/** 将后端返回的相对路径（如 /uploads/xxx.jpg）拼接为可访问地址；已是绝对地址则原样返回。 */
export function withBase(path: string): string {
  if (!path) return path
  if (/^https?:\/\//i.test(path)) return path
  return `${API_BASE}${path}`
}

const client = axios.create({
  baseURL: API_BASE,
})

client.interceptors.request.use((config) => {
  const token = localStorage.getItem('token')
  if (token) {
    config.headers.Authorization = `Bearer ${token}`
  }
  return config
})

client.interceptors.response.use(
  (res) => res,
  (err) => {
    if (err.response?.status === 401) {
      localStorage.removeItem('token')
      router.push('/login')
    }
    return Promise.reject(err)
  },
)

export default client
