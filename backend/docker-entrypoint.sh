#!/bin/sh
# 容器启动入口：先执行数据库迁移，再把容器交给 CMD
set -e

# DATABASE_URL 默认 sqlite:////app/data/todo.db，确保数据目录存在
mkdir -p /app/data /app/uploads

echo "==> 执行数据库迁移: alembic upgrade head"
alembic upgrade head

echo "==> 启动服务"
exec "$@"
