import json

import pytest

from registry.websocket import ConnectionManager


class FakeWebSocket:
    """In-memory WebSocket double that records sent messages."""

    def __init__(self):
        self.sent: list[str] = []
        self.accepted = False

    async def accept(self):
        self.accepted = True

    async def send_text(self, data: str):
        self.sent.append(data)


@pytest.fixture
def manager():
    return ConnectionManager()


async def test_connect_and_count(manager):
    ws = FakeWebSocket()
    await manager.connect("kai", ws)
    assert ws.accepted is True
    assert manager.connected_count == 1


async def test_disconnect_removes_connection(manager):
    ws = FakeWebSocket()
    await manager.connect("kai", ws)
    manager.disconnect("kai")
    assert manager.connected_count == 0


async def test_send_personal_to_known_agent(manager):
    ws = FakeWebSocket()
    await manager.connect("kai", ws)

    await manager.send_personal("kai", {"event": "ping"})
    assert json.loads(ws.sent[-1]) == {"event": "ping"}


async def test_send_personal_to_unknown_agent_is_noop(manager):
    await manager.send_personal("ghost", {"event": "ping"})
    # No exception raised, nothing sent anywhere


async def test_broadcast_excludes_agent(manager):
    kai = FakeWebSocket()
    calus = FakeWebSocket()
    await manager.connect("kai", kai)
    await manager.connect("calus", calus)

    await manager.broadcast({"event": "x"}, exclude="kai")
    assert kai.sent == []
    assert json.loads(calus.sent[0]) == {"event": "x"}


async def test_send_sync_payload(manager):
    ws = FakeWebSocket()
    await manager.connect("kai", ws)

    agents = [{"id": "calus", "name": "CALUS"}]
    await manager.send_sync(ws, agents)
    msg = json.loads(ws.sent[0])
    assert msg["event"] == "sync"
    assert msg["agents"] == agents


async def test_event_helpers(manager):
    kai = FakeWebSocket()
    calus = FakeWebSocket()
    await manager.connect("kai", kai)
    await manager.connect("calus", calus)

    agent = {"id": "zed", "name": "Zed"}
    await manager.broadcast_agent_joined(agent, exclude="kai")

    # Kai excluded, CALUS receives
    assert kai.sent == []
    msg = json.loads(calus.sent[0])
    assert msg["event"] == "agent_joined"
    assert msg["agent"] == agent
