from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str
    telegram_bot_token: str
    telegram_webhook_secret: str
    telegram_api_base: str = "https://api.telegram.org"

    # Run the Procrastinate worker inside the web process. Tests turn this off and
    # drive the worker themselves.
    jobs_run_worker: bool = True
    # LISTEN/NOTIFY needs a session-mode connection. When it is unavailable (e.g. the
    # Supabase transaction pooler), set this to false and the worker polls instead.
    jobs_listen_notify: bool = True
    jobs_polling_interval_seconds: float = 5.0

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
