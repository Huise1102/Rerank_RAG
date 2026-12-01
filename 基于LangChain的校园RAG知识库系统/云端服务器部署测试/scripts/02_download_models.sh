#!/usr/bin/env bash
# 2. 下载 LLM 与检索/精排模型到数据盘
set -euo pipefail
source "$(dirname "${BASH_SOURCE[0]}")/common.sh"

mkdir -p "$MODEL_DIR" "$RAG_HOME/modelscope-cache"
export MODELSCOPE_CACHE="$RAG_HOME/modelscope-cache"
export HF_HOME="$RAG_HOME/hf"

download() {
  local model_id="$1"
  local local_dir="$2"
  if [[ -f "$local_dir/config.json" ]]; then
    log "已存在，跳过：$local_dir"
    return
  fi
  log "下载 $model_id -> $local_dir"
  "$VENV_DIR/bin/modelscope" download --model "$model_id" --local_dir "$local_dir"
}

download "Qwen/Qwen3-30B-A3B-GPTQ-Int4" "$LLM_MODEL_DIR"
download "BAAI/bge-small-zh-v1.5" "$MODEL_DIR/bge-small-zh-v1.5"
download "BAAI/bge-reranker-v2-m3" "$MODEL_DIR/bge-reranker-v2-m3"

log "模型下载完成"
du -sh "$LLM_MODEL_DIR" "$MODEL_DIR/bge-small-zh-v1.5" "$MODEL_DIR/bge-reranker-v2-m3"
