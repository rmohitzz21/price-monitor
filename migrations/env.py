from alembic import context
from app.database import engine, metadata


def upgrade(connection):
    if connection.dialect.name == "postgresql":
        connection.exec_driver_sql("SELECT pg_advisory_xact_lock(74261055)")
    context.configure(connection=connection, target_metadata=metadata)
    with context.begin_transaction():
        context.run_migrations()


connection = context.config.attributes.get("connection")
if connection is None:
    with engine.begin() as connection:
        upgrade(connection)
else:
    upgrade(connection)
