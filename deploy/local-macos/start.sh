#!/usr/bin/env bash
# BK-Lite 本地一键启动（macOS / fadewalk Mac mini）
# 依赖：PostgreSQL 与 Redis 由 Homebrew 常驻，本脚本不负责；其余组件都会拉起。
set -uo pipefail

export PATH="/opt/homebrew/bin:$HOME/.local/bin:$PATH"
export JAVA_HOME="/opt/homebrew/opt/openjdk@21"

ROOT="${BKLITE_ROOT:-/Users/fadewalk/Documents/code/bk-lite}"
LOG="${BKLITE_LOG:-$HOME/Library/Logs/bklite}"
DATA="${BKLITE_DATA:-$HOME/bklite-data}"
NEO4J_HOME="${NEO4J_HOME:-/opt/homebrew/Cellar/neo4j/2026.10.2}"

mkdir -p "$LOG" "$DATA/nats" "$DATA/silo"

port_up() { lsof -nP -iTCP:"$1" -sTCP:LISTEN >/dev/null 2>&1; }

wait_port() {
  local p=$1 i=0
  while [ $i -lt 40 ]; do port_up "$p" && return 0; sleep 1; i=$((i+1)); done
  echo "!! 端口 $p 未就绪"; return 1
}

echo "== 1/8 NATS =="
if port_up 4222; then echo "   已在运行"; else
  nohup nats-server -js -sd "$DATA/nats" -p 4222 -m 8222 > "$LOG/nats.log" 2>&1 &
  wait_port 4222 && echo "   started"
fi

echo "== 2/8 Silo 对象存储 =="
if port_up 9000; then echo "   已在运行"; else
  MINIO_ROOT_USER=minioadmin MINIO_ROOT_PASSWORD=minioadmin \
    nohup silo server "$DATA/silo" --address :9000 --console-address :9001 > "$LOG/silo.log" 2>&1 &
  wait_port 9000 && echo "   started"
fi

echo "== 3/8 Neo4j =="
if port_up 7687; then echo "   已在运行"; else
  if [ -x "$NEO4J_HOME/bin/neo4j" ]; then
    nohup "$NEO4J_HOME/bin/neo4j" console > "$LOG/neo4j.log" 2>&1 &
    wait_port 7687 && echo "   started"
  else
    echo "   !! 未找到 $NEO4J_HOME/bin/neo4j，跳过"
  fi
fi

cd "$ROOT/server" || exit 1

echo "== 4/8 Server API :8011 =="
if port_up 8011; then echo "   已在运行"; else
  nohup uv run uvicorn asgi:application --host 0.0.0.0 --port 8011 --workers 1 > "$LOG/server.log" 2>&1 &
  wait_port 8011 && echo "   started"
fi

echo "== 5/8 Celery Worker / Beat =="
if pgrep -f "celery -A apps.core.celery worker" >/dev/null; then echo "   worker 已在运行"; else
  nohup uv run celery -A apps.core.celery worker --loglevel=info --pool threads > "$LOG/celery.log" 2>&1 &
  echo "   worker started"
fi
if pgrep -f "celery -A apps.core.celery beat" >/dev/null; then echo "   beat 已在运行"; else
  sleep 3
  nohup uv run celery -A apps.core.celery beat --loglevel=info --scheduler django_celery_beat.schedulers:DatabaseScheduler > "$LOG/celery-beat.log" 2>&1 &
  echo "   beat started"
fi

echo "== 6/8 NATS Listener =="
if pgrep -f "manage.py nats_listener" >/dev/null; then echo "   已在运行"; else
  nohup uv run python manage.py nats_listener > "$LOG/nats-listener.log" 2>&1 &
  echo "   started"
fi

echo "== 7/8 Web :3000 =="
if port_up 3000; then echo "   已在运行"; else
  cd "$ROOT/web" || exit 1
  nohup pnpm dev > "$LOG/web.log" 2>&1 &
  wait_port 3000 && echo "   started"
fi

echo "== 8/8 Mobile 预览 :3001 =="
if port_up 3001; then echo "   已在运行"; else
  cd "$ROOT/mobile" || exit 1
  nohup pnpm dev > "$LOG/mobile.log" 2>&1 &
  wait_port 3001 && echo "   started"
fi

echo
echo "本机访问: http://localhost:3000/auth/signin   (admin / password / domain.com)"
echo "远程访问: http://fadewalk-mac-mini.tail213aa5.ts.net:3000/auth/signin   (需 Tailscale)"
echo "移动端预览: http://fadewalk-mac-mini.tail213aa5.ts.net:3001/login   (需 Tailscale，账号同上)"
echo "日志目录: $LOG"
