# Todo Demo Frontend

Todo Demo 的前端，基于 **Vue 3 + TypeScript + Vite**，通过 axios 调用后端 FastAPI 接口。

## 技术栈

- Vue 3（`<script setup>` 单文件组件）
- TypeScript + vue-tsc 类型检查
- Vite 构建
- Vue Router（history 模式）
- Axios

## 本地开发

```zsh
cd frontend
npm install        # 首次安装依赖
npm run dev        # 启动开发服务器，默认 http://localhost:5173
```

开发模式下默认直连后端 `http://localhost:8000`，请先按 [根 README](../README.md#本地快速开始) 启动后端。

其他命令：

```zsh
npm run build      # 类型检查 + 生产构建，产物输出到 dist/
npm run preview    # 本地预览构建产物（默认 http://localhost:4173）
```

## 环境变量

前端在**构建时**通过 `VITE_` 前缀的变量注入配置（见 `src/vite-env.d.ts`）：

| 变量 | 默认值 | 说明 |
| --- | --- | --- |
| `VITE_API_BASE_URL` | `http://localhost:8000` | 后端 API 基地址。设为**空字符串**表示前后端同源，走相对路径 |

构建时指定：

```zsh
VITE_API_BASE_URL=https://api.example.com npm run build
```

> 该变量在构建期被写死进产物，**改变后端地址需要重新构建**。

## 部署

### 方案 A：前后端分离部署（推荐）

前端静态资源与后端部署在不同域名（或端口），无需改动代码，是当前项目最省事的方式。

**1. 构建**（指向后端地址）：

```zsh
cd frontend
VITE_API_BASE_URL=https://api.example.com npm run build
# 产物在 frontend/dist/
```

**2. 托管 `dist/`**。任意静态服务器 / CDN 均可，例如 Nginx：

```nginx
server {
    listen 80;
    server_name app.example.com;
    root /opt/Todo-Demo/frontend/dist;
    index index.html;

    # SPA history 模式：未命中静态文件时回退到 index.html
    location / {
        try_files $uri $uri/ /index.html;
    }
}
```

**3. 后端放行 CORS**：将前端域名加入后端 `app/main.py` 的 `allow_origins`（详见 [后端部署文档](../backend/readme.md#6-cors-与跨域)）。

验证：访问 `http://app.example.com`，登录后接口请求应发往 `https://api.example.com`。

### 方案 B：前后端同源部署

让前端页面与后端 API 共用同一域名，可省去 CORS 配置，**但需要先解决路径冲突**：

当前后端 API 前缀为 `/auth`、`/workspaces`、`/projects`、`/groups`、`/todos`、`/uploads`，而前端页面路由也使用 `/projects/:projectId`。若直接同源，`/projects/123` 既可能是前端页面也可能是后端接口，无法靠路径区分。

**改造思路**（二选一）：

1. 给后端所有路由（含 `/uploads` 静态挂载）统一加上 `/api` 前缀，并把前端 `VITE_API_BASE_URL` 设为 `/api`（此时 `withBase()` 也会把 `/uploads/xxx` 拼成 `/api/uploads/xxx`）；或
2. 在反向代理层按 `Accept` 头区分：浏览器页面导航（`Accept: text/html`）返回 `index.html`，其余请求代理到后端（较脆弱，不推荐）。

完成前缀改造后，Nginx 同源配置骨架：

```nginx
server {
    listen 80;
    server_name example.com;
    root /opt/Todo-Demo/frontend/dist;
    index index.html;

    client_max_body_size 10m;   # 封面上传

    # 后端 API 与上传资源代理到 FastAPI
    location /api/ {
        proxy_pass http://127.0.0.1:8000;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
    }

    # 前端静态资源 + SPA 回退
    location / {
        try_files $uri $uri/ /index.html;
    }
}
```

### 部署后检查清单

- [ ] `dist/` 已用正确的 `VITE_API_BASE_URL` 重新构建
- [ ] 静态服务器对 history 路由做了 `index.html` 回退（刷新 `/projects/1` 不 404）
- [ ] 分离部署时后端 CORS 已放行前端域名
- [ ] 封面图片上传后能正常显示（`/uploads/...` 可访问）
