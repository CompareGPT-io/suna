#!/bin/bash

# ==============================
# 用法:
# ./restart.sh            # 操作整个 SPACE_NAME
# ./restart.sh app-name   # 操作指定应用
# ==============================

SPACE_NAME="suna"   # 默认 space 名称
APP_NAME="$1"

CONFIG_FILE="ecosystem.config.js"

if [ -z "$APP_NAME" ]; then
    echo "未指定应用名，操作整个 SPACE_NAME: $SPACE_NAME ..."

    # 删除整个 space 下的所有应用
    echo "删除 $SPACE_NAME 下所有应用 ..."
    pm2 delete "$SPACE_NAME"

    # 启动 ecosystem 配置
    echo "重新启动 $CONFIG_FILE 中的应用 ..."
    pm2 start "$CONFIG_FILE"

    # 等待启动完成
    sleep 2

    # 显示日志
    echo "正在显示 $SPACE_NAME 下应用日志..."
    exec pm2 logs "$SPACE_NAME" 

else
    echo "操作指定应用 $APP_NAME ..."

    if pm2 list | grep -q "$APP_NAME"; then
        pm2 restart "$APP_NAME"
    else
        pm2 start "$CONFIG_FILE" --only "$APP_NAME"
    fi

    sleep 2
    echo "正在显示 $APP_NAME 日志..."
    exec pm2 logs "$APP_NAME" 
fi


