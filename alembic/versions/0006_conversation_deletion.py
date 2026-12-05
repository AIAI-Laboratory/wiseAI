import sqlalchemy as sa

from alembic import op

revision = "0006_conversation_deletion"
down_revision = "0005_conversation_events"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "conversations",
        sa.Column("deleting", sa.Boolean(), server_default=sa.false(), nullable=False),
    )
    op.create_table(
        "artifact_deletions",
        sa.Column("artifact_id", sa.String(), primary_key=True),
    )


def downgrade() -> None:
    op.drop_table("artifact_deletions")
    op.drop_column("conversations", "deleting")
