#!/bin/bash

CONFIG_FILE="ecosystem.config.js"
PROCESS_NAMES=("$@")  # 支持传入多个进程名

# 从 ecosystem.config.js 获取所有进程名
ALL_PROCESSES=($(grep -oP "name:\s*['\"]\K[^'\"]+" "$CONFIG_FILE"))

if [[ ${#ALL_PROCESSES[@]} -eq 0 ]]; then
    echo "❌ 在 $CONFIG_FILE 中未找到任何进程"
    exit 1
fi

# 如果没有指定进程名，则默认操作所有进程
if [[ ${#PROCESS_NAMES[@]} -eq 0 ]]; then
    PROCESS_NAMES=("${ALL_PROCESSES[@]}")
fi

# 统一处理停止列表，剔除不存在或未运行的进程
FINAL_STOP_LIST=()
for PROC in "${PROCESS_NAMES[@]}"; do
    if [[ " ${ALL_PROCESSES[*]} " != *" $PROC "* ]]; then
        echo "⚠️ 进程 $PROC 在 $CONFIG_FILE 中未找到，已跳过"
        continue
    fi
    STATUS=$(pm2 jlist 2>/dev/null | jq -r ".[] | select(.name==\"$PROC\") | .pm2_env.status")
    if [[ "$STATUS" == "online" ]]; then
        FINAL_STOP_LIST+=("$PROC")
    else
        echo "⚠️ 进程 $PROC 未运行，无需停止"
    fi
done

if [[ ${#FINAL_STOP_LIST[@]} -eq 0 ]]; then
    echo "🟡 未找到需要停止的进程"
    exit 0
fi

echo "🛑 停止进程: ${FINAL_STOP_LIST[*]} ..."
pm2 stop "${FINAL_STOP_LIST[@]}"



