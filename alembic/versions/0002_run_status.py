import sqlalchemy as sa

from alembic import op

revision = "0002_run_status"
down_revision = "0001_studio_runs"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "runs",
        sa.Column("status", sa.String(), server_default="running", nullable=False),
    )


def downgrade() -> None:
    op.drop_column("runs", "status")
