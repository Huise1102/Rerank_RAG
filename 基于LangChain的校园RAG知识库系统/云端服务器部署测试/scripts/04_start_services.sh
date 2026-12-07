#!/usr/bin/env bash
# 4. 启动 vLLM 与后端；--backend-only 只重启后端
set -euo pipefail
source "$(dirname "${BASH_SOURCE[0]}")/common.sh"

BACKEND_ONLY=0
if [[ "${1:-}" == "--backend-only" ]]; then
  BACKEND_ONLY=1
fi

if [[ "$BACKEND_ONLY" -eq 0 ]]; then
  log "停止旧的 vLLM"
  pkill -f "vllm serve" || true
  sleep 3

  log "启动 vLLM：$LLM_MODEL_DIR"
  nohup env \
    HF_HOME="$RAG_HOME/hf" \
    VLLM_NO_USAGE_STATS=1 \
    PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True \
    "$VENV_DIR/bin/vllm" serve "$LLM_MODEL_DIR" \
      --served-model-name "$VLLM_MODEL_NAME" \
      --host 127.0.0.1 \
      --port "$VLLM_PORT" \
      --quantization gptq_marlin \
      --dtype float16 \
      --max-model-len 8192 \
      --gpu-memory-utilization 0.74 \
      --max-num-seqs 2 \
      --enable-auto-tool-choice \
      --tool-call-parser hermes \
      > "$LOG_DIR/vllm.log" 2>&1 &
  echo $! > "$LOG_DIR/vllm.pid"

  wait_http "http://127.0.0.1:${VLLM_PORT}/v1/models" "vLLM" 300
fi

log "停止旧的后端"
pkill -f "uvicorn src.main:app" || true
sleep 2

log "启动后端：127.0.0.1:${BACKEND_PORT}"
cd "$PROJECT_DIR/backend"
nohup env \
  HF_HOME="$RAG_HOME/hf" \
  EMBEDDING_DEVICE=cuda \
  EMBEDDING_MODEL="$MODEL_DIR/bge-small-zh-v1.5" \
  RERANKER_MODEL="$MODEL_DIR/bge-reranker-v2-m3" \
  LLM_PROVIDER=vllm \
  VLLM_BASE_URL="http://127.0.0.1:${VLLM_PORT}/v1" \
  VLLM_MODEL="$VLLM_MODEL_NAME" \
  CORS_ORIGINS="http://localhost,http://127.0.0.1,http://localhost:5173,http://127.0.0.1:5173,http://localhost:5174,http://127.0.0.1:5174,http://localhost:5175,http://127.0.0.1:5175,http://localhost:5176,http://127.0.0.1:5176" \
  PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True \
  "$BACKEND_VENV_DIR/bin/python" -m uvicorn src.main:app --host 127.0.0.1 --port "$BACKEND_PORT" \
  > "$LOG_DIR/backend.log" 2>&1 &
echo $! > "$LOG_DIR/backend.pid"

wait_http "http://127.0.0.1:${BACKEND_PORT}/health" "后端" 180

if [[ "${START_TUNNEL:-0}" == "1" ]]; then
  if command -v cloudflared >/dev/null 2>&1; then
    log "启动临时公网隧道（地址会变，App 需重新打包）"
    pkill -f "cloudflared tunnel --url" || true
    nohup cloudflared tunnel --url "http://127.0.0.1:${BACKEND_PORT}" \
      > "$LOG_DIR/cloudflared.log" 2>&1 &
    sleep 8
    grep -o 'https://[a-z0-9-]*\.trycloudflare\.com' "$LOG_DIR/cloudflared.log" | head -1 || true
  else
    log "未安装 cloudflared，跳过隧道"
  fi
fi

log "服务启动完成"
echo "后端健康检查：http://127.0.0.1:${BACKEND_PORT}/health"
echo "日志目录：$LOG_DIR"
