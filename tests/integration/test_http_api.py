"""HTTP API integration tests against PostgreSQL."""

from os import environ
from uuid import UUID, uuid4

import pytest
from httpx import ASGITransport, AsyncClient

from voiceshop_control_plane.api.http import create_app
from voiceshop_control_plane.config import Settings

DATABASE_URL = environ.get("VSHOP_TEST_DATABASE_URL")
pytestmark = pytest.mark.integration


def platform_headers(actor_id: UUID, idempotency_key: str | None = None) -> dict[str, str]:
    """Build headers for the initial platform-admin adapter."""

    headers = {
        "X-Platform-Actor-ID": str(actor_id),
        "X-Platform-Permissions": ",".join(
            (
                "tenant:create",
                "tenant:read",
                "tenant:activate",
                "tenant:suspend",
                "tenant:reactivate",
                "tenant:decommission",
                "audit:read",
            )
        ),
        "X-Request-ID": str(uuid4()),
    }
    if idempotency_key is not None:
        headers["Idempotency-Key"] = idempotency_key
    return headers


@pytest.mark.asyncio
async def test_http_tenant_lifecycle_and_audit() -> None:
    """HTTP routes expose application results without bypassing the domain."""

    if DATABASE_URL is None:
        pytest.skip("VSHOP_TEST_DATABASE_URL is not configured")

    app = create_app(Settings(database_url=DATABASE_URL))
    actor_id = uuid4()
    slug = f"api-{uuid4().hex[:12]}"
    try:
        async with AsyncClient(
            transport=ASGITransport(app=app),
            base_url="http://test",
        ) as client:
            create_response = await client.post(
                "/v1/tenants",
                headers=platform_headers(actor_id, f"api-create-{uuid4().hex}"),
                json={"name": "API Store", "slug": slug},
            )
            assert create_response.status_code == 200
            created = create_response.json()
            tenant_id = created["aggregate_id"]

            get_response = await client.get(
                f"/v1/tenants/{tenant_id}",
                headers=platform_headers(actor_id),
            )
            assert get_response.status_code == 200
            assert get_response.json()["state"] == "REQUESTED"

            activate_response = await client.post(
                f"/v1/tenants/{tenant_id}/activate",
                headers=platform_headers(actor_id, "api-activate"),
                json={"expected_version": 0},
            )
            assert activate_response.status_code == 200
            assert activate_response.json()["aggregate_version"] == 1

            audit_response = await client.get(
                f"/v1/tenants/{tenant_id}/audit",
                headers=platform_headers(actor_id),
            )
            assert audit_response.status_code == 200
            assert len(audit_response.json()) >= 2
    finally:
        engine = app.state.database_engine
        if engine is not None:
            await engine.dispose()


@pytest.mark.asyncio
async def test_http_health_endpoints_are_available_without_auth() -> None:
    """Liveness and readiness are not protected by tenant permissions."""

    if DATABASE_URL is None:
        pytest.skip("VSHOP_TEST_DATABASE_URL is not configured")

    app = create_app(Settings(database_url=DATABASE_URL))
    try:
        async with AsyncClient(
            transport=ASGITransport(app=app),
            base_url="http://test",
        ) as client:
            live_response = await client.get("/health/live")
            ready_response = await client.get("/health/ready")

        assert live_response.json() == {"status": "ok", "database": None}
        assert ready_response.json() == {"status": "ok", "database": "ok"}
    finally:
        engine = app.state.database_engine
        if engine is not None:
            await engine.dispose()
