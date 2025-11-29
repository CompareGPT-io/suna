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

# 统一处理启动列表，剔除不存在或已运行的进程
FINAL_START_LIST=()
for PROC in "${PROCESS_NAMES[@]}"; do
    if [[ " ${ALL_PROCESSES[*]} " != *" $PROC "* ]]; then
        echo "⚠️ 进程 $PROC 在 $CONFIG_FILE 中未找到，已剔除"
        continue
    fi
    STATUS=$(pm2 jlist 2>/dev/null | jq -r ".[] | select(.name==\"$PROC\") | .pm2_env.status")
    if [[ "$STATUS" == "online" ]]; then
        echo "✔ 进程 $PROC 已运行，跳过"
    else
        FINAL_START_LIST+=("$PROC")
    fi
done

if [[ ${#FINAL_START_LIST[@]} -eq 0 ]]; then
    echo "✨ 所有目标进程均已运行，无需启动"
    exit 0
fi

# 循环启动进程（inline）
for PROC in "${FINAL_START_LIST[@]}"; do
    echo "🚀 启动进程: $PROC ..."
    pm2 start "$CONFIG_FILE" --only "$PROC"
done

# 打印启动进程日志
echo ""
echo "📜 显示启动进程的日志（实时）..."
REGEX=$(IFS='|'; echo "${FINAL_START_LIST[*]}")
pm2 logs | grep -E "$REGEX"


