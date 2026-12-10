#!/usr/bin/env bash
# 查看 BK-Lite 本地各组件端口状态
set -uo pipefail

show() {
  local name=$1 port=$2 pid
  pid=$(lsof -nP -tiTCP:"$port" -sTCP:LISTEN 2>/dev/null | head -1)
  if [ -n "$pid" ]; then printf "  %-22s :%-5s  UP   pid=%s\n" "$name" "$port" "$pid"
  else printf "  %-22s :%-5s  DOWN\n" "$name" "$port"; fi
}

echo "BK-Lite 本地组件状态"
show "Web (Next)"          3000
show "Mobile (Next)"       3001
show "Server API"          8011
show "NATS client"         4222
show "NATS monitor"        8222
show "Silo S3 API"         9000
show "Silo Console"        9001
show "Neo4j HTTP"          7474
show "Neo4j Bolt"          7687
show "Redis"               6379
show "PostgreSQL"          5432

echo
echo "辅助进程："
pgrep -f "celery -A apps.core.celery worker" >/dev/null && echo "  celery worker  UP" || echo "  celery worker  DOWN"
pgrep -f "celery -A apps.core.celery beat"   >/dev/null && echo "  celery beat    UP" || echo "  celery beat    DOWN"
pgrep -f "manage.py nats_listener"           >/dev/null && echo "  nats listener  UP" || echo "  nats listener  DOWN"
