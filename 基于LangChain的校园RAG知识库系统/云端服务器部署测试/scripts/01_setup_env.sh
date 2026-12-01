#!/usr/bin/env bash
# 1. 安装系统依赖、创建虚拟环境、安装 Python 依赖与 vLLM
set -euo pipefail
source "$(dirname "${BASH_SOURCE[0]}")/common.sh"

need_root
log "安装 MySQL、Redis、unzip 等系统依赖"
export DEBIAN_FRONTEND=noninteractive
apt-get update -y
apt-get install -y mysql-server redis-server unzip zip curl

service mysql start || true
service redis-server start || true

log "配置 MySQL root 密码（如果尚未设置）"
if mysql -uroot -e "SELECT 1" >/dev/null 2>&1; then
  mysql -uroot <<SQL
ALTER USER 'root'@'localhost' IDENTIFIED WITH mysql_native_password BY '${MYSQL_ROOT_PASSWORD}';
FLUSH PRIVILEGES;
SQL
  log "MySQL root 密码已设置"
else
  log "MySQL root 已有密码，跳过"
fi

log "创建虚拟环境：$VENV_DIR"
mkdir -p "$RAG_HOME"
if [[ ! -x "$VENV_DIR/bin/python" ]]; then
  "$PYTHON_BIN" -m venv "$VENV_DIR"
fi
# shellcheck disable=SC1091
source "$VENV_DIR/bin/activate"
pip install -U pip wheel

log "安装后端依赖"
pip install -r "$PROJECT_DIR/backend/requirements.txt"

log "安装 vLLM ${VLLM_VERSION}"
pip install "vllm==${VLLM_VERSION}"

log "安装 modelscope（模型下载用）"
pip install -U modelscope

log "环境安装完成"
"$VENV_DIR/bin/python" -c "import vllm, torch; print('vllm', vllm.__version__, 'torch', torch.__version__)"
