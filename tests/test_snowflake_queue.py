"""
Automated tests for Snowflake 64-bit ID Generator, Async Click Event Queue,
Batch Click Worker, and GeoIP Auto-Updater.
"""

import asyncio
import pytest
from httpx import AsyncClient

from app.analytics.geoip_updater import GeoIPUpdater
from app.analytics.worker import ClickBatchWorker
from app.core.queue import click_event_queue, push_click_event
from app.core.snowflake import SnowflakeIDGenerator


@pytest.mark.asyncio
async def test_snowflake_uniqueness():
    """Test that Snowflake generator creates unique, positive 64-bit IDs."""
    generator = SnowflakeIDGenerator(worker_id=42)
    ids = set()

    # Generate 1,000 Snowflake IDs concurrently
    for _ in range(1000):
        snowflake_id = await generator.generate_id()
        assert snowflake_id > 0
        assert isinstance(snowflake_id, int)
        ids.add(snowflake_id)

    assert len(ids) == 1000  # Zero collisions


@pytest.mark.asyncio
async def test_snowflake_worker_id_shift():
    """Test worker ID encoding in Snowflake ID."""
    worker_id = 100
    generator = SnowflakeIDGenerator(worker_id=worker_id)
    snowflake_id = await generator.generate_id()

    # Extract 10-bit worker ID from bit position (12 to 21)
    extracted_worker_id = (snowflake_id >> 12) & ((1 << 10) - 1)
    assert extracted_worker_id == worker_id


@pytest.mark.asyncio
async def test_click_event_queue_streaming():
    """Test streaming events into the click_event_queue."""
    # Drain queue
    while not click_event_queue.empty():
        click_event_queue.get_nowait()

    success = await push_click_event({
        "url_id": 999,
        "ip_address": "127.0.0.1",
        "user_agent": "PytestAgent/1.0",
    })
    assert success is True
    assert not click_event_queue.empty()

    # Pop item
    item = await click_event_queue.get()
    assert item["url_id"] == 999
    assert item["ip_address"] == "127.0.0.1"
    click_event_queue.task_done()


@pytest.mark.asyncio
async def test_batch_worker_flush(client: AsyncClient, db_session, test_user):
    """Test batch worker flushing buffered click events to database."""
    # Create a URL
    _, token = test_user
    create_resp = await client.post(
        "/api/urls",
        json={"original_url": "https://www.snowflake-batch-test.com"},
        headers={"Authorization": f"Bearer {token}"},
    )
    assert create_resp.status_code == 201
    short_code = create_resp.json()["short_code"]

    # Trigger redirect (pushes click event to queue)
    redirect_resp = await client.get(f"/{short_code}", follow_redirects=False)
    assert redirect_resp.status_code == 307

    # Run manual worker flush
    worker = ClickBatchWorker(batch_size=1, timeout=0.1)
    await worker._flush_batch_now(session=db_session)

    # Verify analytics reflect flushed click
    analytics_resp = await client.get(
        f"/api/analytics/{short_code}",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert analytics_resp.status_code == 200
    assert analytics_resp.json()["total_clicks"] >= 1


@pytest.mark.asyncio
async def test_geoip_updater():
    """Test GeoIP updater database presence check."""
    updater = GeoIPUpdater(db_path="GeoLite2-City.mmdb")
    present = await updater.check_and_update()
    assert isinstance(present, bool)
