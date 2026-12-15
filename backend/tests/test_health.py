from __future__ import annotations

import sqlite3
from unittest.mock import AsyncMock, MagicMock, patch

import httpx
from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def _mock_async_client(status_code: int | None = None, exc: Exception | None = None):
    mock_client = AsyncMock()
    if exc is not None:
        mock_client.get.side_effect = exc
    else:
        mock_resp = MagicMock()
        mock_resp.status_code = status_code
        mock_client.get.return_value = mock_resp

    cm = AsyncMock()
    cm.__aenter__.return_value = mock_client
    cm.__aexit__.return_value = False
    return cm


def test_health_database_ok():
    mock_conn = MagicMock()
    with (
        patch("app.main.get_connection", return_value=mock_conn),
        patch("app.main.httpx.AsyncClient", return_value=_mock_async_client(status_code=200)),
    ):
        res = client.get("/health")

    assert res.status_code == 200
    body = res.json()
    assert body["status"] == "ok"
    assert body["database_configured"] is True
    assert body["checks"]["database"] == "ok"
    mock_conn.execute.assert_called_once_with("SELECT 1")
    mock_conn.close.assert_called_once()


def test_health_database_error():
    with (
        patch("app.main.get_connection", side_effect=sqlite3.OperationalError("db locked")),
        patch("app.main.httpx.AsyncClient", return_value=_mock_async_client(status_code=200)),
    ):
        res = client.get("/health")

    assert res.status_code == 200
    body = res.json()
    assert body["status"] == "degraded"
    assert body["database_configured"] is False
    assert body["checks"]["database"] == "error"
    assert body["checks"]["searxng"] == "ok"


def test_health_searxng_ok():
    mock_conn = MagicMock()
    with (
        patch("app.main.get_connection", return_value=mock_conn),
        patch("app.main.httpx.AsyncClient", return_value=_mock_async_client(status_code=200)),
    ):
        res = client.get("/health")

    assert res.status_code == 200
    body = res.json()
    assert body["status"] == "ok"
    assert body["checks"]["searxng"] == "ok"


def test_health_searxng_error():
    mock_conn = MagicMock()
    with (
        patch("app.main.get_connection", return_value=mock_conn),
        patch(
            "app.main.httpx.AsyncClient",
            return_value=_mock_async_client(exc=httpx.ConnectError("unreachable")),
        ),
    ):
        res = client.get("/health")

    assert res.status_code == 200
    body = res.json()
    assert body["status"] == "degraded"
    assert body["checks"]["database"] == "ok"
    assert body["checks"]["searxng"] == "error"
