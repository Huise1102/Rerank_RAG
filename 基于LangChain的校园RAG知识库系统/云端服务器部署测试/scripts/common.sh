#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_DIR="$(cd "$SCRIPT_DIR/../.." && pwd)"

if [[ -f "$SCRIPT_DIR/config.env" ]]; then
  # shellcheck disable=SC1091
  source "$SCRIPT_DIR/config.env"
fi

PROJECT_DIR="${PROJECT_DIR:-$REPO_DIR}"
RAG_HOME="${RAG_HOME:-/root/autodl-tmp}"
PYTHON_BIN="${PYTHON_BIN:-python}"
VENV_DIR="${VENV_DIR:-$RAG_HOME/rag-venv}"
BACKEND_VENV_DIR="${BACKEND_VENV_DIR:-$RAG_HOME/backend-venv}"
MODEL_DIR="${MODEL_DIR:-$RAG_HOME/models}"
DATA_BUNDLE="${DATA_BUNDLE:-$SCRIPT_DIR/../数据包/rag-autodl-data.zip}"

MYSQL_ROOT_PASSWORD="${MYSQL_ROOT_PASSWORD:-123456}"
MYSQL_DATABASE="${MYSQL_DATABASE:-rag_campus}"

BACKEND_PORT="${BACKEND_PORT:-8004}"
VLLM_PORT="${VLLM_PORT:-8000}"
VLLM_MODEL_NAME="${VLLM_MODEL_NAME:-qwen3-30b-a3b}"
LLM_MODEL_DIR="${LLM_MODEL_DIR:-$MODEL_DIR/Qwen3-30B-A3B-GPTQ-Int4}"
VLLM_VERSION="${VLLM_VERSION:-0.34.0}"

LOG_DIR="$RAG_HOME/logs"
TEST_DIR="$PROJECT_DIR/测试语料/问答测试_20261123"

mkdir -p "$LOG_DIR"

log() {
  printf '[%s] %s\n' "$(date '+%H:%M:%S')" "$*"
}

need_root() {
  if [[ "$(id -u)" -ne 0 ]]; then
    echo "请用 root 运行，或加 sudo" >&2
    exit 1
  fi
}

wait_http() {
  local url="$1"
  local name="$2"
  local timeout="${3:-180}"
  local elapsed=0
  until curl -fsS --max-time 3 "$url" >/dev/null 2>&1; do
    if (( elapsed >= timeout )); then
      echo "$name 在 ${timeout}s 内未就绪：$url" >&2
      return 1
    fi
    sleep 5
    elapsed=$((elapsed + 5))
  done
  log "$name 已就绪：$url"
}
