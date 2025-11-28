#!/bin/bash

SPACE_NAME="suna"
APP_NAME="$1"
CONFIG_FILE="ecosystem.config.js"

if [ -z "$APP_NAME" ]; then
    echo "未指定应用名，启动整个 SPACE: $SPACE_NAME ..."

    pm2 start "$CONFIG_FILE"

    sleep 1
    echo "显示 SPACE 日志 ..."
    exec pm2 logs "$SPACE_NAME"
else
    echo "启动应用: $APP_NAME ..."

    pm2 start "$CONFIG_FILE" --only "$APP_NAME"

    sleep 1
    echo "显示应用日志: $APP_NAME ..."
    exec pm2 logs "$APP_NAME"
fi

