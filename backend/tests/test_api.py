import json
from unittest.mock import patch

import pytest
from httpx import ASGITransport, AsyncClient
from pydantic import ValidationError

from backend.app.core.config import Settings
from backend.app.main import create_app, logger

pytestmark = pytest.mark.anyio


@pytest.fixture
def anyio_backend():
    return "asyncio"


def client_for(app):
    return AsyncClient(transport=ASGITransport(app=app), base_url="http://test")


async def test_health_and_docs():
    async with client_for(create_app(Settings(environment="development"))) as client:
        result = await client.get("/api/v1/health")
        assert result.status_code == 200
        assert result.json() == {
            "application": "PrintFlow",
            "version": "0.1.0",
            "environment": "development",
            "status": "healthy",
        }
        assert (await client.get("/docs")).status_code == 200
        assert "/api/v1/health" in (await client.get("/openapi.json")).json()["paths"]
        assert (await client.get("/api/v1/missing")).status_code == 404
        assert (await client.post("/api/v1/health")).status_code == 405


async def test_configuration(monkeypatch):
    monkeypatch.setenv("PRINTFLOW_ENVIRONMENT", "production")
    async with client_for(create_app(Settings())) as client:
        assert (await client.get("/api/v1/health")).json()["environment"] == "production"
        for path in ("/openapi.json", "/docs"):
            assert (await client.get(path)).status_code == 404
    monkeypatch.setenv("PRINTFLOW_ENVIRONMENT", "unknown")
    with pytest.raises(ValidationError):
        Settings()


async def test_safe_errors():
    app = create_app(Settings(environment="test"))

    @app.get("/failure")
    async def fail():
        raise RuntimeError("private")

    async with client_for(app) as client:
        with patch.object(logger, "log") as log:
            result = await client.get("/failure?token=private")
            assert result.status_code == 500
            assert result.json() == {"detail": "Internal server error"}
            assert json.loads(log.call_args.args[1]) == {
                "event": "request",
                "route": "/failure",
                "status": 500,
            }
