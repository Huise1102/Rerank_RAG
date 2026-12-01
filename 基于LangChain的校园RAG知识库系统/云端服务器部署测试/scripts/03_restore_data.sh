#!/usr/bin/env bash
# 3. 恢复数据库、向量索引、原始文档和测试集
set -euo pipefail
source "$(dirname "${BASH_SOURCE[0]}")/common.sh"

if [[ ! -f "$DATA_BUNDLE" ]]; then
  echo "找不到数据包：$DATA_BUNDLE" >&2
  echo "请先准备或修改 config.env 中的 DATA_BUNDLE" >&2
  exit 1
fi

TMP_DIR="$(mktemp -d)"
trap 'rm -rf "$TMP_DIR"' EXIT

log "解压数据包"
unzip -q "$DATA_BUNDLE" -d "$TMP_DIR"

log "导入 MySQL：$MYSQL_DATABASE"
export MYSQL_PWD="$MYSQL_ROOT_PASSWORD"
mysql -uroot -e "CREATE DATABASE IF NOT EXISTS \`$MYSQL_DATABASE\` DEFAULT CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;"
mysql -uroot "$MYSQL_DATABASE" < "$TMP_DIR/rag_campus.sql"

log "替换索引目录（原目录会备份）"
STAMP="$(date +%Y%m%d%H%M%S)"
if [[ -d "$PROJECT_DIR/indexes" ]]; then
  mv "$PROJECT_DIR/indexes" "$PROJECT_DIR/indexes.bak.$STAMP"
fi
mkdir -p "$PROJECT_DIR/indexes"
cp -a "$TMP_DIR/indexes/." "$PROJECT_DIR/indexes/"

log "替换 storage 目录（原目录会备份）"
if [[ -d "$PROJECT_DIR/storage" ]]; then
  mv "$PROJECT_DIR/storage" "$PROJECT_DIR/storage.bak.$STAMP"
fi
mkdir -p "$PROJECT_DIR/storage"
cp -a "$TMP_DIR/storage/." "$PROJECT_DIR/storage/"

log "恢复 100 题测试集"
mkdir -p "$TEST_DIR"
cp -a "$TMP_DIR/testset/." "$TEST_DIR/"

log "将数据库模型配置切换为 vLLM"
mysql -uroot "$MYSQL_DATABASE" <<SQL
UPDATE system_settings
SET value = JSON_SET(
  value,
  '\$.provider', 'vllm',
  '\$.vllm_base_url', 'http://127.0.0.1:${VLLM_PORT}/v1',
  '\$.vllm_model', '${VLLM_MODEL_NAME}'
)
WHERE \`key\` = 'model_config';
SQL

log "修正文档路径为当前实例的 storage 目录"
DB_HOST=127.0.0.1 \
DB_USER=root \
DB_PASSWORD="$MYSQL_ROOT_PASSWORD" \
DB_NAME="$MYSQL_DATABASE" \
NEW_STORAGE="$PROJECT_DIR/storage" \
"$VENV_DIR/bin/python" - <<'PY'
import os

import pymysql

conn = pymysql.connect(
    host=os.environ["DB_HOST"],
    user=os.environ["DB_USER"],
    password=os.environ["DB_PASSWORD"],
    database=os.environ["DB_NAME"],
    charset="utf8mb4",
)
new_root = os.environ["NEW_STORAGE"].replace("\\", "/").rstrip("/") + "/"
with conn.cursor() as cur:
    for table, column in (("documents", "stored_path"), ("document_versions", "file_path")):
        cur.execute(f"SELECT id, {column} FROM {table} WHERE {column} IS NOT NULL AND {column} <> ''")
        updates = []
        for row_id, path in cur.fetchall():
            normalized = str(path).replace("\\", "/")
            if "/storage/" in normalized:
                updates.append((new_root + normalized.split("/storage/", 1)[1], row_id))
        if updates:
            cur.executemany(f"UPDATE {table} SET {column}=%s WHERE id=%s", updates)
        print(f"{table}.{column}: {len(updates)} 条路径已更新")
conn.commit()
conn.close()
PY

log "数据恢复完成"
mysql -uroot -N -e "SELECT CONCAT('文档数=', COUNT(*)) FROM \`$MYSQL_DATABASE\`.documents;" 2>/dev/null || true
echo "原始索引已备份为 indexes.bak.$STAMP / storage.bak.$STAMP"
