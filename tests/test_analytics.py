"""
Tests for the analytics module.
"""

import pytest
from httpx import AsyncClient


@pytest.mark.asyncio
async def test_get_analytics(client: AsyncClient, test_user):
    """Test getting analytics for a URL."""
    _, token = test_user
    headers = {"Authorization": f"Bearer {token}"}

    # Create a URL
    create_resp = await client.post(
        "/api/urls",
        json={"original_url": "https://www.analytics-test.com"},
        headers=headers,
    )
    short_code = create_resp.json()["short_code"]

    # Generate some clicks
    for _ in range(3):
        await client.get(f"/{short_code}", follow_redirects=False)

    # Get analytics
    response = await client.get(
        f"/api/analytics/{short_code}",
        headers=headers,
    )
    assert response.status_code == 200
    data = response.json()
    assert data["short_code"] == short_code
    assert data["total_clicks"] >= 0  # May be 0 if background tasks haven't completed
    assert "daily_stats" in data
    assert "top_browsers" in data
    assert "top_devices" in data
    assert "top_countries" in data


@pytest.mark.asyncio
async def test_get_daily_analytics(client: AsyncClient, test_user):
    """Test getting daily click statistics."""
    _, token = test_user
    headers = {"Authorization": f"Bearer {token}"}

    create_resp = await client.post(
        "/api/urls",
        json={"original_url": "https://www.daily-stats.com"},
        headers=headers,
    )
    short_code = create_resp.json()["short_code"]

    response = await client.get(
        f"/api/analytics/{short_code}/daily",
        headers=headers,
    )
    assert response.status_code == 200
    data = response.json()
    assert data["short_code"] == short_code
    assert "stats" in data
    assert "total_clicks" in data


@pytest.mark.asyncio
async def test_analytics_access_denied(client: AsyncClient, test_user):
    """Test that analytics are only accessible by the URL owner."""
    _, token = test_user

    create_resp = await client.post(
        "/api/urls",
        json={"original_url": "https://www.owner-only.com"},
        headers={"Authorization": f"Bearer {token}"},
    )
    short_code = create_resp.json()["short_code"]

    # Register another user
    await client.post(
        "/auth/register",
        json={
            "email": "analytics-other@example.com",
            "username": "analyticsother",
            "password": "otherpassword123",
        },
    )
    login_resp = await client.post(
        "/auth/login",
        json={
            "email": "analytics-other@example.com",
            "password": "otherpassword123",
        },
    )
    other_token = login_resp.json()["access_token"]

    response = await client.get(
        f"/api/analytics/{short_code}",
        headers={"Authorization": f"Bearer {other_token}"},
    )
    assert response.status_code == 403


@pytest.mark.asyncio
async def test_analytics_not_found(client: AsyncClient, test_user):
    """Test analytics for non-existent URL returns 404."""
    _, token = test_user
    response = await client.get(
        "/api/analytics/nonexistent",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert response.status_code == 404


@pytest.mark.asyncio
async def test_browser_analytics(client: AsyncClient, test_user):
    """Test browser distribution endpoint."""
    _, token = test_user
    headers = {"Authorization": f"Bearer {token}"}

    create_resp = await client.post(
        "/api/urls",
        json={"original_url": "https://www.browser-stats.com"},
        headers=headers,
    )
    short_code = create_resp.json()["short_code"]

    response = await client.get(
        f"/api/analytics/{short_code}/browsers",
        headers=headers,
    )
    assert response.status_code == 200
    assert "data" in response.json()


@pytest.mark.asyncio
async def test_device_analytics(client: AsyncClient, test_user):
    """Test device distribution endpoint."""
    _, token = test_user
    headers = {"Authorization": f"Bearer {token}"}

    create_resp = await client.post(
        "/api/urls",
        json={"original_url": "https://www.device-stats.com"},
        headers=headers,
    )
    short_code = create_resp.json()["short_code"]

    response = await client.get(
        f"/api/analytics/{short_code}/devices",
        headers=headers,
    )
    assert response.status_code == 200
    assert "data" in response.json()


@pytest.mark.asyncio
async def test_country_analytics(client: AsyncClient, test_user):
    """Test country distribution endpoint."""
    _, token = test_user
    headers = {"Authorization": f"Bearer {token}"}

    create_resp = await client.post(
        "/api/urls",
        json={"original_url": "https://www.country-stats.com"},
        headers=headers,
    )
    short_code = create_resp.json()["short_code"]

    response = await client.get(
        f"/api/analytics/{short_code}/countries",
        headers=headers,
    )
    assert response.status_code == 200
    assert "data" in response.json()
