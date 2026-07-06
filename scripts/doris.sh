#!/usr/bin/env bash
# Doris 本地一体机运维脚本（数据持久化在 ../doris-data/）
#
# 用法：
#   ./scripts/doris.sh start          启动 Doris（自动持久化）
#   ./scripts/doris.sh stop           安全停止
#   ./scripts/doris.sh restart        重启
#   ./scripts/doris.sh status         查看状态
#   ./scripts/doris.sh logs [fe|be]   查看日志
#   ./scripts/doris.sh ps             查看容器
#   ./scripts/doris.sh sql            进入 MySQL CLI
#   ./scripts/doris.sh stats          数据概览（行数/磁盘）
#   ./scripts/doris.sh backup         备份本地数据目录到 ../doris-backup-{时间戳}/
#   ./scripts/doris.sh destroy        ⚠️ 完全销毁（容器 + 本地数据，不可恢复）

set -e

# === 配置 ===
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"
DORIS_DATA="$ROOT/doris-data"
CONTAINER="doris-aio"
IMAGE="apache/doris:doris-all-in-one-2.1.0"

# arm64 Mac 上 colima 路径修正
export PATH="/opt/homebrew/bin:/opt/homebrew/sbin:$PATH"
export DOCKER_CONTEXT="${DOCKER_CONTEXT:-colima}"

cmd="${1:-start}"

ensure_dirs() {
  mkdir -p "$DORIS_DATA"/{fe-meta,be-storage,fe-log,be-log}
}

ensure_docker() {
  if ! docker info >/dev/null 2>&1; then
    echo "❌ Docker daemon 不可用。请确认 colima 在运行：colima start"
    exit 1
  fi
}

start() {
  ensure_docker
  ensure_dirs
  if docker ps --filter name="^${CONTAINER}\$" --format '{{.Names}}' | grep -q "$CONTAINER"; then
    echo "✅ Doris 已在运行"
    return
  fi
  if docker ps -a --filter name="^${CONTAINER}\$" --format '{{.Names}}' | grep -q "$CONTAINER"; then
    echo "🔄 启动已存在的容器..."
    docker start "$CONTAINER" >/dev/null
  else
    echo "🚀 创建并启动 Doris 容器（数据目录：$DORIS_DATA）"
    docker run -d --name "$CONTAINER" --restart=unless-stopped \
      -p 8030:8030 -p 8040:8040 -p 9030:9030 -p 9050:9050 -p 9060:9060 \
      -v "$DORIS_DATA/fe-meta:/opt/apache-doris/fe/doris-meta" \
      -v "$DORIS_DATA/be-storage:/opt/apache-doris/be/storage" \
      -v "$DORIS_DATA/fe-log:/opt/apache-doris/fe/log" \
      -v "$DORIS_DATA/be-log:/opt/apache-doris/be/log" \
      "$IMAGE" >/dev/null
  fi

  echo -n "⏳ 等待 BE 上线"
  for i in {1..40}; do
    sleep 3
    if docker exec "$CONTAINER" bash -c \
        "mysql -h127.0.0.1 -P9030 -uroot -e 'SHOW BACKENDS\\G' 2>&1" 2>/dev/null \
        | grep -q "Alive: true"; then
      echo " ✅ ($((i * 3))s)"
      status
      return
    fi
    echo -n "."
  done
  echo " ⚠️ 超时，请运行 logs 排查"
}

stop() {
  ensure_docker
  if ! docker ps --filter name="^${CONTAINER}\$" --format '{{.Names}}' | grep -q "$CONTAINER"; then
    echo "✅ 容器未运行"
    return
  fi
  echo "🛑 安全停止 Doris（先 stop_be → stop_fe → docker stop）..."
  docker exec "$CONTAINER" bash -c "/opt/apache-doris/be/bin/stop_be.sh" 2>&1 | tail -2 || true
  sleep 3
  docker exec "$CONTAINER" bash -c "/opt/apache-doris/fe/bin/stop_fe.sh" 2>&1 | tail -2 || true
  sleep 2
  docker stop "$CONTAINER" >/dev/null
  echo "✅ 已停止"
}

restart() { stop; start; }

status() {
  ensure_docker
  if ! docker ps --filter name="^${CONTAINER}\$" --format '{{.Names}}' | grep -q "$CONTAINER"; then
    echo "❌ Doris 未运行  ·  使用 ./scripts/doris.sh start 启动"
    return
  fi
  echo "📦 容器: $(docker ps --filter name=^${CONTAINER}\$ --format '{{.Status}}')"
  echo "📍 数据目录: $DORIS_DATA"
  du -sh "$DORIS_DATA"/* 2>/dev/null | sed 's/^/   /'
  echo "🔌 端口: 9030(MySQL) 8030(FE HTTP) 8040(BE HTTP)"
  echo "🩺 健康检查:"
  docker exec "$CONTAINER" bash -c "mysql -h127.0.0.1 -P9030 -uroot -e 'SHOW BACKENDS\\G' 2>&1" 2>/dev/null \
    | grep -E "Alive|Host|HeartbeatPort" | sed 's/^/   /' || echo "   ⚠️ 无法连接"
}

logs() {
  ensure_docker
  which="${2:-fe}"
  if [ "$which" = "fe" ]; then
    tail -50 "$DORIS_DATA/fe-log/fe.log" 2>/dev/null || docker logs --tail 50 "$CONTAINER"
  else
    tail -50 "$DORIS_DATA/be-log/be.INFO" 2>/dev/null || docker logs --tail 50 "$CONTAINER"
  fi
}

ps_cmd() { docker ps -a --filter name="$CONTAINER"; }

sql_cli() {
  docker exec -it "$CONTAINER" mysql -h127.0.0.1 -P9030 -uroot -A trade_assistant
}

stats() {
  ensure_docker
  docker exec "$CONTAINER" mysql -h127.0.0.1 -P9030 -uroot -A trade_assistant -e "
    SELECT 'stocks' AS tbl, COUNT(*) FROM stocks
    UNION ALL SELECT 'stock_snapshots', COUNT(*) FROM stock_snapshots
    UNION ALL SELECT 'daily_bars', COUNT(*) FROM daily_bars
    UNION ALL SELECT 'daily_factors', COUNT(*) FROM daily_factors
  " 2>&1 | grep -v "Using"
  echo "---本地数据目录大小---"
  du -sh "$DORIS_DATA"/* 2>/dev/null
}

backup() {
  ts=$(date +%Y%m%d_%H%M%S)
  dst="$ROOT/doris-backup-$ts"
  echo "📦 备份到 $dst..."
  if docker ps --filter name="^${CONTAINER}\$" --format '{{.Names}}' | grep -q "$CONTAINER"; then
    echo "   先安全 flush..."
    docker exec "$CONTAINER" bash -c "/opt/apache-doris/be/bin/stop_be.sh" 2>&1 >/dev/null || true
    sleep 3
    docker exec "$CONTAINER" bash -c "/opt/apache-doris/fe/bin/stop_fe.sh" 2>&1 >/dev/null || true
    sleep 2
  fi
  cp -R "$DORIS_DATA" "$dst"
  du -sh "$dst"
  echo "✅ 完成。如刚刚停过 Doris，需要 ./scripts/doris.sh restart"
}

destroy() {
  echo "⚠️  这会删除容器 + 所有本地数据！"
  read -p "输入 YES 确认: " ans
  if [ "$ans" != "YES" ]; then echo "已取消"; return; fi
  docker rm -f "$CONTAINER" 2>/dev/null || true
  rm -rf "$DORIS_DATA"
  echo "✅ 已销毁"
}

case "$cmd" in
  start)   start ;;
  stop)    stop ;;
  restart) restart ;;
  status)  status ;;
  logs)    logs "$@" ;;
  ps)      ps_cmd ;;
  sql)     sql_cli ;;
  stats)   stats ;;
  backup)  backup ;;
  destroy) destroy ;;
  *)
    echo "用法: $0 {start|stop|restart|status|logs|ps|sql|stats|backup|destroy}"
    exit 1
    ;;
esac
