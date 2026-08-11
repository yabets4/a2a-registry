import json

import pytest
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from registry import database
from registry.config import get_settings

import main  # noqa: E402

TOKEN = get_settings().REGISTRY_BEARER_TOKEN


@pytest.fixture
def ws_client():
    """Starlette TestClient runs its own portal loop, so give the app a fresh
    engine bound to that loop (otherwise asyncpg crosses loops)."""
    database._engine = None
    database._async_session_factory = None
    with TestClient(main.app) as client:
        yield client
    database._engine = None
    database._async_session_factory = None


def test_ws_sync_event_on_connect(ws_client):
    with ws_client.websocket_connect(
        f"/agents/stream?token={TOKEN}&agent_id=kai"
    ) as ws:
        msg = json.loads(ws.receive_text())
        assert msg["event"] == "sync"
        assert msg["agents"] == []


def test_ws_rejects_invalid_token(ws_client):
    with pytest.raises(WebSocketDisconnect):
        with ws_client.websocket_connect(
            "/agents/stream?token=wrong&agent_id=kai"
        ) as ws:
            ws.receive_text()


def test_ws_sync_includes_online_agents(ws_client):
    resp = ws_client.post(
        "/agents/register",
        json={
            "id": "calus",
            "name": "CALUS",
            "url": "http://127.0.0.1:9002",
            "card": {"name": "CALUS"},
            "skills": ["data_analysis"],
        },
        headers={"Authorization": f"Bearer {TOKEN}"},
    )
    assert resp.status_code == 200

    with ws_client.websocket_connect(
        f"/agents/stream?token={TOKEN}&agent_id=kai"
    ) as ws:
        msg = json.loads(ws.receive_text())
        assert msg["event"] == "sync"
        assert [a["id"] for a in msg["agents"]] == ["calus"]
