"""
Test configuration and shared fixtures.
Uses an in-memory SQLite database for fast, isolated testing.
"""

import asyncio
import uuid
from datetime import datetime, timezone

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from fastapi import HTTPException
from app.core.database import Base, get_db
from app.core.redis import get_redis
from app.core.security import create_access_token, hash_password
from app.main import create_app


# ── Test Database Setup ──────────────────────────────────────────

TEST_DATABASE_URL = "sqlite+aiosqlite:///./test.db"

test_engine = create_async_engine(
    TEST_DATABASE_URL,
    echo=False,
)

test_session_factory = async_sessionmaker(
    test_engine,
    class_=AsyncSession,
    expire_on_commit=False,
)


# ── Mock Redis ───────────────────────────────────────────────────

class MockRedis:
    """In-memory mock Redis for testing without a Redis server."""

    def __init__(self):
        self._store = {}

    async def get(self, key: str) -> str | None:
        item = self._store.get(key)
        if item is None:
            return None
        value, expiry = item
        if expiry and datetime.now(timezone.utc) > expiry:
            del self._store[key]
            return None
        return value

    async def set(self, key: str, value: str, ex: int | None = None, **kwargs) -> None:
        expiry = None
        if ex:
            from datetime import timedelta
            expiry = datetime.now(timezone.utc) + timedelta(seconds=ex)
        self._store[key] = (value, expiry)

    async def delete(self, *keys: str) -> None:
        for key in keys:
            self._store.pop(key, None)

    async def incr(self, key: str) -> int:
        item = self._store.get(key)
        if item is None:
            self._store[key] = ("1", None)
            return 1
        value, expiry = item
        new_value = int(value) + 1
        self._store[key] = (str(new_value), expiry)
        return new_value

    async def expire(self, key: str, seconds: int) -> None:
        item = self._store.get(key)
        if item:
            from datetime import timedelta
            value, _ = item
            expiry = datetime.now(timezone.utc) + timedelta(seconds=seconds)
            self._store[key] = (value, expiry)

    async def ping(self) -> bool:
        return True

    async def close(self) -> None:
        self._store.clear()


# ── Fixtures ─────────────────────────────────────────────────────

@pytest_asyncio.fixture(scope="function")
async def db_session():
    """Create a fresh database for each test."""
    async with test_engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    async with test_session_factory() as session:
        yield session
        await session.rollback()

    async with test_engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)


@pytest_asyncio.fixture(scope="function")
async def mock_redis():
    """Provide a mock Redis instance."""
    return MockRedis()


@pytest_asyncio.fixture(scope="function")
async def client(db_session: AsyncSession, mock_redis: MockRedis):
    """Create an async test client with overridden dependencies."""
    app = create_app()

    async def override_get_db():
        try:
            yield db_session
        except HTTPException:
            raise
        except Exception:
            await db_session.rollback()
            raise

    async def override_get_redis():
        return mock_redis

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_redis] = override_get_redis

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        yield ac


@pytest_asyncio.fixture(scope="function")
async def test_user(db_session: AsyncSession):
    """Create a test user and return (user, token)."""
    from app.auth.models import User

    user = User(
        email="test@example.com",
        username="testuser",
        hashed_password=hash_password("testpassword123"),
        is_active=True,
        is_admin=False,
    )
    db_session.add(user)
    await db_session.flush()
    await db_session.refresh(user)

    token = create_access_token(data={"sub": str(user.id)})
    return user, token


@pytest_asyncio.fixture(scope="function")
async def admin_user(db_session: AsyncSession):
    """Create an admin user and return (user, token)."""
    from app.auth.models import User

    user = User(
        email="admin@example.com",
        username="adminuser",
        hashed_password=hash_password("adminpassword123"),
        is_active=True,
        is_admin=True,
    )
    db_session.add(user)
    await db_session.flush()
    await db_session.refresh(user)

    token = create_access_token(data={"sub": str(user.id)})
    return user, token


@pytest.fixture(scope="function")
def auth_headers(test_user):
    """Return authorization headers for the test user."""
    _, token = test_user
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture(scope="function")
def admin_headers(admin_user):
    """Return authorization headers for the admin user."""
    _, token = admin_user
    return {"Authorization": f"Bearer {token}"}
