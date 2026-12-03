"""Converting a draft's merchant links into the operator's affiliate links: from the
operator's cache when the product was converted recently, otherwise with the merchant's
link generator through the operator's merchant connection."""

import asyncio
import logging
import random
import time
import uuid
from collections import defaultdict
from collections.abc import AsyncIterator, Sequence
from contextlib import asynccontextmanager
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from sqlalchemy import select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app import connections
from app.drafts import DraftStatus
from app.jobs import Jobs
from app.links.merchants import (
    ConnectionExpired,
    Credentials,
    GenerationFailed,
    MerchantAdapter,
    Product,
)
from app.links.pipeline import LinkStatus
from app.log import log_context
from app.models import AffiliateLinkCache, Draft, LinkResultRow
from app.vault import Vault, VaultError, VaultLocked

logger = logging.getLogger(__name__)

# Why a link failed, as the review summary shows it.
CONNECTION_EXPIRED = "connection expired"
UNEXPECTED_ERROR = "something went wrong. Please try again."


def _not_connected(adapter: MerchantAdapter) -> str:
    return f"{adapter.name} isn't connected. Paste your cookies in the portal."


def _unreadable(adapter: MerchantAdapter) -> str:
    return f"Your {adapter.name} connection can't be read. Paste your cookies in the portal again."


def _not_enabled(merchant: str) -> str:
    return f"{merchant} links aren't converted any more."


class MerchantPacer:
    """Spaces each operator's calls to a merchant by a random gap, so that they look like
    a person working and not a flood. One per process: every draft's calls share it."""

    def __init__(self, min_gap_seconds: float, max_gap_seconds: float) -> None:
        self._gap = (min_gap_seconds, max_gap_seconds)
        self._last: dict[tuple[uuid.UUID, str], float] = {}
        self._locks: defaultdict[tuple[uuid.UUID, str], asyncio.Lock] = defaultdict(asyncio.Lock)

    @asynccontextmanager
    async def turn(self, user_id: uuid.UUID, merchant: str) -> AsyncIterator[None]:
        """Wait until the operator may call the merchant again, then make the call."""
        key = (user_id, merchant)
        async with self._locks[key]:
            if (last := self._last.get(key)) is not None:
                wait = last + random.uniform(*self._gap) - time.monotonic()
                if wait > 0:
                    await asyncio.sleep(wait)
            try:
                yield
            finally:
                self._last[key] = time.monotonic()


@dataclass(frozen=True)
class _Link:
    id: uuid.UUID
    merchant: str
    product: Product


@dataclass(frozen=True)
class Converter:
    sessionmaker: async_sessionmaker[AsyncSession]
    vault: Vault
    pacer: MerchantPacer
    cache_lifetime: timedelta
    # Where the alert of a connection found expired is queued.
    jobs: Jobs

    async def convert(self, draft_id: uuid.UUID, adapters: Sequence[MerchantAdapter]) -> None:
        """Convert the draft's links waiting to be converted. Each result is recorded as
        it comes, so a re-run picks up where this one stopped. No transaction stays open
        during calls to merchants."""
        async with self.sessionmaker() as db:
            draft = await db.get(Draft, draft_id)
            if draft is None or draft.status != DraftStatus.CONVERTING:
                return
            user_id = draft.user_id
            rows = await db.scalars(
                select(LinkResultRow)
                .where(
                    LinkResultRow.draft_id == draft_id,
                    LinkResultRow.status == LinkStatus.PENDING,
                )
                .order_by(LinkResultRow.position)
            )
            pending = [
                _Link(
                    row.id, row.merchant or "", Product(row.product_key or "", row.clean_url or "")
                )
                for row in rows
            ]
        by_merchant: dict[str, list[_Link]] = defaultdict(list)
        for link in pending:
            by_merchant[link.merchant].append(link)
        for merchant, links in by_merchant.items():
            adapter = next((a for a in adapters if a.id == merchant), None)
            with log_context(merchant=merchant):
                if adapter is None:
                    for link in links:
                        await self.fail(link, _not_enabled(merchant))
                    continue
                await _MerchantRun(self, user_id, adapter).convert(links)

    async def fail(self, link: _Link, reason: str) -> None:
        await self.record(link, LinkStatus.FAILED, error=reason)

    async def record(
        self,
        link: _Link,
        status: LinkStatus,
        *,
        affiliate_url: str | None = None,
        error: str | None = None,
        cache_for: uuid.UUID | None = None,
    ) -> None:
        """Record a link's result; with `cache_for`, also keep its affiliate link in that
        operator's cache."""
        async with self.sessionmaker() as db:
            if cache_for is not None and affiliate_url is not None:
                fresh = {
                    "affiliate_url": affiliate_url,
                    "expires_at": datetime.now(UTC) + self.cache_lifetime,
                }
                await db.execute(
                    insert(AffiliateLinkCache)
                    .values(
                        id=uuid.uuid4(), user_id=cache_for, product_key=link.product.key, **fresh
                    )
                    .on_conflict_do_update(
                        index_elements=[AffiliateLinkCache.user_id, AffiliateLinkCache.product_key],
                        set_=fresh,
                    )
                )
            await db.execute(
                update(LinkResultRow)
                .where(LinkResultRow.id == link.id)
                .values(status=status, affiliate_url=affiliate_url, error=error)
            )
            await db.commit()

    async def cached(self, user_id: uuid.UUID, product_key: str) -> str | None:
        async with self.sessionmaker() as db:
            return await db.scalar(
                select(AffiliateLinkCache.affiliate_url).where(
                    AffiliateLinkCache.user_id == user_id,
                    AffiliateLinkCache.product_key == product_key,
                    AffiliateLinkCache.expires_at > datetime.now(UTC),
                )
            )


class _MerchantRun:
    """One draft's links of one merchant, converted in reading order."""

    def __init__(self, converter: Converter, user_id: uuid.UUID, adapter: MerchantAdapter) -> None:
        self.converter = converter
        self.user_id = user_id
        self.adapter = adapter
        # The operator's credentials, opened at the first link the cache cannot answer.
        self._credentials: tuple[Credentials, datetime] | None = None
        # Why no further link can be made (not connected, expired…), once that is known.
        self._stopped: str | None = None
        self._verified = False

    async def convert(self, links: list[_Link]) -> None:
        for link in links:
            if (url := await self.converter.cached(self.user_id, link.product.key)) is not None:
                await self.converter.record(link, LinkStatus.CACHED, affiliate_url=url)
                continue
            await self._generate(link)

    async def _generate(self, link: _Link) -> None:
        if self._stopped is None and self._credentials is None:
            await self._open_credentials()
        if self._stopped is not None or self._credentials is None:
            await self.converter.fail(link, self._stopped or UNEXPECTED_ERROR)
            return
        credentials, connected_at = self._credentials
        try:
            async with self.converter.pacer.turn(self.user_id, self.adapter.id):
                asked_at = datetime.now(UTC)
                url = await self.adapter.generate(link.product, credentials)
        except ConnectionExpired as expired:
            # The rest of this merchant's links fail fast: they would be refused too.
            self._stopped = CONNECTION_EXPIRED
            async with self.converter.sessionmaker() as db:
                await connections.record_expired(
                    db,
                    self.converter.jobs,
                    self.user_id,
                    self.adapter.id,
                    connected_at,
                    str(expired),
                )
            logger.info("merchant connection expired during conversion")
            await self.converter.fail(link, CONNECTION_EXPIRED)
            return
        except GenerationFailed as failed:
            await self.converter.fail(link, failed.reason)
            return
        except Exception:
            logger.exception("unexpected error while converting a link")
            await self.converter.fail(link, UNEXPECTED_ERROR)
            return
        await self.converter.record(
            link, LinkStatus.CONVERTED, affiliate_url=url, cache_for=self.user_id
        )
        if not self._verified:
            # Recorded at once, so an expiry found by a later link is what stays.
            self._verified = True
            async with self.converter.sessionmaker() as db:
                await connections.record_verified(
                    db,
                    self.converter.jobs,
                    self.user_id,
                    self.adapter.id,
                    connected_at,
                    asked_at=asked_at,
                )

    async def _open_credentials(self) -> None:
        try:
            async with self.converter.sessionmaker() as db:
                # Known to be expired: Daraz is not asked again until new credentials.
                self._credentials = await connections.credentials(
                    db, self.converter.vault, self.user_id, self.adapter.id, refuse_expired=True
                )
        except connections.NotConnected:
            self._stopped = _not_connected(self.adapter)
        except connections.KnownExpired:
            self._stopped = CONNECTION_EXPIRED
        except (VaultLocked, VaultError):
            logger.exception("merchant connection could not be opened")
            self._stopped = _unreadable(self.adapter)
