import sqlalchemy as sa

from alembic import op

revision = "0005_conversation_events"
down_revision = "0004_conversations"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "conversation_events",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("conversation_id", sa.String(), nullable=False),
        sa.Column("kind", sa.String(), nullable=False),
        sa.Column("reference_id", sa.String(), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(), server_default=sa.func.now(), nullable=False
        ),
        sa.UniqueConstraint("conversation_id", "kind", "reference_id"),
        sqlite_autoincrement=True,
    )
    op.create_index(
        "ix_conversation_events_conversation_id_id",
        "conversation_events",
        ["conversation_id", "id"],
    )
    op.create_table(
        "conversation_actions",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("conversation_id", sa.String(), nullable=False),
        sa.Column("client_request_id", sa.String(), nullable=False),
        sa.Column("kind", sa.String(), nullable=False),
        sa.Column("payload_hash", sa.String(), nullable=False),
        sa.Column("reference_id", sa.String(), nullable=False),
        sa.Column("assistant_id", sa.Integer(), nullable=True),
        sa.UniqueConstraint("conversation_id", "client_request_id"),
    )
    op.create_table(
        "image_requests",
        sa.Column("id", sa.String(), primary_key=True),
        sa.Column("prompt", sa.String(), nullable=False),
        sa.Column("mode", sa.String(), nullable=False),
        sa.Column("source_artifact_id", sa.String(), nullable=True),
        sa.Column("source_media_type", sa.String(), nullable=True),
        sa.Column("result_artifact_id", sa.String(), nullable=True),
        sa.Column("result_media_type", sa.String(), nullable=True),
        sa.Column("status", sa.String(), nullable=False),
        sa.Column("error", sa.String(), nullable=True),
        sa.Column("error_status", sa.Integer(), nullable=True),
        sa.Column(
            "created_at", sa.DateTime(), server_default=sa.func.now(), nullable=False
        ),
    )
    op.execute(
        sa.text(
            "INSERT INTO conversation_events "
            "(conversation_id, kind, reference_id, created_at) "
            "SELECT conversation_id, 'chat', CAST(id AS VARCHAR), created_at "
            "FROM chat_messages ORDER BY id"
        )
    )


def downgrade() -> None:
    # Downgrade permanently loses timeline links, idempotency keys and image requests.
    op.drop_table("image_requests")
    op.drop_table("conversation_actions")
    op.drop_index(
        "ix_conversation_events_conversation_id_id", table_name="conversation_events"
    )
    op.drop_table("conversation_events")
