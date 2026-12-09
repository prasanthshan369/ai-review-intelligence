"""Response soft-versioning and job_responses association history.

Revision ID: 0004_response_versioning_and_job_links
Revises: 0003_idempotent_reviews
Create Date: 2026-12-09 16:00:00

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0004_response_versioning"
down_revision: str | Sequence[str] | None = "0003_idempotent_reviews"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _find_review_id_unique_constraint(conn: sa.Connection) -> str | None:
    inspector = sa.inspect(conn)
    for uc in inspector.get_unique_constraints("responses"):
        if uc.get("column_names") == ["review_id"]:
            name = uc.get("name")
            return str(name) if name is not None else None
    return None


def upgrade() -> None:
    conn = op.get_bind()
    is_sqlite = conn.dialect.name == "sqlite"

    op.add_column(
        "responses",
        sa.Column("version", sa.Integer(), server_default="1", nullable=False),
    )
    op.add_column(
        "responses",
        sa.Column("is_current", sa.Boolean(), server_default="true", nullable=False),
    )
    op.add_column(
        "responses",
        sa.Column("superseded_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "responses",
        sa.Column("superseded_by_id", sa.Uuid(), nullable=True),
    )

    uq_name = _find_review_id_unique_constraint(conn)
    if is_sqlite:
        with op.batch_alter_table("responses") as batch_op:
            if uq_name is not None:
                batch_op.drop_constraint(uq_name, type_="unique")
            batch_op.create_foreign_key(
                "fk_responses_superseded_by_id",
                "responses",
                ["superseded_by_id"],
                ["id"],
                ondelete="SET NULL",
            )
    else:
        if uq_name is not None:
            op.drop_constraint(uq_name, "responses", type_="unique")
        op.create_foreign_key(
            "fk_responses_superseded_by_id",
            "responses",
            "responses",
            ["superseded_by_id"],
            ["id"],
            ondelete="SET NULL",
        )

    op.create_index("ix_responses_review_id", "responses", ["review_id"], unique=False)
    op.create_index("ix_responses_is_current", "responses", ["is_current"], unique=False)
    op.create_index(
        "uq_responses_current_review",
        "responses",
        ["review_id"],
        unique=True,
        postgresql_where=sa.text("is_current = true"),
        sqlite_where=sa.text("is_current = 1"),
    )

    op.create_table(
        "job_responses",
        sa.Column("job_id", sa.Uuid(), nullable=False),
        sa.Column("response_id", sa.Uuid(), nullable=False),
        sa.Column("disposition", sa.String(length=32), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "disposition IN ('generated', 'reused', 'skipped_protected', 'failed')",
            name="ck_job_responses_disposition",
        ),
        sa.ForeignKeyConstraint(["job_id"], ["jobs.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["response_id"], ["responses.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("job_id", "response_id"),
    )
    op.create_index(
        "ix_job_responses_response_id", "job_responses", ["response_id"], unique=False
    )

    # Backfill job -> response links for all existing Agent 4 jobs without modifying responses.
    conn.execute(
        sa.text(
            """
            INSERT INTO job_responses (job_id, response_id, disposition)
            SELECT
                r.job_id,
                r.id,
                CASE WHEN r.status = 'Failed' THEN 'failed' ELSE 'generated' END
            FROM responses r
            WHERE r.job_id IS NOT NULL
            ON CONFLICT (job_id, response_id) DO NOTHING
            """
        )
    )


def downgrade() -> None:
    conn = op.get_bind()
    is_sqlite = conn.dialect.name == "sqlite"

    duplicates = conn.execute(
        sa.text(
            """
            SELECT review_id
            FROM responses
            GROUP BY review_id
            HAVING COUNT(*) > 1
            LIMIT 1
            """
        )
    ).first()
    if duplicates is not None:
        raise RuntimeError(
            "Cannot downgrade: multiple response versions exist for at least one review_id. "
            "Refusing to lose historical versions."
        )

    op.drop_index("ix_job_responses_response_id", table_name="job_responses")
    op.drop_table("job_responses")

    op.drop_index("uq_responses_current_review", table_name="responses")
    op.drop_index("ix_responses_is_current", table_name="responses")
    op.drop_index("ix_responses_review_id", table_name="responses")

    if is_sqlite:
        with op.batch_alter_table("responses") as batch_op:
            batch_op.drop_constraint("fk_responses_superseded_by_id", type_="foreignkey")
            batch_op.create_unique_constraint("uq_responses_review_id", ["review_id"])
    else:
        op.drop_constraint("fk_responses_superseded_by_id", "responses", type_="foreignkey")
        op.create_unique_constraint("responses_review_id_key", "responses", ["review_id"])

    op.drop_column("responses", "superseded_by_id")
    op.drop_column("responses", "superseded_at")
    op.drop_column("responses", "is_current")
    op.drop_column("responses", "version")
