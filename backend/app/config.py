from pydantic_settings import BaseSettings, SettingsConfigDict


class DatabaseSettings(BaseSettings):
    """Just the database connection, for tools (migrations) that need nothing else."""

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str


class Settings(DatabaseSettings):
    telegram_bot_token: str
    telegram_webhook_secret: str
    telegram_api_base: str = "https://api.telegram.org"
    # The bot's @username (without @), shown by the portal's Telegram Login Widget.
    telegram_bot_username: str = ""

    # Run the Procrastinate worker inside the web process. Tests turn this off and
    # drive the worker themselves.
    jobs_run_worker: bool = True
    # LISTEN/NOTIFY needs a session-mode connection. When it is unavailable (e.g. the
    # Supabase transaction pooler), set this to false and the worker polls instead.
    jobs_listen_notify: bool = True
    jobs_polling_interval_seconds: float = 5.0
    # First backoff before retrying a transient failure; doubles on each retry.
    jobs_retry_base_delay_seconds: float = 2.0

    # A Telegram update ID seen again within this window is a redelivery; after it, the
    # ID may have been reused by Telegram for a new update.
    telegram_update_dedup_window_seconds: float = 24 * 60 * 60

    # Login Widget data older than this is refused (limits replay of captured logins).
    telegram_login_max_age_seconds: float = 60 * 60
    # Portal sessions last this long (they survive browser restarts).
    portal_session_days: int = 30

    # A delivery still being sent after this long was interrupted (its process died): no
    # send takes longer, as Bot API calls time out after 10 s. Until then, another
    # process (the old one, during a deploy) may still be making it.
    publishing_send_timeout_seconds: float = 60.0

    # Shared secret the external cron sends to POST /tick (ADR-0002). Empty refuses all.
    tick_secret: str = ""

    log_level: str = "INFO"

    @property
    def libpq_url(self) -> str:
        """URL for libpq/psycopg (Procrastinate)."""
        return libpq_url(self.database_url)

    @property
    def sqlalchemy_url(self) -> str:
        return sqlalchemy_url(self.database_url)


def libpq_url(database_url: str) -> str:
    scheme, rest = database_url.split("://", 1)
    if scheme.startswith("postgres"):
        return "postgresql://" + rest
    raise ValueError(f"Unsupported database URL scheme: {scheme}")


def sqlalchemy_url(database_url: str) -> str:
    return "postgresql+psycopg://" + libpq_url(database_url).split("://", 1)[1]
