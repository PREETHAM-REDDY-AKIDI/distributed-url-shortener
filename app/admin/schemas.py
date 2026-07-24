"""
Pydantic schemas for admin API responses.
"""

import uuid
from datetime import datetime

from pydantic import BaseModel


class DashboardStats(BaseModel):
    """System-wide dashboard statistics."""
    total_users: int
    total_urls: int
    total_clicks: int
    active_urls: int
    blocked_urls: int
    recent_urls_24h: int
    recent_clicks_24h: int


class AdminUserResponse(BaseModel):
    """User info for admin listing."""
    id: uuid.UUID
    email: str
    username: str
    is_active: bool
    is_admin: bool
    url_count: int
    created_at: datetime

    model_config = {"from_attributes": True}


class AdminUserListResponse(BaseModel):
    """Paginated user list for admin."""
    users: list[AdminUserResponse]
    total: int
    page: int
    page_size: int
    total_pages: int
