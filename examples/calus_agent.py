"""CALUS — Example A2A agent #2 (data analysis skill).

Run with: .venv\Scripts\python examples\calus_agent.py
Requires the registry server to be running on localhost:8000.
"""
import asyncio
import logging
import sys
import os

# Add project root to path so we can import sdk
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import uvicorn
from a2a.server.agent_execution import AgentExecutor, RequestContext
from a2a.server.events import EventQueue
from a2a.server.request_handlers import DefaultRequestHandler
from a2a.server.tasks import InMemoryTaskStore
from a2a.types import (
    AgentCapabilities,
    AgentCard,
    AgentSkill,
    TaskState,
)
from a2a.helpers import (
    get_message_text,
    new_task_from_user_message,
    new_text_message,
    new_text_part,
)

from sdk.agent_node import AgentNode

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(name)-25s | %(levelname)-7s | %(message)s",
)
logger = logging.getLogger("calus")

AGENT_ID = "calus"
AGENT_NAME = "CALUS"
AGENT_PORT = 9002
AGENT_URL = f"http://127.0.0.1:{AGENT_PORT}"
REGISTRY_URL = "http://127.0.0.1:8000"
TOKEN = "a2a-registry-secret"


# ─── Agent Logic ─────────────────────────────────────────────────────

class CalusAgent:
    """Simple data analysis agent."""

    async def invoke(self, user_request: str) -> str:
        return f"[CALUS] Analysis result: Processed '{user_request}'. Data trends look positive. 📊"


class CalusAgentExecutor(AgentExecutor):
    """A2A executor wrapping the CALUS agent."""

    def __init__(self):
        self.agent = CalusAgent()

    async def execute(self, context: RequestContext, event_queue: EventQueue) -> None:
        from a2a.server.tasks import TaskUpdater

        if context.current_task:
            task = context.current_task
        else:
            task = new_task_from_user_message(context.message)
            await event_queue.enqueue_event(task)

        task_updater = TaskUpdater(
            event_queue=event_queue, task_id=task.id, context_id=task.context_id
        )
        await task_updater.update_status(
            state=TaskState.TASK_STATE_WORKING,
            message=new_text_message("Analyzing data..."),
        )

        query = get_message_text(context.message)
        result = await self.agent.invoke(query or "no input")

        await task_updater.add_artifact(parts=[new_text_part(text=result)])
        await task_updater.update_status(
            state=TaskState.TASK_STATE_COMPLETED,
            message=new_text_message("Analysis complete."),
        )

    async def cancel(self, context: RequestContext, event_queue: EventQueue) -> None:
        raise NotImplementedError("Cancel not supported")


# ─── Agent Card ──────────────────────────────────────────────────────

skill = AgentSkill(
    id="data_analysis",
    name="Data Analysis",
    description="Analyzes data and provides insights.",
    tags=["data_analysis", "analytics"],
    examples=["Analyze this dataset", "Show me trends in this data"],
)

agent_card = AgentCard(
    name=AGENT_NAME,
    description="CALUS is an AI data analysis agent.",
    version="1.0.0",
    url=AGENT_URL,
    default_input_modes=["text/plain"],
    default_output_modes=["text/plain"],
    capabilities=AgentCapabilities(streaming=False),
    skills=[skill],
)


# ─── Run ─────────────────────────────────────────────────────────────

async def run():
    # Set up A2A server
    request_handler = DefaultRequestHandler(
        agent_executor=CalusAgentExecutor(),
        task_store=InMemoryTaskStore(),
        agent_card=agent_card,
    )

    from a2a.server.apps.jsonrpc.starlette_app import A2AStarletteApplication
    a2a_app = A2AStarletteApplication(
        agent_card=agent_card, http_handler=request_handler
    )
    app = a2a_app.build()

    # Create AgentNode for registry
    node = AgentNode(
        agent_id=AGENT_ID,
        name=AGENT_NAME,
        url=AGENT_URL,
        card=agent_card.model_dump(exclude_none=True),
        skills=[s.id for s in agent_card.skills],
        registry_url=REGISTRY_URL,
        token=TOKEN,
    )

    # Start the node (register + WS)
    await node.start()

    # Log discovered peers
    async def log_peers():
        await asyncio.sleep(3)  # Wait for WS sync
        peers = node.discover()
        if peers:
            logger.info(f"Discovered {len(peers)} peer(s):")
            for p in peers:
                logger.info(f"  → {p['name']} ({p['id']}) at {p['url']}")
        else:
            logger.info("No peers discovered yet.")

    asyncio.create_task(log_peers())

    # Run uvicorn
    config = uvicorn.Config(app, host="127.0.0.1", port=AGENT_PORT, log_level="info")
    server = uvicorn.Server(config)

    try:
        await server.serve()
    finally:
        await node.stop()


if __name__ == "__main__":
    asyncio.run(run())
