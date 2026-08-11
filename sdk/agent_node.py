import asyncio
import json
import logging

import httpx

try:
    import websockets
except ImportError:
    websockets = None

logger = logging.getLogger("sdk.agent_node")


class AgentNode:
    """Thin client that each agent uses to register with the registry,
    maintain a WebSocket for live discovery, and keep a local cache.

    Usage:
        node = AgentNode(
            agent_id="kai",
            name="Kai",
            url="http://localhost:9001",
            card={...},           # Full AgentCard dict
            skills=["code_review"],
            registry_url="http://localhost:8000",
            token="a2a-registry-secret",
        )
        await node.start()
        # ... agent runs ...
        peers = node.discover(skill="data_analysis")
        await node.stop()
    """

    def __init__(
        self,
        agent_id: str,
        name: str,
        url: str,
        card: dict,
        skills: list[str],
        registry_url: str = "http://localhost:8000",
        token: str = "a2a-registry-secret",
    ):
        self.agent_id = agent_id
        self.name = name
        self.url = url
        self.card = card
        self.skills = skills
        self.registry_url = registry_url.rstrip("/")
        self.token = token

        # Local cache of discovered agents: agent_id → agent dict
        self._cache: dict[str, dict] = {}
        self._ws_task: asyncio.Task | None = None
        self._running = False

    async def start(self):
        """Register with the registry and start the WebSocket listener."""
        await self._register()
        self._running = True
        self._ws_task = asyncio.create_task(self._ws_loop())
        logger.info(f"AgentNode '{self.agent_id}' started")

    async def stop(self):
        """Deregister from the registry and close the WebSocket."""
        self._running = False
        if self._ws_task and not self._ws_task.done():
            self._ws_task.cancel()
            try:
                await self._ws_task
            except asyncio.CancelledError:
                pass
        await self._deregister()
        logger.info(f"AgentNode '{self.agent_id}' stopped")

    def discover(self, skill: str | None = None) -> list[dict]:
        """Return agents from local cache, optionally filtered by skill."""
        agents = list(self._cache.values())
        if skill:
            agents = [a for a in agents if skill in a.get("skills", [])]
        return agents

    def get_agent(self, agent_id: str) -> dict | None:
        """Get a specific agent from the local cache."""
        return self._cache.get(agent_id)

    # ─── Internal ────────────────────────────────────────────────────

    async def _register(self):
        """POST /agents/register — register ourselves with the registry."""
        payload = {
            "id": self.agent_id,
            "name": self.name,
            "url": self.url,
            "card": self.card,
            "skills": self.skills,
        }
        async with httpx.AsyncClient(timeout=10) as client:
            resp = await client.post(
                f"{self.registry_url}/agents/register",
                json=payload,
                headers={"Authorization": f"Bearer {self.token}"},
            )
            resp.raise_for_status()
            logger.info(f"Registered with registry: {resp.status_code}")

    async def _deregister(self):
        """DELETE /agents/{id} — deregister ourselves."""
        try:
            async with httpx.AsyncClient(timeout=10) as client:
                resp = await client.delete(
                    f"{self.registry_url}/agents/{self.agent_id}",
                    headers={"Authorization": f"Bearer {self.token}"},
                )
                resp.raise_for_status()
                logger.info(f"Deregistered from registry: {resp.status_code}")
        except Exception as e:
            logger.warning(f"Deregister failed (registry may be down): {e}")

    async def _ws_loop(self):
        """Connect to WS, handle events, auto-reconnect with exponential backoff."""
        if websockets is None:
            logger.error("websockets package not installed, WS discovery disabled")
            return

        backoff = 1
        max_backoff = 30

        while self._running:
            try:
                ws_url = (
                    self.registry_url
                    .replace("http://", "ws://")
                    .replace("https://", "wss://")
                )
                ws_url = f"{ws_url}/agents/stream?token={self.token}&agent_id={self.agent_id}"

                logger.info(f"Connecting to WS: {ws_url}")
                async with websockets.connect(ws_url) as ws:
                    backoff = 1  # Reset on successful connect
                    logger.info("WS connected to registry")

                    async for raw_message in ws:
                        try:
                            data = json.loads(raw_message)
                            await self._handle_ws_message(data)
                        except json.JSONDecodeError:
                            logger.warning(f"Invalid WS message: {raw_message}")

            except asyncio.CancelledError:
                break
            except Exception as e:
                if not self._running:
                    break
                logger.warning(f"WS connection lost ({e}), reconnecting in {backoff}s...")
                await asyncio.sleep(backoff)
                backoff = min(backoff * 2, max_backoff)
                # Re-register on reconnect (URL may have changed)
                try:
                    await self._register()
                except Exception as re:
                    logger.warning(f"Re-register failed: {re}")

    async def _handle_ws_message(self, data: dict):
        """Process WebSocket events: sync, agent_joined, agent_updated, agent_left."""
        event = data.get("event")

        if event == "sync":
            # Full state sync — replace entire cache
            agents = data.get("agents", [])
            self._cache = {a["id"]: a for a in agents}
            # Remove ourselves from the discovery cache
            self._cache.pop(self.agent_id, None)
            logger.info(f"Synced {len(self._cache)} peer agent(s)")

        elif event == "agent_joined":
            agent = data.get("agent", {})
            if agent.get("id") != self.agent_id:
                self._cache[agent["id"]] = agent
                logger.info(f"Agent joined: {agent.get('name', agent.get('id'))}")

        elif event == "agent_updated":
            agent = data.get("agent", {})
            if agent.get("id") != self.agent_id:
                self._cache[agent["id"]] = agent
                logger.info(f"Agent updated: {agent.get('name', agent.get('id'))}")

        elif event == "agent_left":
            agent_id = data.get("agent_id")
            if agent_id and agent_id != self.agent_id:
                removed = self._cache.pop(agent_id, None)
                if removed:
                    logger.info(f"Agent left: {removed.get('name', agent_id)}")
                else:
                    logger.info(f"Agent left: {agent_id}")

        else:
            logger.warning(f"Unknown WS event: {event}")
