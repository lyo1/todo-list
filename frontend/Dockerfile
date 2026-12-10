## 构建阶段：类型检查 + Vite 生产构建
FROM node:22-alpine AS builder

WORKDIR /app

# 依赖清单先入镜像层，代码改动可复用缓存
COPY package.json package-lock.json ./
RUN npm ci

COPY . .

# 构建期注入后端地址（写入产物，改地址需重新构建）
ARG VITE_API_BASE_URL=http://localhost:8000
ENV VITE_API_BASE_URL=$VITE_API_BASE_URL
RUN npm run build

## 运行阶段：Nginx 托管 dist
FROM nginx:1.27-alpine

COPY nginx.conf /etc/nginx/conf.d/default.conf
COPY --from=builder /app/dist /usr/share/nginx/html

EXPOSE 80

HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
    CMD wget -q --spider http://127.0.0.1/ || exit 1
