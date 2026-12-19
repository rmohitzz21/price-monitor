"""Create initial tables or adopt the original MVP's unversioned database."""
import sqlalchemy as sa
from alembic import op

revision = "0001_pilot"
down_revision = None


def ensure_table(name, *columns):
    inspector = sa.inspect(op.get_bind())
    if not inspector.has_table(name):
        op.create_table(name, *columns)
        return
    existing = {col["name"] for col in inspector.get_columns(name)}
    primary = inspector.get_pk_constraint(name)["constrained_columns"]
    if existing != {col.name for col in columns} or primary != [columns[0].name]:
        raise RuntimeError(f"Unexpected legacy schema for {name}. Check the database before upgrading.")


def upgrade():
    ensure_table("runs", sa.Column("id", sa.Integer, primary_key=True),
                 sa.Column("snapshot", sa.JSON, nullable=False),
                 sa.Column("xlsx", sa.LargeBinary, nullable=False))
    ensure_table("pilot_days", sa.Column("day", sa.String(10), primary_key=True),
                 sa.Column("tick", sa.Integer, nullable=False),
                 sa.Column("attempts", sa.JSON, nullable=False),
                 sa.Column("run_id", sa.Integer),
                 sa.Column("delivery", sa.String(30), nullable=False),
                 sa.Column("sends", sa.Integer, nullable=False))


def downgrade():
    raise RuntimeError("Restore a pre-migration backup to preserve existing reports.")
