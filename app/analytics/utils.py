"""
Utilities for parsing user-agent strings and performing GeoIP lookups.
"""

import logging

logger = logging.getLogger(__name__)

# ── User-Agent Parsing ───────────────────────────────────────────


def parse_user_agent(user_agent_str: str | None) -> dict:
    """
    Parse a user-agent string into structured browser, device, and OS info.

    Returns:
        Dict with keys: browser, device_type, os.
        All values default to "Unknown" if parsing fails.
    """
    result = {
        "browser": "Unknown",
        "device_type": "Unknown",
        "os": "Unknown",
    }

    if not user_agent_str:
        return result

    try:
        from user_agents import parse

        ua = parse(user_agent_str)

        # Browser
        browser_family = ua.browser.family or "Unknown"
        browser_version = ua.browser.version_string
        result["browser"] = f"{browser_family} {browser_version}".strip()

        # Device type
        if ua.is_bot:
            result["device_type"] = "bot"
        elif ua.is_mobile:
            result["device_type"] = "mobile"
        elif ua.is_tablet:
            result["device_type"] = "tablet"
        elif ua.is_pc:
            result["device_type"] = "desktop"
        else:
            result["device_type"] = "other"

        # OS
        os_family = ua.os.family or "Unknown"
        os_version = ua.os.version_string
        result["os"] = f"{os_family} {os_version}".strip()

    except ImportError:
        logger.warning("user-agents library not installed. User-agent parsing disabled.")
    except Exception as e:
        logger.error(f"Error parsing user-agent: {e}")

    return result


# ── GeoIP Lookup ─────────────────────────────────────────────────

# Cache the GeoIP reader to avoid re-opening the database file on every request
_geoip_reader = None
_geoip_available = None


def _get_geoip_reader():
    """Lazily initialize the GeoIP database reader."""
    global _geoip_reader, _geoip_available

    if _geoip_available is False:
        return None

    if _geoip_reader is not None:
        return _geoip_reader

    try:
        import geoip2.database
        from app.core.config import settings

        _geoip_reader = geoip2.database.Reader(settings.GEOIP_DB_PATH)
        _geoip_available = True
        return _geoip_reader

    except FileNotFoundError:
        logger.warning(
            "GeoLite2 database not found. GeoIP lookups disabled. "
            "Download from: https://dev.maxmind.com/geoip/geolite2-free-geolocation-data"
        )
        _geoip_available = False
        return None
    except ImportError:
        logger.warning("geoip2 library not installed. GeoIP lookups disabled.")
        _geoip_available = False
        return None
    except Exception as e:
        logger.error(f"Error initializing GeoIP reader: {e}")
        _geoip_available = False
        return None


def get_geo_info(ip_address: str | None) -> dict:
    """
    Look up geographic information for an IP address.

    Returns:
        Dict with keys: country, city.
        Values default to None if lookup fails.
    """
    result = {"country": None, "city": None}

    if not ip_address or ip_address in ("127.0.0.1", "::1", "localhost"):
        return result

    reader = _get_geoip_reader()
    if reader is None:
        return result

    try:
        response = reader.city(ip_address)
        result["country"] = response.country.name
        result["city"] = response.city.name
    except Exception:
        # GeoIP lookups can fail for private/invalid IPs — fail silently
        pass

    return result
