"""
Pydantic schemas for URL management request/response validation.
"""

from datetime import datetime

from pydantic import BaseModel, Field, HttpUrl


# ── Request Schemas ──────────────────────────────────────────────

class URLCreateRequest(BaseModel):
    """Schema for creating a shortened URL."""
    original_url: HttpUrl = Field(
        ...,
        description="The long URL to shorten",
        examples=["https://www.example.com/very/long/path?query=param"],
    )
    custom_alias: str | None = Field(
        None,
        min_length=3,
        max_length=30,
        pattern=r"^[a-zA-Z0-9_-]+$",
        description="Optional custom alias (3-30 chars, alphanumeric with _ and -)",
    )
    expires_at: datetime | None = Field(
        None,
        description="Optional expiration timestamp (UTC). URL becomes inactive after this time.",
    )


class URLUpdateRequest(BaseModel):
    """Schema for updating a URL's destination."""
    original_url: HttpUrl | None = Field(
        None,
        description="New destination URL",
    )
    expires_at: datetime | None = Field(
        None,
        description="New expiration timestamp (UTC)",
    )
    is_active: bool | None = Field(
        None,
        description="Toggle URL active state",
    )


# ── Response Schemas ─────────────────────────────────────────────

class URLResponse(BaseModel):
    """Response schema for a shortened URL."""
    id: int
    short_code: str
    short_url: str  # Full short URL (base_url + short_code)
    original_url: str
    custom_alias: str | None
    is_active: bool
    is_blocked: bool
    click_count: int
    expires_at: datetime | None
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class URLListResponse(BaseModel):
    """Paginated list of URLs."""
    urls: list[URLResponse]
    total: int
    page: int
    page_size: int
    total_pages: int


class URLRedirectResponse(BaseModel):
    """Internal response for redirect logic (not sent to client)."""
    original_url: str
    url_id: int
