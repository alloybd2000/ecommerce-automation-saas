"""Operational commands.

python -m app.cli allowlist --telegram-id 123456789   # then they log in to the portal
    python -m app.cli allowlist --telegram-id 123456789 --remove
python -m app.cli access-requests                    # IDs asking for access (login page)
python -m app.cli set-webhook --url https://<service>.onrender.com/telegram/webhook
python -m app.cli check-listen-notify
"""

import argparse
import asyncio
import uuid
from datetime import UTC

import httpx
import psycopg

from app import access_requests
from app.config import Settings
from app.db import create_engine, create_sessionmaker
from app.identity import allowlist_telegram_user, remove_from_allowlist
from app.telegram.client import TelegramClient


async def _allowlist(settings: Settings, telegram_id: int, *, remove: bool) -> None:
    engine = create_engine(settings)
    try:
        async with create_sessionmaker(engine)() as session:
            if remove:
                await remove_from_allowlist(session, telegram_id)
            else:
                await allowlist_telegram_user(session, telegram_id)
    finally:
        await engine.dispose()
    if remove:
        print(
            f"Telegram user {telegram_id} is no longer allowlisted: their portal sessions "
            "stop working and the bot ignores them. Their data is kept."
        )
        return
    print(
        f"Telegram user {telegram_id} is allowlisted. Their first portal login creates "
        "their operator account and links them to the bot."
    )


async def _list_access_requests(settings: Settings) -> None:
    engine = create_engine(settings)
    try:
        async with create_sessionmaker(engine)() as session:
            requests = await access_requests.pending(session)
    finally:
        await engine.dispose()
    if not requests:
        print("No access requests.")
        return
    for row in requests:
        requested = row.requested_at.astimezone(UTC)
        print(f"{row.telegram_user_id}  requested {requested:%Y-%m-%d %H:%M} UTC")
    print("Allow one with: python -m app.cli allowlist --telegram-id <id>")


async def _set_webhook(settings: Settings, url: str) -> None:
    async with httpx.AsyncClient(timeout=10) as http:
        telegram = TelegramClient(
            http, api_base=settings.telegram_api_base, token=settings.telegram_bot_token
        )
        await telegram.set_webhook(url, settings.telegram_webhook_secret)
    print(f"Webhook set to {url}.")


WEBHOOK_PATH = "/telegram/webhook"


async def _ngrok_public_url(ngrok_api: str, *, attempts: int = 30) -> str:
    """The tunnel's public HTTPS URL, read from the ngrok agent's local API."""
    async with httpx.AsyncClient(timeout=5) as http:
        for _ in range(attempts):
            try:
                tunnels = (await http.get(f"{ngrok_api}/api/tunnels")).json()["tunnels"]
            except (httpx.HTTPError, ValueError, KeyError):
                tunnels = []
            for tunnel in tunnels:
                if str(tunnel.get("public_url", "")).startswith("https://"):
                    return str(tunnel["public_url"])
            await asyncio.sleep(1)
    raise SystemExit(f"No HTTPS tunnel reported by ngrok at {ngrok_api}.")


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
    allow = commands.add_parser("allowlist", help="Allow a Telegram user to log in.")
    allow.add_argument("--telegram-id", type=int, required=True)
    allow.add_argument("--remove", action="store_true", help="Take the user off the allowlist.")
    commands.add_parser(
        "access-requests", help="List Telegram IDs that asked for access on the login page."
    )
    webhook = commands.add_parser("set-webhook", help="Point the bot's webhook at this service.")
    target = webhook.add_mutually_exclusive_group(required=True)
    target.add_argument("--url", help="Full webhook URL.")
    target.add_argument(
        "--ngrok-api",
        help=f"ngrok agent API (e.g. http://ngrok:4040); its HTTPS URL + {WEBHOOK_PATH} is used.",
    )
    commands.add_parser(
        "check-listen-notify", help="Check whether DATABASE_URL supports LISTEN/NOTIFY."
    )
    args = parser.parse_args()
    settings = Settings()

    if args.command == "allowlist":
        asyncio.run(_allowlist(settings, args.telegram_id, remove=args.remove))
    elif args.command == "access-requests":
        asyncio.run(_list_access_requests(settings))
    elif args.command == "set-webhook":
        url = args.url or asyncio.run(_ngrok_public_url(args.ngrok_api)) + WEBHOOK_PATH
        asyncio.run(_set_webhook(settings, url))
    elif args.command == "check-listen-notify":
        ok = asyncio.run(_check_listen_notify(settings))
        if ok:
            print("LISTEN/NOTIFY works: keep JOBS_LISTEN_NOTIFY=true.")
        else:
            print("LISTEN/NOTIFY did not deliver: set JOBS_LISTEN_NOTIFY=false (polling).")
            raise SystemExit(1)


if __name__ == "__main__":
    main()
