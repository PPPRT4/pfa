"""Remember the source of each imported note without storing the original file."""
from alembic import op
import sqlalchemy as sa

revision = "20261223_0005"
down_revision = "20261223_0004"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("notes", sa.Column("import_info", sa.JSON()))


def downgrade():
    op.drop_column("notes", "import_info")
