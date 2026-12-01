#!/usr/bin/env bash
# 在旧实例上重新打包数据包（数据库 + 索引 + 原始文档 + 测试集）
set -euo pipefail
source "$(dirname "${BASH_SOURCE[0]}")/common.sh"

OUT="${1:-$RAG_HOME/rag-autodl-data.zip}"
TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT

export MYSQL_PWD="$MYSQL_ROOT_PASSWORD"
log "导出数据库：$MYSQL_DATABASE"
mysqldump -uroot --single-transaction --quick "$MYSQL_DATABASE" > "$TMP/rag_campus.sql"

log "复制索引、原始文档和测试集"
cp -a "$PROJECT_DIR/indexes" "$TMP/indexes"
cp -a "$PROJECT_DIR/storage" "$TMP/storage"
mkdir -p "$TMP/testset"
cp -a "$TEST_DIR/." "$TMP/testset/"

log "打包到：$OUT"
rm -f "$OUT"
(cd "$TMP" && zip -qr "$OUT" .)
du -sh "$OUT"
