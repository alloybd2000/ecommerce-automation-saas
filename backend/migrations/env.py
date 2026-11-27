from alembic import context
from sqlalchemy import create_engine, pool

from app.config import DatabaseSettings, sqlalchemy_url
from app.models import Base

config = context.config


def run_migrations_online() -> None:
    # Tests set sqlalchemy.url on the Alembic config; otherwise DATABASE_URL comes from the
    # environment or .env, as for the app.
    url = config.get_main_option("sqlalchemy.url") or sqlalchemy_url(
        DatabaseSettings().database_url
    )
    engine = create_engine(url, poolclass=pool.NullPool)
    with engine.connect() as connection:
        context.configure(connection=connection, target_metadata=Base.metadata)
        with context.begin_transaction():
            context.run_migrations()


run_migrations_online()
