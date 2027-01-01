"""用户协议签署记录

Revision ID: 0007_user_agreements
Revises: 0006_document_department_ids
Create Date: 2026-12-07

新增 user_agreements 表，记录每个用户对指定版本协议的同意情况，
同一用户同一版本只保留一条记录。
"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0007_user_agreements"
down_revision: str | None = "0006_document_department_ids"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _has_table(table: str) -> bool:
    inspector = sa.inspect(op.get_bind())
    return table in inspector.get_table_names()


def upgrade() -> None:
    if _has_table("user_agreements"):
        return
    op.create_table(
        "user_agreements",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("user_id", sa.BigInteger(), nullable=False),
        sa.Column("agreement_version", sa.String(length=40), nullable=False),
        sa.Column("client", sa.String(length=20), nullable=False, server_default="user"),
        sa.Column("ip", sa.String(length=64), nullable=True),
        sa.Column("user_agent", sa.String(length=255), nullable=True),
        sa.Column("agreed_at", sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "user_id", "agreement_version", name="uq_user_agreements_user_version"
        ),
    )
    op.create_index(
        "ix_user_agreements_version", "user_agreements", ["agreement_version"], unique=False
    )


def downgrade() -> None:
    if not _has_table("user_agreements"):
        return
    op.drop_index("ix_user_agreements_version", table_name="user_agreements")
    op.drop_table("user_agreements")
