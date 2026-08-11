import json
import logging
from fastapi import WebSocket, WebSocketDisconnect

logger = logging.getLogger("registry.websocket")


class ConnectionManager:
    """Manages WebSocket connections for live agent discovery push."""

    def __init__(self):
        # agent_id → WebSocket (one WS per agent)
        self.active_connections: dict[str, WebSocket] = {}

    async def connect(self, agent_id: str, websocket: WebSocket):
        """Accept and register a WebSocket connection for an agent."""
        await websocket.accept()
        self.active_connections[agent_id] = websocket
        logger.info(f"WS connected: {agent_id} (total: {len(self.active_connections)})")

    def disconnect(self, agent_id: str):
        """Remove an agent's WebSocket connection."""
        self.active_connections.pop(agent_id, None)
        logger.info(f"WS disconnected: {agent_id} (total: {len(self.active_connections)})")

    async def send_personal(self, agent_id: str, message: dict):
        """Send a message to a specific agent."""
        ws = self.active_connections.get(agent_id)
        if ws:
            try:
                await ws.send_text(json.dumps(message))
            except Exception:
                logger.warning(f"Failed to send to {agent_id}, removing connection")
                self.disconnect(agent_id)

    async def broadcast(self, message: dict, exclude: str | None = None):
        """Broadcast a message to all connected agents, optionally excluding one."""
        disconnected = []
        for agent_id, ws in self.active_connections.items():
            if agent_id == exclude:
                continue
            try:
                await ws.send_text(json.dumps(message))
            except Exception:
                logger.warning(f"Broadcast failed for {agent_id}")
                disconnected.append(agent_id)
        for agent_id in disconnected:
            self.disconnect(agent_id)

    async def send_sync(self, websocket: WebSocket, agents: list[dict]):
        """Send the initial sync event with the full agent list."""
        await websocket.send_text(json.dumps({
            "event": "sync",
            "agents": agents,
        }))

    async def broadcast_agent_joined(self, agent_data: dict, exclude: str | None = None):
        """Broadcast that a new agent has joined."""
        await self.broadcast(
            {"event": "agent_joined", "agent": agent_data},
            exclude=exclude,
        )

    async def broadcast_agent_updated(self, agent_data: dict, exclude: str | None = None):
        """Broadcast that an agent has been updated."""
        await self.broadcast(
            {"event": "agent_updated", "agent": agent_data},
            exclude=exclude,
        )

    async def broadcast_agent_left(self, agent_id: str):
        """Broadcast that an agent has gone offline."""
        await self.broadcast(
            {"event": "agent_left", "agent_id": agent_id},
            exclude=agent_id,
        )

    @property
    def connected_count(self) -> int:
        return len(self.active_connections)


# Singleton instance used across the app
manager = ConnectionManager()
