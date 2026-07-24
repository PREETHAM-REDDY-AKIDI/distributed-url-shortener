"""
Auth service: business logic for registration, login, and user management.
"""

import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.models import User
from app.auth.schemas import UserRegisterRequest
from app.core.security import hash_password, verify_password


async def get_user_by_email(db: AsyncSession, email: str) -> User | None:
    """Fetch a user by email address."""
    result = await db.execute(select(User).where(User.email == email))
    return result.scalar_one_or_none()


async def get_user_by_username(db: AsyncSession, username: str) -> User | None:
    """Fetch a user by username."""
    result = await db.execute(select(User).where(User.username == username))
    return result.scalar_one_or_none()


async def get_user_by_id(db: AsyncSession, user_id: uuid.UUID) -> User | None:
    """Fetch a user by their UUID."""
    result = await db.execute(select(User).where(User.id == user_id))
    return result.scalar_one_or_none()


async def register_user(db: AsyncSession, data: UserRegisterRequest) -> User:
    """
    Register a new user.

    Args:
        db: Async database session.
        data: Registration data (email, username, password).

    Returns:
        Newly created User instance.

    Raises:
        ValueError: If email or username is already taken.
    """
    # Check for existing email
    if await get_user_by_email(db, data.email):
        raise ValueError("A user with this email already exists.")

    # Check for existing username
    if await get_user_by_username(db, data.username):
        raise ValueError("A user with this username already exists.")

    user = User(
        email=data.email,
        username=data.username,
        hashed_password=hash_password(data.password),
    )
    db.add(user)
    await db.flush()  # Populate user.id without committing
    await db.refresh(user)
    return user


async def authenticate_user(db: AsyncSession, email: str, password: str) -> User | None:
    """
    Authenticate a user by email and password.

    Returns:
        User instance if credentials are valid, else None.
    """
    user = await get_user_by_email(db, email)
    if not user:
        return None
    if not verify_password(password, user.hashed_password):
        return None
    if not user.is_active:
        return None
    return user


async def update_user(
    db: AsyncSession,
    user: User,
    username: str | None = None,
    email: str | None = None,
) -> User:
    """
    Update a user's profile fields.

    Raises:
        ValueError: If new email or username is already taken.
    """
    if email and email != user.email:
        existing = await get_user_by_email(db, email)
        if existing:
            raise ValueError("A user with this email already exists.")
        user.email = email

    if username and username != user.username:
        existing = await get_user_by_username(db, username)
        if existing:
            raise ValueError("A user with this username already exists.")
        user.username = username

    await db.flush()
    await db.refresh(user)
    return user
