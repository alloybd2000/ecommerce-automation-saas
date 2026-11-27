import os

from alembic import context
from sqlalchemy import create_engine, pool

from app.config import sqlalchemy_url
from app.models import Base

config = context.config


def run_migrations_online() -> None:
    # Tests set sqlalchemy.url on the Alembic config; deploys set DATABASE_URL.
    url = config.get_main_option("sqlalchemy.url") or sqlalchemy_url(os.environ["DATABASE_URL"])
    engine = create_engine(url, poolclass=pool.NullPool)
    with engine.connect() as connection:
        context.configure(connection=connection, target_metadata=Base.metadata)
        with context.begin_transaction():
            context.run_migrations()


run_migrations_online()
