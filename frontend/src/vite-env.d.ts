/// <reference types="vite/client" />

interface ImportMetaEnv {
  /** 后端 API 基地址。设为空字符串表示与前端同源；未配置时默认 http://localhost:8000。 */
  readonly VITE_API_BASE_URL?: string
}

interface ImportMeta {
  readonly env: ImportMetaEnv
}
