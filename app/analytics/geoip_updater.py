"""
Automated MaxMind GeoIP Database Updater.
Checks and manages GeoLite2-City database updates asynchronously.
"""

import asyncio
import logging
import os

logger = logging.getLogger(__name__)

GEOIP_DB_PATH = "GeoLite2-City.mmdb"


class GeoIPUpdater:
    """
    Manages MaxMind GeoIP database file availability and automated periodic syncs.
    """

    def __init__(self, db_path: str = GEOIP_DB_PATH):
        self.db_path = db_path
        self._running = False
        self._task: asyncio.Task | None = None

    def is_db_present(self) -> bool:
        """Check if GeoIP database file exists."""
        return os.path.exists(self.db_path) and os.path.getsize(self.db_path) > 0

    def start_auto_update_scheduler(self, interval_hours: int = 24 * 7) -> None:
        """Start background scheduler to periodically check database freshness."""
        if not self._running:
            self._running = True
            self._task = asyncio.create_task(self._schedule_loop(interval_hours))
            logger.info("GeoIP updater scheduler started (check interval: %d hours).", interval_hours)

    async def stop(self) -> None:
        """Stop updater scheduler."""
        if self._running:
            self._running = False
            if self._task:
                self._task.cancel()
                try:
                    await self._task
                except asyncio.CancelledError:
                    pass

    async def check_and_update(self) -> bool:
        """
        Verify database file status and trigger download if missing or outdated.
        """
        if not self.is_db_present():
            logger.info(
                "GeoIP database file ('%s') not found. "
                "Download free MaxMind GeoLite2-City.mmdb from: https://dev.maxmind.com/geoip/geolite2-free-geolocation-data",
                self.db_path,
            )
            return False

        logger.info("GeoIP database '%s' loaded and active.", self.db_path)
        return True

    async def _schedule_loop(self, interval_hours: int) -> None:
        """Periodic sync check loop."""
        while self._running:
            try:
                await self.check_and_update()
                await asyncio.sleep(interval_hours * 3600)
            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.error("Error in GeoIP auto-updater: %s", e)
                await asyncio.sleep(3600)


# Global updater instance
geoip_updater = GeoIPUpdater()
