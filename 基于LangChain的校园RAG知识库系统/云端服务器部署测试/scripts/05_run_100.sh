#!/usr/bin/env bash
# 5. 复跑 100 题并自动判分
set -euo pipefail
source "$(dirname "${BASH_SOURCE[0]}")/common.sh"

if [[ ! -f "$TEST_DIR/scripts/run_qa.py" ]]; then
  echo "找不到测试脚本：$TEST_DIR/scripts/run_qa.py" >&2
  exit 1
fi

restart_backend() {
  bash "$SCRIPT_DIR/04_start_services.sh" --backend-only || true
}
trap restart_backend EXIT

log "暂停后端，释放显存给批量测试"
pkill -f "uvicorn src.main:app" || true
sleep 3

cd "$PROJECT_DIR"
export PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True
export HF_HOME="$RAG_HOME/hf"

log "开始 100 题测试"
"$VENV_DIR/bin/python" "$TEST_DIR/scripts/run_qa.py" results_qwen3_30b_100.jsonl

log "自动判分"
"$VENV_DIR/bin/python" "$SCRIPT_DIR/score_100.py"

log "测试完成，结果在 $TEST_DIR"
