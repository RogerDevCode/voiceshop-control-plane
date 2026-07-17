"""Health endpoint tests."""

import pytest
from httpx import ASGITransport, AsyncClient

from voiceshop_control_plane.api.http import create_app


@pytest.mark.asyncio
async def test_live_health_endpoint() -> None:
    """The live endpoint reports a healthy process."""

    async with AsyncClient(
        transport=ASGITransport(app=create_app()),
        base_url="http://test",
    ) as client:
        response = await client.get("/health/live")

    assert response.status_code == 200
    assert response.json() == {"status": "ok", "database": None}
