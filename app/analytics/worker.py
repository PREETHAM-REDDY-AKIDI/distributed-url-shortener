"""
Background Click Batch Worker.

Pops click events from the async queue, buffers up to BATCH_SIZE items
or flushes every BATCH_TIMEOUT seconds, executing bulk SQL inserts.
"""

import asyncio
import logging

from sqlalchemy import insert, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import async_session_factory
from app.core.queue import click_event_queue
from app.urls.models import ClickEvent, URL

logger = logging.getLogger(__name__)

BATCH_SIZE = 50          # Max items per bulk insert
BATCH_TIMEOUT = 1.5      # Flush interval in seconds


class ClickBatchWorker:
    """
    Asynchronous background worker that batches click events
    and performs bulk database writes.
    """

    def __init__(self, batch_size: int = BATCH_SIZE, timeout: float = BATCH_TIMEOUT):
        self.batch_size = batch_size
        self.timeout = timeout
        self._running = False
        self._task: asyncio.Task | None = None

    def start(self) -> None:
        """Start the background worker task."""
        if not self._running:
            self._running = True
            self._task = asyncio.create_task(self._run_loop())
            logger.info("Click batch worker started (batch_size=%d, timeout=%.1fs).", self.batch_size, self.timeout)

    async def stop(self) -> None:
        """Stop the worker and flush remaining items."""
        if self._running:
            self._running = False
            if self._task:
                self._task.cancel()
                try:
                    await self._task
                except asyncio.CancelledError:
                    pass
            # Final flush
            await self._flush_batch_now()
            logger.info("Click batch worker stopped cleanly.")

    async def _run_loop(self) -> None:
        """Main worker loop."""
        batch = []
        last_flush_time = asyncio.get_event_loop().time()

        while self._running:
            try:
                # Wait for next item with timeout
                timeout_remaining = max(0.1, self.timeout - (asyncio.get_event_loop().time() - last_flush_time))
                try:
                    item = await asyncio.wait_for(click_event_queue.get(), timeout=timeout_remaining)
                    batch.append(item)
                    click_event_queue.task_done()
                except asyncio.TimeoutError:
                    pass

                now = asyncio.get_event_loop().time()
                should_flush = len(batch) >= self.batch_size or (batch and (now - last_flush_time) >= self.timeout)

                if should_flush:
                    await self._flush_items(batch)
                    batch = []
                    last_flush_time = now

            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.error("Unexpected error in click batch worker: %s", e)
                await asyncio.sleep(1.0)

        # Flush remaining batch on shutdown
        if batch:
            await self._flush_items(batch)

    async def _flush_items(self, batch: list[dict], session: AsyncSession | None = None) -> None:
        """Execute bulk SQL insert and click count increments for a batch of events."""
        if not batch:
            return

        if session is not None:
            await self._write_batch(session, batch)
        else:
            async with async_session_factory() as db_session:
                await self._write_batch(db_session, batch)
                await db_session.commit()

    async def _write_batch(self, session: AsyncSession, batch: list[dict]) -> None:
        try:
            # 1. Bulk insert ClickEvents
            stmt = insert(ClickEvent).values(batch)
            await session.execute(stmt)

            # 2. Count clicks per url_id in this batch
            url_counts: dict[int, int] = {}
            for item in batch:
                url_id = item.get("url_id")
                if url_id:
                    url_counts[url_id] = url_counts.get(url_id, 0) + 1

            # 3. Increment URL click counters in DB
            for url_id, count in url_counts.items():
                url_obj = await session.get(URL, url_id)
                if url_obj:
                    url_obj.click_count += count

            await session.flush()
            logger.debug("Successfully flushed %d click events (urls updated: %d).", len(batch), len(url_counts))
        except Exception as e:
            await session.rollback()
            logger.error("Failed to bulk write click batch (%d items): %s", len(batch), e)

    async def _flush_batch_now(self, session: AsyncSession | None = None) -> None:
        """Drain the queue and write all pending items immediately."""
        items = []
        while not click_event_queue.empty():
            try:
                items.append(click_event_queue.get_nowait())
                click_event_queue.task_done()
            except asyncio.QueueEmpty:
                break
        if items:
            await self._flush_items(items, session=session)


# Global worker instance
click_batch_worker = ClickBatchWorker()
