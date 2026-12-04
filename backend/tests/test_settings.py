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
