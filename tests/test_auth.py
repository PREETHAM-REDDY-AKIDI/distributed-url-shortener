"""
Tests for the authentication module.
"""

import pytest
from httpx import AsyncClient


@pytest.mark.asyncio
async def test_register_user(client: AsyncClient):
    """Test user registration with valid data."""
    response = await client.post(
        "/auth/register",
        json={
            "email": "newuser@example.com",
            "username": "newuser",
            "password": "securepassword123",
        },
    )
    assert response.status_code == 201
    data = response.json()
    assert data["email"] == "newuser@example.com"
    assert data["username"] == "newuser"
    assert data["is_active"] is True
    assert data["is_admin"] is False
    assert "id" in data


@pytest.mark.asyncio
async def test_register_duplicate_email(client: AsyncClient):
    """Test that duplicate email registration is rejected."""
    user_data = {
        "email": "dupe@example.com",
        "username": "user1",
        "password": "securepassword123",
    }
    await client.post("/auth/register", json=user_data)

    user_data["username"] = "user2"
    response = await client.post("/auth/register", json=user_data)
    assert response.status_code == 409


@pytest.mark.asyncio
async def test_register_duplicate_username(client: AsyncClient):
    """Test that duplicate username registration is rejected."""
    await client.post(
        "/auth/register",
        json={
            "email": "user1@example.com",
            "username": "sameuser",
            "password": "securepassword123",
        },
    )
    response = await client.post(
        "/auth/register",
        json={
            "email": "user2@example.com",
            "username": "sameuser",
            "password": "securepassword123",
        },
    )
    assert response.status_code == 409


@pytest.mark.asyncio
async def test_register_invalid_email(client: AsyncClient):
    """Test that invalid email is rejected."""
    response = await client.post(
        "/auth/register",
        json={
            "email": "not-an-email",
            "username": "validuser",
            "password": "securepassword123",
        },
    )
    assert response.status_code == 422


@pytest.mark.asyncio
async def test_register_short_password(client: AsyncClient):
    """Test that password shorter than 8 characters is rejected."""
    response = await client.post(
        "/auth/register",
        json={
            "email": "valid@example.com",
            "username": "validuser",
            "password": "short",
        },
    )
    assert response.status_code == 422


@pytest.mark.asyncio
async def test_login_success(client: AsyncClient):
    """Test successful login returns JWT token."""
    # Register first
    await client.post(
        "/auth/register",
        json={
            "email": "login@example.com",
            "username": "loginuser",
            "password": "securepassword123",
        },
    )

    # Login
    response = await client.post(
        "/auth/login",
        json={
            "email": "login@example.com",
            "password": "securepassword123",
        },
    )
    assert response.status_code == 200
    data = response.json()
    assert "access_token" in data
    assert data["token_type"] == "bearer"
    assert data["expires_in"] > 0


@pytest.mark.asyncio
async def test_login_wrong_password(client: AsyncClient):
    """Test login with wrong password is rejected."""
    await client.post(
        "/auth/register",
        json={
            "email": "wrongpw@example.com",
            "username": "wrongpwuser",
            "password": "securepassword123",
        },
    )

    response = await client.post(
        "/auth/login",
        json={
            "email": "wrongpw@example.com",
            "password": "wrongpassword",
        },
    )
    assert response.status_code == 401


@pytest.mark.asyncio
async def test_login_nonexistent_user(client: AsyncClient):
    """Test login with non-existent email is rejected."""
    response = await client.post(
        "/auth/login",
        json={
            "email": "nobody@example.com",
            "password": "somepassword",
        },
    )
    assert response.status_code == 401


@pytest.mark.asyncio
async def test_get_me(client: AsyncClient, test_user):
    """Test getting current user profile with valid token."""
    user, token = test_user
    response = await client.get(
        "/auth/me",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert response.status_code == 200
    data = response.json()
    assert data["email"] == user.email
    assert data["username"] == user.username


@pytest.mark.asyncio
async def test_get_me_no_token(client: AsyncClient):
    """Test getting profile without token returns 401."""
    response = await client.get("/auth/me")
    assert response.status_code == 401


@pytest.mark.asyncio
async def test_update_me(client: AsyncClient, test_user):
    """Test updating user profile."""
    user, token = test_user
    response = await client.put(
        "/auth/me",
        json={"username": "updateduser"},
        headers={"Authorization": f"Bearer {token}"},
    )
    assert response.status_code == 200
    data = response.json()
    assert data["username"] == "updateduser"
