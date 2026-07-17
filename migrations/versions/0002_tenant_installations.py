"""Add one-time activation keys and tenant installation metadata.

Revision ID: 0002_tenant_installations
Revises: 0001_initial_control_plane
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0002_tenant_installations"
down_revision: str | Sequence[str] | None = "0001_initial_control_plane"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Create activation and installation tables."""

    op.create_table(
        "tenant_activation_keys",
        sa.Column("key_id", sa.UUID(), nullable=False),
        sa.Column("tenant_id", sa.UUID(), nullable=False),
        sa.Column("key_hash", sa.String(length=64), nullable=False),
        sa.Column("issued_by", sa.UUID(), nullable=False),
        sa.Column("issued_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("status", sa.String(length=16), nullable=False),
        sa.Column("redeemed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenants.tenant_id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("key_id"),
        sa.UniqueConstraint("key_hash"),
    )
    op.create_index(
        "ix_tenant_activation_keys_tenant_status",
        "tenant_activation_keys",
        ["tenant_id", "status"],
    )
    op.create_table(
        "tenant_installations",
        sa.Column("installation_id", sa.UUID(), nullable=False),
        sa.Column("tenant_id", sa.UUID(), nullable=False),
        sa.Column("compose_project", sa.String(length=120), nullable=False),
        sa.Column("api_base_url", sa.String(length=500), nullable=True),
        sa.Column("webhook_base_url", sa.String(length=500), nullable=True),
        sa.Column("runtime_version", sa.String(length=80), nullable=True),
        sa.Column("status", sa.String(length=24), nullable=False),
        sa.Column("registered_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("last_health_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenants.tenant_id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("installation_id"),
        sa.UniqueConstraint("tenant_id"),
    )


def downgrade() -> None:
    """Drop installation metadata and activation keys."""

    op.drop_table("tenant_installations")
    op.drop_index(
        "ix_tenant_activation_keys_tenant_status",
        table_name="tenant_activation_keys",
    )
    op.drop_table("tenant_activation_keys")
