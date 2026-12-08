"""Settings read from the environment."""

import pytest

from app.config import Settings


def test_optional_numbers_left_empty_in_the_env_file_are_unset(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # As in .env.example: `OWNER_TELEGRAM_ID=` and `TELEGRAM_API_ID=` with nothing after.
    monkeypatch.setenv("OWNER_TELEGRAM_ID", "")
    monkeypatch.setenv("TELEGRAM_API_ID", "")

    settings = Settings(
        database_url="postgresql://app:app@localhost/app",
        telegram_bot_token="1:token",
        telegram_webhook_secret="secret",
    )

    assert settings.owner_telegram_id is None
    assert settings.telegram_api_id is None


def _settings(**overrides: object) -> Settings:
    return Settings.model_validate(
        {
            "database_url": "postgresql://app:app@localhost/app",
            "telegram_bot_token": "1:token",
            "telegram_webhook_secret": "secret",
            **overrides,
        }
    )


def test_more_database_connections_than_the_pooler_allows_are_refused_at_start() -> None:
    # 14 + 0 + 2 + 4 (one LISTEN connection per job queue) = 20, over the pooler's 15.
    with pytest.raises(ValueError, match="20 database connections.*DATABASE_CONNECTION_LIMIT"):
        _settings(database_pool_size=14, database_max_overflow=0, jobs_pool_size=2)


def test_the_same_connections_fit_once_the_pooler_allows_more() -> None:
    settings = _settings(
        database_pool_size=14,
        database_max_overflow=0,
        jobs_pool_size=2,
        database_connection_limit=40,
    )

    assert settings.database_pool_size == 14


def test_without_listen_notify_no_connections_are_counted_for_it() -> None:
    # 10 + 3 + 2 = 15 fits exactly when the workers poll.
    settings = _settings(
        database_pool_size=10, database_max_overflow=3, jobs_pool_size=2, jobs_listen_notify=False
    )

    assert settings.database_max_overflow == 3


def test_a_job_may_not_come_back_for_its_turn_earlier_than_it_would_wait_on_the_spot() -> None:
    with pytest.raises(ValueError, match="TURN_RETURN_EARLY_SECONDS.*less than"):
        _settings(turn_return_early_seconds=3.0, turn_wait_on_the_spot_seconds=3.0)
