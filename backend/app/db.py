import time
from typing import Any

from sqlalchemy import event, exc
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from app.config import Settings


def create_engine(settings: Settings) -> AsyncEngine:
    # prepare_threshold=None keeps psycopg away from server-side prepared statements,
    # which poolers such as Supabase's Supavisor do not support in every mode.
    engine = create_async_engine(
        settings.sqlalchemy_url,
        pool_size=settings.database_pool_size,
        max_overflow=settings.database_max_overflow,
        pool_timeout=settings.database_pool_timeout_seconds,
        pool_recycle=settings.database_pool_recycle_seconds,
        connect_args={"prepare_threshold": None},
    )
    _check_idle_connections(engine, settings.database_ping_after_idle_seconds)
    return engine


def _check_idle_connections(engine: AsyncEngine, idle_seconds: float) -> None:
    """Check that a pooled connection still works before it is used, but only when it has
    lain idle for `idle_seconds`: one that the pooler or the network closed meanwhile is
    then replaced without the caller noticing.

    SQLAlchemy's own check (`pool_pre_ping`) asks before every use, which is a round trip
    to the database per session; a post opens dozens. A connection used a moment ago is
    taken to work. If it does not after all (the database restarted in that moment), that
    one use fails and the connection is replaced."""
    sync_engine = engine.sync_engine

    @event.listens_for(sync_engine, "checkin")
    def _returned(dbapi_connection: Any, record: Any) -> None:
        record.info["idle_since"] = time.monotonic()

    @event.listens_for(sync_engine, "checkout")
    def _taken(dbapi_connection: Any, record: Any, proxy: Any) -> None:
        idle_since = record.info.get("idle_since")
        if idle_since is None or time.monotonic() - idle_since < idle_seconds:
            return
        try:
            alive = sync_engine.dialect.do_ping(dbapi_connection)
        except Exception:
            alive = False
        if not alive:
            # The pool discards this connection and hands out another.
            raise exc.DisconnectionError("pooled connection no longer works")


def create_sessionmaker(engine: AsyncEngine) -> async_sessionmaker[AsyncSession]:
    return async_sessionmaker(engine, expire_on_commit=False)
