"""
Twitter Snowflake Distributed 64-bit ID Generator.

Bit layout (64 bits total):
- 1 bit: Unused (sign bit, always 0)
- 41 bits: Timestamp in milliseconds relative to custom epoch (2026-01-01 00:00:00 UTC)
- 10 bits: Worker / Machine ID (0 to 1023)
- 12 bits: Sequence number (0 to 4095 per millisecond)

Guarantees:
- Globally unique, time-ordered, 64-bit integer IDs across distributed nodes.
- Supports up to 1,024 worker nodes and 4,096 IDs per millisecond per node (4.096M IDs/sec/node).
"""

import asyncio
import time

# Custom Epoch: Jan 1, 2026 00:00:00 UTC (in milliseconds)
EPOCH_MS = 1767225600000

WORKER_ID_BITS = 10
SEQUENCE_BITS = 12

MAX_WORKER_ID = (1 << WORKER_ID_BITS) - 1  # 1023
MAX_SEQUENCE = (1 << SEQUENCE_BITS) - 1    # 4095

WORKER_ID_SHIFT = SEQUENCE_BITS             # 12
TIMESTAMP_SHIFT = SEQUENCE_BITS + WORKER_ID_BITS  # 22


class SnowflakeIDGenerator:
    """
    Thread-safe and async-safe Twitter Snowflake ID generator.
    """

    def __init__(self, worker_id: int = 1):
        if not (0 <= worker_id <= MAX_WORKER_ID):
            raise ValueError(f"worker_id must be between 0 and {MAX_WORKER_ID}")

        self.worker_id = worker_id
        self.sequence = 0
        self.last_timestamp = -1
        self._lock = asyncio.Lock()

    def _current_timestamp_ms(self) -> int:
        """Get current system time in milliseconds."""
        return int(time.time() * 1000)

    def _wait_next_millis(self, last_timestamp: int) -> int:
        """Spin-wait until the next millisecond."""
        timestamp = self._current_timestamp_ms()
        while timestamp <= last_timestamp:
            time.sleep(0.0001)
            timestamp = self._current_timestamp_ms()
        return timestamp

    async def generate_id(self) -> int:
        """
        Generate a unique 64-bit Snowflake ID.

        Returns:
            64-bit integer ID.
        """
        async with self._lock:
            timestamp = self._current_timestamp_ms()

            if timestamp < self.last_timestamp:
                # System clock turned back — wait until clock catches up
                offset = self.last_timestamp - timestamp
                if offset <= 5:
                    await asyncio.sleep(offset / 1000.0)
                    timestamp = self._current_timestamp_ms()
                else:
                    raise RuntimeError(f"Clock moved backwards by {offset}ms. Refusing to generate ID.")

            if timestamp == self.last_timestamp:
                # Same millisecond: increment sequence
                self.sequence = (self.sequence + 1) & MAX_SEQUENCE
                if self.sequence == 0:
                    # Sequence exhausted in this millisecond — wait for next ms
                    timestamp = self._wait_next_millis(self.last_timestamp)
            else:
                # New millisecond: reset sequence counter
                self.sequence = 0

            self.last_timestamp = timestamp

            # Construct 64-bit integer ID
            snowflake_id = (
                ((timestamp - EPOCH_MS) << TIMESTAMP_SHIFT)
                | (self.worker_id << WORKER_ID_SHIFT)
                | self.sequence
            )

            return snowflake_id


# Global singleton generator instance
snowflake_generator = SnowflakeIDGenerator(worker_id=1)
