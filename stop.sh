#!/bin/bash

SPACE_NAME="suna"
APP_NAME="$1"

if [ -z "$APP_NAME" ]; then
    echo "未指定应用名，停止整个 SPACE: $SPACE_NAME ..."

    pm2 delete "$SPACE_NAME"
else
    echo "停止应用: $APP_NAME ..."
    pm2 delete "$APP_NAME"
fi

