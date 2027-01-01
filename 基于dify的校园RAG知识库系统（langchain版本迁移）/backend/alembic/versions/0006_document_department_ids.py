"""文档指定部门可见

Revision ID: 0006_document_department_ids
Revises: 0005_kb_department_ids
Create Date: 2026-12-06

visibility=departments 时，department_ids 保存可选部门 ID 列表，
department_scope 保存用于 SQL/检索过滤的逗号包围字符串（如 ,1,8,）。
"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0006_document_department_ids"
down_revision: str | None = "0005_kb_department_ids"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _has_column(table: str, column: str) -> bool:
    inspector = sa.inspect(op.get_bind())
    return column in {item["name"] for item in inspector.get_columns(table)}


def upgrade() -> None:
    if not _has_column("documents", "department_ids"):
        op.add_column("documents", sa.Column("department_ids", sa.JSON(), nullable=True))
    if not _has_column("documents", "department_scope"):
        op.add_column("documents", sa.Column("department_scope", sa.String(length=255), nullable=True))


def downgrade() -> None:
    if _has_column("documents", "department_scope"):
        op.drop_column("documents", "department_scope")
    if _has_column("documents", "department_ids"):
        op.drop_column("documents", "department_ids")
