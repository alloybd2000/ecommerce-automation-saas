"""Operational commands.

python -m app.cli add-operator --telegram-id 123456789 --name "Operator"
python -m app.cli set-webhook --url https://<service>.onrender.com/telegram/webhook
python -m app.cli check-listen-notify
"""

import argparse
import asyncio
import uuid

import httpx
import psycopg

from app.config import Settings
from app.db import create_engine, create_sessionmaker
from app.identity import add_operator
from app.telegram.client import TelegramClient


async def _add_operator(settings: Settings, telegram_id: int, name: str) -> None:
    engine = create_engine(settings)
    try:
        async with create_sessionmaker(engine)() as session:
            user_id = await add_operator(session, telegram_user_id=telegram_id, display_name=name)
    finally:
        await engine.dispose()
    print(f"Operator {user_id} allowlisted for Telegram user {telegram_id}.")


async def _set_webhook(settings: Settings, url: str) -> None:
    async with httpx.AsyncClient(timeout=10) as http:
        telegram = TelegramClient(
            http, api_base=settings.telegram_api_base, token=settings.telegram_bot_token
        )
        await telegram.set_webhook(url, settings.telegram_webhook_secret)
    print(f"Webhook set to {url}.")


async def _check_listen_notify(settings: Settings) -> bool:
    """Round-trips a NOTIFY through the configured database connection."""
    channel = f"listen_check_{uuid.uuid4().hex[:8]}"
    async with await psycopg.AsyncConnection.connect(
        settings.libpq_url, autocommit=True, prepare_threshold=None
    ) as listener:
        await listener.execute(f"LISTEN {channel}")
        async with await psycopg.AsyncConnection.connect(
            settings.libpq_url, autocommit=True, prepare_threshold=None
        ) as sender:
            await sender.execute(f"NOTIFY {channel}, 'ping'")
        try:
            async with asyncio.timeout(5):
                async for notification in listener.notifies():
                    if notification.payload == "ping":
                        return True
        except TimeoutError:
            pass
    return False


def main() -> None:
    parser = argparse.ArgumentParser(prog="python -m app.cli")
    commands = parser.add_subparsers(dest="command", required=True)
    add = commands.add_parser("add-operator", help="Allowlist a Telegram user as an operator.")
    add.add_argument("--telegram-id", type=int, required=True)
    add.add_argument("--name", required=True)
    webhook = commands.add_parser("set-webhook", help="Point the bot's webhook at this service.")
    webhook.add_argument("--url", required=True)
    commands.add_parser(
        "check-listen-notify", help="Check whether DATABASE_URL supports LISTEN/NOTIFY."
    )
    args = parser.parse_args()
    settings = Settings()

    if args.command == "add-operator":
        asyncio.run(_add_operator(settings, args.telegram_id, args.name))
    elif args.command == "set-webhook":
        asyncio.run(_set_webhook(settings, args.url))
    elif args.command == "check-listen-notify":
        ok = asyncio.run(_check_listen_notify(settings))
        if ok:
            print("LISTEN/NOTIFY works: keep JOBS_LISTEN_NOTIFY=true.")
        else:
            print("LISTEN/NOTIFY did not deliver: set JOBS_LISTEN_NOTIFY=false (polling).")
            raise SystemExit(1)


if __name__ == "__main__":
    main()
