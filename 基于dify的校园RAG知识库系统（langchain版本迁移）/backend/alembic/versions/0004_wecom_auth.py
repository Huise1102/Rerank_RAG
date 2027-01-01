"""企业微信身份绑定表（历史迁移）

Revision ID: 0004_wecom_auth
Revises: 0003_stage3_governance
Create Date: 2026-11-13

企业微信登录已整体移除，本迁移仅保留用于维持既有迁移链；
新库执行到 0008_drop_auth_identities 时会删除该表。
"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0004_wecom_auth"
down_revision: str | None = "0003_stage3_governance"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _has_table(name: str) -> bool:
    return sa.inspect(op.get_bind()).has_table(name)


def _has_index(table: str, index: str) -> bool:
    return index in {item["name"] for item in sa.inspect(op.get_bind()).get_indexes(table)}


def upgrade() -> None:
    if not _has_table("auth_identities"):
        op.create_table(
            "auth_identities",
            sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
            sa.Column("provider", sa.String(20), nullable=False, server_default="wecom"),
            sa.Column("external_id", sa.String(128), nullable=False),
            sa.Column(
                "user_id",
                sa.BigInteger(),
                sa.ForeignKey("users.id", ondelete="CASCADE"),
                nullable=False,
            ),
            sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
            sa.Column("updated_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
            sa.UniqueConstraint(
                "provider", "external_id", name="uq_auth_identities_external"
            ),
        )
    if not _has_index("auth_identities", "ix_auth_identities_user"):
        op.create_index("ix_auth_identities_user", "auth_identities", ["user_id"])


def downgrade() -> None:
    if _has_table("auth_identities"):
        op.drop_table("auth_identities")
