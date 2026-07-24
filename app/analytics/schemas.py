"""
Pydantic schemas for analytics response models.
"""

from datetime import datetime

from pydantic import BaseModel


class DailyClickStat(BaseModel):
    """Click count for a single day."""
    date: str  # YYYY-MM-DD format
    clicks: int


class BrowserStat(BaseModel):
    """Click distribution by browser."""
    browser: str
    clicks: int
    percentage: float


class DeviceStat(BaseModel):
    """Click distribution by device type."""
    device_type: str
    clicks: int
    percentage: float


class CountryStat(BaseModel):
    """Click distribution by country."""
    country: str
    clicks: int
    percentage: float


class URLAnalyticsResponse(BaseModel):
    """Full analytics summary for a single URL."""
    short_code: str
    original_url: str
    total_clicks: int
    unique_visitors: int
    last_accessed: datetime | None
    created_at: datetime
    daily_stats: list[DailyClickStat]
    top_browsers: list[BrowserStat]
    top_devices: list[DeviceStat]
    top_countries: list[CountryStat]


class DailyStatsResponse(BaseModel):
    """Daily click breakdown for a URL."""
    short_code: str
    stats: list[DailyClickStat]
    total_clicks: int


class DistributionResponse(BaseModel):
    """Generic distribution response (browsers, devices, countries)."""
    short_code: str
    total_clicks: int
    data: list[BrowserStat] | list[DeviceStat] | list[CountryStat]
