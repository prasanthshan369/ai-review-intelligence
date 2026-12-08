"""Agent 4 responses and brand voices.

Revision ID: 0002_agent4_responses
Revises: 0001_initial_schema
Create Date: 2026-12-08 10:00:00

"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0002_agent4_responses"
down_revision: str | Sequence[str] | None = "0001_initial_schema"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _timestamps() -> list[sa.Column]:  # type: ignore[type-arg]
    return [
        sa.Column(
            name,
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        )
        for name in ("created_at", "updated_at")
    ]


def upgrade() -> None:
    op.create_table(
        "brand_voices",
        sa.Column("brand_id", sa.Integer(), nullable=False),
        sa.Column(
            "config",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default="{}",
            nullable=False,
        ),
        *_timestamps(),
        sa.ForeignKeyConstraint(["brand_id"], ["brands.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("brand_id"),
    )

    jsonb = postgresql.JSONB(astext_type=sa.Text())
    op.create_table(
        "responses",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("review_id", sa.Text(), nullable=False),
        sa.Column("job_id", sa.Uuid(), nullable=True),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("review_sentiment", sa.String(length=32), nullable=True),
        sa.Column("generated_response", sa.Text(), nullable=True),
        sa.Column("response_language", sa.String(length=64), nullable=True),
        sa.Column("uniqueness_score", sa.Float(), nullable=True),
        sa.Column("reply", jsonb, nullable=True),
        sa.Column("uniqueness", jsonb, nullable=True),
        sa.Column("store_check_skipped", sa.Boolean(), server_default="false", nullable=False),
        sa.Column("attempts", sa.Integer(), server_default="0", nullable=False),
        sa.Column("guardrail_status", sa.String(length=32), nullable=True),
        sa.Column("guardrail_findings", jsonb, server_default="[]", nullable=False),
        sa.Column("approval_required", sa.Boolean(), server_default="false", nullable=False),
        sa.Column("manual_review_reasons", jsonb, server_default="[]", nullable=False),
        sa.Column(
            "approval_status", sa.String(length=32), server_default="Pending", nullable=False
        ),
        sa.Column("auto_approved", sa.Boolean(), server_default="false", nullable=False),
        sa.Column("low_uniqueness", sa.Boolean(), server_default="false", nullable=False),
        sa.Column(
            "publishing_status", sa.String(length=32), server_default="Pending", nullable=False
        ),
        sa.Column("published_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("published_reply_id", sa.String(length=255), nullable=True),
        sa.Column("error_details", sa.Text(), nullable=True),
        sa.Column("edited", sa.Boolean(), server_default="false", nullable=False),
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("rejection_reason", sa.Text(), nullable=True),
        sa.Column("processed_at", sa.DateTime(timezone=True), nullable=False),
        *_timestamps(),
        sa.CheckConstraint("status IN ('Success', 'Failed')", name="ck_responses_status"),
        sa.CheckConstraint(
            "approval_status IN ('Pending', 'Approved', 'Rejected')",
            name="ck_responses_approval_status",
        ),
        sa.CheckConstraint(
            "publishing_status IN ('Pending', 'Published', 'Failed')",
            name="ck_responses_publishing_status",
        ),
        sa.ForeignKeyConstraint(["review_id"], ["reviews.review_id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["job_id"], ["jobs.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("review_id"),
    )
    op.create_index("ix_responses_job_id", "responses", ["job_id"], unique=False)
    op.create_index(
        "ix_responses_approval_status", "responses", ["approval_status"], unique=False
    )


def downgrade() -> None:
    op.drop_index("ix_responses_approval_status", table_name="responses")
    op.drop_index("ix_responses_job_id", table_name="responses")
    op.drop_table("responses")
    op.drop_table("brand_voices")
