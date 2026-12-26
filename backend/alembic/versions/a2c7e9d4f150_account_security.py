"""account security: email verification, password reset links, sign-out-everywhere, terms consent,
moderation flags

Revision ID: a2c7e9d4f150
Revises: f1b6d2c8e347
"""
import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "a2c7e9d4f150"
down_revision = "f1b6d2c8e347"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("users", sa.Column("email_verified_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("users", sa.Column("token_version", sa.Integer, nullable=False, server_default="0"))
    op.add_column("users", sa.Column("terms_accepted_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("users", sa.Column("is_admin", sa.Boolean, nullable=False, server_default="false"))
    op.add_column("users", sa.Column("banned_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("users", sa.Column("ban_reason", sa.String(300), nullable=True))
    # accounts made before verification existed keep working as they did
    op.execute("UPDATE users SET email_verified_at = COALESCE(created_at, now())")
    op.create_table(
        "auth_tokens",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("purpose", sa.String(10), nullable=False),
        sa.Column("token_hash", sa.String(64), nullable=False, unique=True),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("used_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint("purpose in ('verify', 'reset')", name="ck_auth_token_purpose"),
    )
    op.create_index("ix_auth_tokens_user", "auth_tokens", ["user_id", "purpose"])


def downgrade() -> None:
    op.drop_table("auth_tokens")
    for col in ("ban_reason", "banned_at", "is_admin", "terms_accepted_at", "token_version", "email_verified_at"):
        op.drop_column("users", col)
