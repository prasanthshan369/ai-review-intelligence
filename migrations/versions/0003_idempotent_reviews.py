"""Idempotent review identity, content hashes, and job_reviews history.

Revision ID: 0003_idempotent_reviews
Revises: 0002_agent4_responses
Create Date: 2026-12-09 10:55:00

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

from core.reviews.identity import compute_content_hash_fields, compute_location_key

revision: str = "0003_idempotent_reviews"
down_revision: str | Sequence[str] | None = "0002_agent4_responses"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("reviews", sa.Column("external_review_id", sa.Text(), nullable=True))
    op.add_column("reviews", sa.Column("location_key", sa.String(length=512), nullable=True))
    op.add_column("reviews", sa.Column("content_hash", sa.String(length=64), nullable=True))
    op.add_column(
        "reviews", sa.Column("content_fingerprint", sa.String(length=64), nullable=True)
    )

    conn = op.get_bind()
    rows = conn.execute(
        sa.text(
            """
            SELECT
                r.review_id,
                r.review_text,
                r.star_rating,
                r.reviewer_name,
                r.review_date,
                r.business_description,
                s.business_name,
                s.business_category,
                s.gbp_location_id,
                b.name AS brand_name
            FROM reviews r
            JOIN stores s ON r.store_id = s.id
            JOIN brands b ON s.brand_id = b.id
            """
        )
    ).mappings()

    for row in rows:
        location_key = compute_location_key(
            row["gbp_location_id"], row["brand_name"], row["business_name"]
        )
        content_hash = compute_content_hash_fields(
            business_name=row["business_name"],
            brand_name=row["brand_name"],
            business_category=row["business_category"],
            review_text=row["review_text"],
            star_rating=row["star_rating"],
            reviewer_name=row["reviewer_name"],
            review_date=row["review_date"],
            business_description=row["business_description"],
        )
        conn.execute(
            sa.text(
                """
                UPDATE reviews
                SET external_review_id = :external_review_id,
                    location_key = :location_key,
                    content_hash = :content_hash
                WHERE review_id = :review_id
                """
            ),
            {
                "review_id": row["review_id"],
                "external_review_id": row["review_id"],
                "location_key": location_key,
                "content_hash": content_hash,
            },
        )

    op.alter_column("reviews", "location_key", nullable=False)
    op.alter_column("reviews", "content_hash", nullable=False)

    op.create_unique_constraint(
        "uq_reviews_location_external_id",
        "reviews",
        ["location_key", "external_review_id"],
    )
    op.create_unique_constraint(
        "uq_reviews_content_fingerprint",
        "reviews",
        ["content_fingerprint"],
    )

    op.create_table(
        "job_reviews",
        sa.Column("job_id", sa.Uuid(), nullable=False),
        sa.Column("review_id", sa.Text(), nullable=False),
        sa.Column("disposition", sa.String(length=32), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "disposition IN ('new', 'updated', 'reused', 'failed')",
            name="ck_job_reviews_disposition",
        ),
        sa.ForeignKeyConstraint(["job_id"], ["jobs.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["review_id"], ["reviews.review_id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("job_id", "review_id"),
    )
    op.create_index("ix_job_reviews_review_id", "job_reviews", ["review_id"], unique=False)

    # Preserve existing job -> review associations for all historical jobs.
    conn.execute(
        sa.text(
            """
            INSERT INTO job_reviews (job_id, review_id, disposition)
            SELECT
                ra.job_id,
                ra.review_id,
                CASE WHEN ra.status = 'Success' THEN 'new' ELSE 'failed' END
            FROM review_analyses ra
            WHERE ra.job_id IS NOT NULL
            ON CONFLICT (job_id, review_id) DO NOTHING
            """
        )
    )


def downgrade() -> None:
    op.drop_index("ix_job_reviews_review_id", table_name="job_reviews")
    op.drop_table("job_reviews")
    op.drop_constraint("uq_reviews_content_fingerprint", "reviews", type_="unique")
    op.drop_constraint("uq_reviews_location_external_id", "reviews", type_="unique")
    op.drop_column("reviews", "content_fingerprint")
    op.drop_column("reviews", "content_hash")
    op.drop_column("reviews", "location_key")
    op.drop_column("reviews", "external_review_id")

