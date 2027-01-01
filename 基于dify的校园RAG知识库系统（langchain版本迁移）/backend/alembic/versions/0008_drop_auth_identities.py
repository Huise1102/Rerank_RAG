"""移除企业微信身份绑定表

Revision ID: 0008_drop_auth_identities
Revises: 0007_user_agreements
Create Date: 2026-12-07

企业微信登录已整体移除，删除不再使用的 auth_identities 表。
"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0008_drop_auth_identities"
down_revision: str | None = "0007_user_agreements"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _has_table(name: str) -> bool:
    return sa.inspect(op.get_bind()).has_table(name)


def upgrade() -> None:
    if _has_table("auth_identities"):
        op.drop_table("auth_identities")


def downgrade() -> None:
    if _has_table("auth_identities"):
        return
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
        sa.UniqueConstraint("provider", "external_id", name="uq_auth_identities_external"),
    )
    op.create_index("ix_auth_identities_user", "auth_identities", ["user_id"])
