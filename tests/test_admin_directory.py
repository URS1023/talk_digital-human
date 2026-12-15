"""Authenticated admin directory and independently reloadable management pages."""

from types import SimpleNamespace

import httpx
import pytest
from fastapi import FastAPI, HTTPException


@pytest.mark.asyncio
@pytest.mark.parametrize("role,status", [("guest", 401), ("creator", 403), ("admin", 200)])
async def test_management_pages_require_admin_and_do_not_redirect_to_users(role, status):
    from landppt.auth.middleware import get_current_user_required
    from landppt.web import admin_routes

    async def identity():
        if role == "guest":
            raise HTTPException(401, "Sign in")
        return SimpleNamespace(id=1, username="tester", is_admin=role == "admin")

    app = FastAPI()
    app.include_router(admin_routes.router)
    app.dependency_overrides[get_current_user_required] = identity
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
        for path, page in (
            ("/admin", "admin-directory"),
            ("/admin/users", "admin-users"),
            ("/admin/smtp", "admin-settings"),
            ("/admin/oauth", "admin-settings"),
            ("/admin/community", "admin-community"),
        ):
            response = await client.get(path)
            assert response.status_code == status
            if status == 200:
                assert f'"page": "{page}"' in response.text
                assert "no-store" in response.headers["cache-control"]
