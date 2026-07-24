"""
Tests for the admin module.
"""

import pytest
from httpx import AsyncClient


@pytest.mark.asyncio
async def test_admin_dashboard(client: AsyncClient, admin_user):
    """Test admin dashboard returns system stats."""
    _, token = admin_user
    response = await client.get(
        "/api/admin/dashboard",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert response.status_code == 200
    data = response.json()
    assert "total_users" in data
    assert "total_urls" in data
    assert "total_clicks" in data
    assert "active_urls" in data
    assert "blocked_urls" in data
    assert "recent_urls_24h" in data
    assert "recent_clicks_24h" in data


@pytest.mark.asyncio
async def test_admin_dashboard_non_admin(client: AsyncClient, test_user):
    """Test that non-admin users cannot access the dashboard."""
    _, token = test_user
    response = await client.get(
        "/api/admin/dashboard",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert response.status_code == 403


@pytest.mark.asyncio
async def test_admin_dashboard_unauthenticated(client: AsyncClient):
    """Test that unauthenticated users cannot access the dashboard."""
    response = await client.get("/api/admin/dashboard")
    assert response.status_code == 401


@pytest.mark.asyncio
async def test_admin_list_users(client: AsyncClient, admin_user):
    """Test admin listing all users."""
    _, token = admin_user
    response = await client.get(
        "/api/admin/users",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert response.status_code == 200
    data = response.json()
    assert "users" in data
    assert "total" in data
    assert data["total"] >= 1  # At least the admin user


@pytest.mark.asyncio
async def test_admin_toggle_user(client: AsyncClient, admin_user, test_user):
    """Test toggling a user's active status."""
    _, admin_token = admin_user
    user, _ = test_user

    response = await client.put(
        f"/api/admin/users/{user.id}/toggle",
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert response.status_code == 200
    data = response.json()
    assert data["is_active"] is False  # Was True, now toggled to False

    # Toggle back
    response = await client.put(
        f"/api/admin/users/{user.id}/toggle",
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert response.status_code == 200
    assert response.json()["is_active"] is True


@pytest.mark.asyncio
async def test_admin_list_urls(client: AsyncClient, admin_user, test_user):
    """Test admin listing all URLs."""
    _, admin_token = admin_user
    _, user_token = test_user

    # Create some URLs as regular user
    for i in range(3):
        await client.post(
            "/api/urls",
            json={"original_url": f"https://www.admin-list-{i}.com"},
            headers={"Authorization": f"Bearer {user_token}"},
        )

    response = await client.get(
        "/api/admin/urls",
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert response.status_code == 200
    data = response.json()
    assert data["total"] >= 3


@pytest.mark.asyncio
async def test_admin_block_url(client: AsyncClient, admin_user, test_user):
    """Test blocking and unblocking a URL."""
    _, admin_token = admin_user
    _, user_token = test_user

    # Create a URL
    create_resp = await client.post(
        "/api/urls",
        json={"original_url": "https://www.block-me.com"},
        headers={"Authorization": f"Bearer {user_token}"},
    )
    short_code = create_resp.json()["short_code"]

    # Block
    response = await client.put(
        f"/api/admin/urls/{short_code}/block",
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert response.status_code == 200
    assert response.json()["is_blocked"] is True

    # Blocked URL should not redirect
    redirect_resp = await client.get(
        f"/{short_code}",
        follow_redirects=False,
    )
    assert redirect_resp.status_code == 404

    # Unblock
    response = await client.put(
        f"/api/admin/urls/{short_code}/block",
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert response.status_code == 200
    assert response.json()["is_blocked"] is False


@pytest.mark.asyncio
async def test_admin_filter_urls(client: AsyncClient, admin_user, test_user):
    """Test filtering URLs by status."""
    _, admin_token = admin_user
    _, user_token = test_user

    await client.post(
        "/api/urls",
        json={"original_url": "https://www.filter-test.com"},
        headers={"Authorization": f"Bearer {user_token}"},
    )

    response = await client.get(
        "/api/admin/urls?is_active=true",
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert response.status_code == 200
    for url in response.json()["urls"]:
        assert url["is_active"] is True
