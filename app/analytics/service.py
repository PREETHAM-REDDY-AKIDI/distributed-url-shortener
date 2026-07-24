"""
Analytics service: aggregation queries for click statistics.
"""

from datetime import datetime, timezone

from sqlalchemy import cast, Date, distinct, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.urls.models import ClickEvent, URL


async def get_url_analytics(
    db: AsyncSession,
    url: URL,
    from_date: datetime | None = None,
    to_date: datetime | None = None,
) -> dict:
    """
    Get comprehensive analytics for a single URL.

    Returns a dict with: total_clicks, unique_visitors, last_accessed,
    daily_stats, top_browsers, top_devices, top_countries.
    """
    base_filter = [ClickEvent.url_id == url.id]
    if from_date:
        base_filter.append(ClickEvent.clicked_at >= from_date)
    if to_date:
        base_filter.append(ClickEvent.clicked_at <= to_date)

    # Total clicks
    total_result = await db.execute(
        select(func.count()).select_from(ClickEvent).where(*base_filter)
    )
    total_clicks = total_result.scalar_one()

    # Unique visitors (distinct IPs)
    unique_result = await db.execute(
        select(func.count(distinct(ClickEvent.ip_address)))
        .select_from(ClickEvent)
        .where(*base_filter)
    )
    unique_visitors = unique_result.scalar_one()

    # Last accessed
    last_result = await db.execute(
        select(func.max(ClickEvent.clicked_at))
        .select_from(ClickEvent)
        .where(ClickEvent.url_id == url.id)
    )
    last_accessed = last_result.scalar_one()

    # Daily stats (last 30 days by default)
    daily_stats = await get_daily_stats(db, url.id, base_filter)

    # Top browsers
    top_browsers = await _get_distribution(db, ClickEvent.browser, base_filter, total_clicks)

    # Top devices
    top_devices = await _get_distribution(db, ClickEvent.device_type, base_filter, total_clicks)

    # Top countries
    top_countries = await _get_distribution(db, ClickEvent.country, base_filter, total_clicks)

    return {
        "short_code": url.short_code,
        "original_url": url.original_url,
        "total_clicks": total_clicks,
        "unique_visitors": unique_visitors,
        "last_accessed": last_accessed,
        "created_at": url.created_at,
        "daily_stats": daily_stats,
        "top_browsers": top_browsers,
        "top_devices": top_devices,
        "top_countries": top_countries,
    }


async def get_daily_stats(
    db: AsyncSession,
    url_id: int,
    filters: list | None = None,
) -> list[dict]:
    """Get daily click counts grouped by date."""
    if filters is None:
        filters = [ClickEvent.url_id == url_id]

    date_col = func.date(ClickEvent.clicked_at)
    result = await db.execute(
        select(
            date_col.label("date"),
            func.count().label("clicks"),
        )
        .where(*filters)
        .group_by(date_col)
        .order_by(date_col.desc())
        .limit(90)  # Last 90 days
    )

    return [
        {"date": str(row.date), "clicks": row.clicks}
        for row in result.all()
    ]


async def get_browser_stats(
    db: AsyncSession,
    url_id: int,
) -> list[dict]:
    """Get click distribution by browser."""
    total = await _get_total_clicks(db, url_id)
    filters = [ClickEvent.url_id == url_id]
    return await _get_distribution(db, ClickEvent.browser, filters, total)


async def get_device_stats(
    db: AsyncSession,
    url_id: int,
) -> list[dict]:
    """Get click distribution by device type."""
    total = await _get_total_clicks(db, url_id)
    filters = [ClickEvent.url_id == url_id]
    return await _get_distribution(db, ClickEvent.device_type, filters, total)


async def get_country_stats(
    db: AsyncSession,
    url_id: int,
) -> list[dict]:
    """Get click distribution by country."""
    total = await _get_total_clicks(db, url_id)
    filters = [ClickEvent.url_id == url_id]
    return await _get_distribution(db, ClickEvent.country, filters, total)


async def _get_total_clicks(db: AsyncSession, url_id: int) -> int:
    """Get total click count for a URL."""
    result = await db.execute(
        select(func.count())
        .select_from(ClickEvent)
        .where(ClickEvent.url_id == url_id)
    )
    return result.scalar_one()


async def _get_distribution(
    db: AsyncSession,
    column,
    filters: list,
    total: int,
    limit: int = 20,
) -> list[dict]:
    """
    Generic distribution query: groups by a column and returns
    counts + percentages.
    """
    result = await db.execute(
        select(
            column.label("name"),
            func.count().label("clicks"),
        )
        .where(*filters)
        .group_by(column)
        .order_by(func.count().desc())
        .limit(limit)
    )

    return [
        {
            "name": row.name or "Unknown",
            "clicks": row.clicks,
            "percentage": round((row.clicks / total * 100), 2) if total > 0 else 0,
        }
        for row in result.all()
    ]
