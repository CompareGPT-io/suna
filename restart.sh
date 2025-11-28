#!/bin/bash

SPACE_NAME="suna"
APP_NAME="$1"

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"

STOP_SCRIPT="$SCRIPT_DIR/stop.sh"
START_SCRIPT="$SCRIPT_DIR/start.sh"

echo "重启: ${APP_NAME:-整个 SPACE}"

# 停止
bash "$STOP_SCRIPT" "$APP_NAME"

sleep 1

# 启动
exec bash "$START_SCRIPT" "$APP_NAME"

