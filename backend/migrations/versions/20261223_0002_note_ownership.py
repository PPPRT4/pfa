"""Keep unowned legacy notes private and track retryable index changes."""

from alembic import op
import sqlalchemy as sa

revision = "20261223_0002"
down_revision = "20260331_0001"
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table("notes") as notes:
        notes.add_column(sa.Column("user_id", sa.Integer()))
        notes.create_foreign_key("fk_notes_user", "users", ["user_id"], ["id"])
        notes.create_index("ix_notes_user_id", ["user_id"])
        notes.add_column(sa.Column("request_id", sa.String(36)))
        notes.create_unique_constraint("uq_note_request", ["user_id", "request_id"])
        notes.add_column(sa.Column("analysis", sa.JSON()))
        notes.add_column(sa.Column("pending_sync", sa.String(6)))


def downgrade():
    with op.batch_alter_table("notes") as notes:
        notes.drop_constraint("uq_note_request", type_="unique")
        notes.drop_index("ix_notes_user_id")
        notes.drop_constraint("fk_notes_user", type_="foreignkey")
        for column in ("pending_sync", "analysis", "request_id", "user_id"):
            notes.drop_column(column)
