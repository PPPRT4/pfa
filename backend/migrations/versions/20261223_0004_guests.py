"""Keep guest expiry and daily quotas across restarts."""
from alembic import op
import sqlalchemy as sa

revision = "20261223_0004"
down_revision = "20261223_0003"
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table("users") as users:
        users.add_column(sa.Column("guest_seen", sa.DateTime(timezone=True)))
        users.add_column(sa.Column("usage_day", sa.Date()))
        users.add_column(sa.Column("questions", sa.Integer(), nullable=False, server_default="0"))
        users.add_column(sa.Column("writes", sa.Integer(), nullable=False, server_default="0"))
        users.create_index("ix_users_guest_seen", ["guest_seen"])
    op.execute("UPDATE users SET guest_seen=CURRENT_TIMESTAMP "
               "WHERE hashed_password='!' AND email LIKE '%@guest.invalid'")
    op.create_table("demo_usage", sa.Column("kind", sa.String(), primary_key=True),
                    sa.Column("day", sa.Date(), nullable=False),
                    sa.Column("count", sa.Integer(), nullable=False))


def downgrade():
    op.drop_table("demo_usage")
    with op.batch_alter_table("users") as users:
        users.drop_index("ix_users_guest_seen")
        for column in ("writes", "questions", "usage_day", "guest_seen"):
            users.drop_column(column)
