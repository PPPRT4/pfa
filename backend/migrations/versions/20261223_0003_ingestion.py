"""Track revision-specific work without implicitly uploading legacy notes."""
from alembic import op
import sqlalchemy as sa

revision = "20261223_0003"
down_revision = "20261223_0002"
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table("notes") as notes:
        notes.add_column(sa.Column("revision", sa.Integer(), nullable=False, server_default="1"))
        notes.add_column(sa.Column("processing_status", sa.String(12), nullable=False, server_default="legacy"))
        notes.add_column(sa.Column("attempts", sa.Integer(), nullable=False, server_default="0"))
        notes.add_column(sa.Column("retry_at", sa.DateTime(timezone=True)))
        notes.create_index("ix_notes_work", ["processing_status", "retry_at"])


def downgrade():
    with op.batch_alter_table("notes") as notes:
        notes.drop_index("ix_notes_work")
        for name in ("revision", "processing_status", "attempts", "retry_at"):
            notes.drop_column(name)
