"""
Tests for the URL management module.
"""

import pytest
from httpx import AsyncClient


@pytest.mark.asyncio
async def test_create_url_authenticated(client: AsyncClient, test_user):
    """Test creating a shortened URL as an authenticated user."""
    _, token = test_user
    response = await client.post(
        "/api/urls",
        json={"original_url": "https://www.example.com/very/long/path"},
        headers={"Authorization": f"Bearer {token}"},
    )
    assert response.status_code == 201
    data = response.json()
    assert data["original_url"] == "https://www.example.com/very/long/path"
    assert data["short_code"]
    assert data["short_url"]
    assert data["is_active"] is True
    assert data["click_count"] == 0


@pytest.mark.asyncio
async def test_create_url_anonymous(client: AsyncClient):
    """Test creating a shortened URL without authentication."""
    response = await client.post(
        "/api/urls",
        json={"original_url": "https://www.google.com"},
    )
    assert response.status_code == 201
    data = response.json()
    assert data["original_url"] == "https://www.google.com/"
    assert data["short_code"]


@pytest.mark.asyncio
async def test_create_url_custom_alias(client: AsyncClient, test_user):
    """Test creating a URL with a custom alias."""
    _, token = test_user
    response = await client.post(
        "/api/urls",
        json={
            "original_url": "https://www.example.com",
            "custom_alias": "my-link",
        },
        headers={"Authorization": f"Bearer {token}"},
    )
    assert response.status_code == 201
    data = response.json()
    assert data["short_code"] == "my-link"
    assert data["custom_alias"] == "my-link"


@pytest.mark.asyncio
async def test_create_url_duplicate_alias(client: AsyncClient, test_user):
    """Test that duplicate custom alias is rejected."""
    _, token = test_user
    headers = {"Authorization": f"Bearer {token}"}

    await client.post(
        "/api/urls",
        json={
            "original_url": "https://www.example.com",
            "custom_alias": "taken",
        },
        headers=headers,
    )

    response = await client.post(
        "/api/urls",
        json={
            "original_url": "https://www.other.com",
            "custom_alias": "taken",
        },
        headers=headers,
    )
    assert response.status_code == 409


@pytest.mark.asyncio
async def test_create_url_duplicate_detection(client: AsyncClient, test_user):
    """Test that the same user + same URL returns existing URL."""
    _, token = test_user
    headers = {"Authorization": f"Bearer {token}"}

    resp1 = await client.post(
        "/api/urls",
        json={"original_url": "https://www.example.com/same"},
        headers=headers,
    )
    resp2 = await client.post(
        "/api/urls",
        json={"original_url": "https://www.example.com/same"},
        headers=headers,
    )
    assert resp1.json()["short_code"] == resp2.json()["short_code"]


@pytest.mark.asyncio
async def test_create_url_invalid_url(client: AsyncClient, test_user):
    """Test that invalid URL format is rejected."""
    _, token = test_user
    response = await client.post(
        "/api/urls",
        json={"original_url": "not-a-valid-url"},
        headers={"Authorization": f"Bearer {token}"},
    )
    assert response.status_code == 422


@pytest.mark.asyncio
async def test_list_urls(client: AsyncClient, test_user):
    """Test listing user's URLs."""
    _, token = test_user
    headers = {"Authorization": f"Bearer {token}"}

    # Create some URLs
    for i in range(3):
        await client.post(
            "/api/urls",
            json={"original_url": f"https://www.example{i}.com"},
            headers=headers,
        )

    response = await client.get("/api/urls", headers=headers)
    assert response.status_code == 200
    data = response.json()
    assert data["total"] == 3
    assert len(data["urls"]) == 3
    assert data["page"] == 1


@pytest.mark.asyncio
async def test_get_url_details(client: AsyncClient, test_user):
    """Test getting URL details by short code."""
    _, token = test_user
    headers = {"Authorization": f"Bearer {token}"}

    create_resp = await client.post(
        "/api/urls",
        json={"original_url": "https://www.detail.com"},
        headers=headers,
    )
    short_code = create_resp.json()["short_code"]

    response = await client.get(f"/api/urls/{short_code}", headers=headers)
    assert response.status_code == 200
    assert response.json()["short_code"] == short_code


@pytest.mark.asyncio
async def test_update_url(client: AsyncClient, test_user):
    """Test updating a URL's destination."""
    _, token = test_user
    headers = {"Authorization": f"Bearer {token}"}

    create_resp = await client.post(
        "/api/urls",
        json={"original_url": "https://www.old.com"},
        headers=headers,
    )
    short_code = create_resp.json()["short_code"]

    response = await client.put(
        f"/api/urls/{short_code}",
        json={"original_url": "https://www.new.com"},
        headers=headers,
    )
    assert response.status_code == 200
    assert response.json()["original_url"] == "https://www.new.com/"


@pytest.mark.asyncio
async def test_delete_url(client: AsyncClient, test_user):
    """Test soft-deleting a URL."""
    _, token = test_user
    headers = {"Authorization": f"Bearer {token}"}

    create_resp = await client.post(
        "/api/urls",
        json={"original_url": "https://www.delete-me.com"},
        headers=headers,
    )
    short_code = create_resp.json()["short_code"]

    response = await client.delete(f"/api/urls/{short_code}", headers=headers)
    assert response.status_code == 204


@pytest.mark.asyncio
async def test_redirect(client: AsyncClient, test_user):
    """Test that short code redirects to original URL."""
    _, token = test_user
    create_resp = await client.post(
        "/api/urls",
        json={"original_url": "https://www.redirect-target.com"},
        headers={"Authorization": f"Bearer {token}"},
    )
    short_code = create_resp.json()["short_code"]

    response = await client.get(
        f"/{short_code}",
        follow_redirects=False,
    )
    assert response.status_code == 307
    assert "redirect-target.com" in response.headers.get("location", "")


@pytest.mark.asyncio
async def test_redirect_not_found(client: AsyncClient):
    """Test redirect with non-existent short code returns 404."""
    response = await client.get(
        "/nonexistent",
        follow_redirects=False,
    )
    assert response.status_code == 404


@pytest.mark.asyncio
async def test_access_denied_other_user_url(client: AsyncClient, test_user):
    """Test that a user cannot access another user's URL details."""
    _, token = test_user
    create_resp = await client.post(
        "/api/urls",
        json={"original_url": "https://www.private.com"},
        headers={"Authorization": f"Bearer {token}"},
    )
    short_code = create_resp.json()["short_code"]

    # Register another user
    await client.post(
        "/auth/register",
        json={
            "email": "other@example.com",
            "username": "otheruser",
            "password": "otherpassword123",
        },
    )
    login_resp = await client.post(
        "/auth/login",
        json={"email": "other@example.com", "password": "otherpassword123"},
    )
    other_token = login_resp.json()["access_token"]

    response = await client.get(
        f"/api/urls/{short_code}",
        headers={"Authorization": f"Bearer {other_token}"},
    )
    assert response.status_code == 403
