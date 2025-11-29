#!/bin/bash

# restart.sh
# 用法:
# ./restart.sh             # 重启所有进程
# ./restart.sh proc1 proc2 # 重启指定进程

PROCESS_NAMES=("$@")

# 调用 stop.sh
if [[ ${#PROCESS_NAMES[@]} -eq 0 ]]; then
    echo "🔄 停止所有进程..."
else
    echo "🔄 停止指定进程: ${PROCESS_NAMES[*]}"
fi
./stop.sh "${PROCESS_NAMES[@]}"

# 调用 start.sh
if [[ ${#PROCESS_NAMES[@]} -eq 0 ]]; then
    echo "🔄 启动所有进程..."
else
    echo "🔄 启动指定进程: ${PROCESS_NAMES[*]}"
fi
./start.sh "${PROCESS_NAMES[@]}"

