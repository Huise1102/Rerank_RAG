#!/usr/bin/env bash
# 一键恢复：装环境 -> 下模型 -> 恢复数据 -> 启动服务
set -euo pipefail
source "$(dirname "${BASH_SOURCE[0]}")/common.sh"

cd "$SCRIPT_DIR"
bash 01_setup_env.sh
bash 02_download_models.sh
bash 03_restore_data.sh
bash 04_start_services.sh

log "全部完成。复跑 100 题：bash $SCRIPT_DIR/05_run_100.sh"
