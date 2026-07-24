"""
Async Event Queue for high-throughput click event streaming.
Decouples HTTP redirects from database writes.
"""

import asyncio
import logging
from typing import Any

logger = logging.getLogger(__name__)

# Global click event queue (unbounded for max throughput)
click_event_queue: asyncio.Queue[dict[str, Any]] = asyncio.Queue(maxsize=100000)


async def push_click_event(event_data: dict[str, Any]) -> bool:
    """
    Push a click event onto the async streaming queue.
    Non-blocking, sub-millisecond execution.

    Returns:
        True if queued successfully, False if queue is full.
    """
    try:
        click_event_queue.put_nowait(event_data)
        return True
    except asyncio.QueueFull:
        logger.error("Click event queue is full! Dropping event to maintain redirect throughput.")
        return False
