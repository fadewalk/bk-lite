#!/usr/bin/env bash
# BK-Lite 本地停止。默认只停 bk-lite 自身进程，Postgres/Redis 保持不动。
# 用法：
#   ./stop.sh            停应用（API / Celery / Listener / Web / Mobile）
#   ./stop.sh --all      连同 NATS / Silo / Neo4j 一起停
set -uo pipefail

STOP_INFRA=0
[ "${1:-}" = "--all" ] && STOP_INFRA=1

kill_port() {
  local p=$1 pids
  pids=$(lsof -nP -tiTCP:"$p" -sTCP:LISTEN 2>/dev/null)
  if [ -n "$pids" ]; then kill -9 $pids 2>/dev/null && echo "   端口 $p 已停止"; else echo "   端口 $p 未占用"; fi
}

kill_match() {
  local pat=$1 pids
  pids=$(pgrep -f "$pat" 2>/dev/null)
  if [ -n "$pids" ]; then kill -9 $pids 2>/dev/null && echo "   已停止: $pat"; else echo "   未运行: $pat"; fi
}

echo "== 应用进程 =="
kill_port 3000
kill_port 3001
kill_match "next dev --turbopack --port 3001"
kill_port 8011
kill_match "manage.py nats_listener"
kill_match "celery -A apps.core.celery beat"
kill_match "celery -A apps.core.celery worker"

if [ "$STOP_INFRA" = "1" ]; then
  echo "== 基础设施 =="
  kill_port 9000
  kill_port 9001
  kill_port 7687
  kill_port 7474
  kill_port 4222
  kill_port 8222
fi

echo "完成。PostgreSQL / Redis 为系统常驻服务，未做改动。"
