"""知识库指定部门可见

Revision ID: 0005_kb_department_ids
Revises: 0004_wecom_auth
Create Date: 2026-12-06

新增知识库多部门可见字段。visibility=departments 时，
department_ids 保存可选部门 ID 列表；公开/单一部门知识库该字段为空。
"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0005_kb_department_ids"
down_revision: str | None = "0004_wecom_auth"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _has_column(table: str, column: str) -> bool:
    inspector = sa.inspect(op.get_bind())
    return column in {item["name"] for item in inspector.get_columns(table)}


def upgrade() -> None:
    if not _has_column("knowledge_bases", "department_ids"):
        op.add_column("knowledge_bases", sa.Column("department_ids", sa.JSON(), nullable=True))


def downgrade() -> None:
    if _has_column("knowledge_bases", "department_ids"):
        op.drop_column("knowledge_bases", "department_ids")
