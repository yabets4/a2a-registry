"""Kai — Example A2A agent #1 (code review skill).

Run with: .venv\Scripts\python examples\kai_agent.py
Requires the registry server to be running on localhost:8000.
"""
import asyncio
import logging
import signal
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
from starlette.applications import Starlette
from starlette.routing import Route
from starlette.responses import JSONResponse

from sdk.agent_node import AgentNode

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(name)-25s | %(levelname)-7s | %(message)s",
)
logger = logging.getLogger("kai")

AGENT_ID = "kai"
AGENT_NAME = "Kai"
AGENT_PORT = 9001
AGENT_URL = f"http://127.0.0.1:{AGENT_PORT}"
REGISTRY_URL = "http://127.0.0.1:8000"
TOKEN = "a2a-registry-secret"


# ─── Agent Logic ─────────────────────────────────────────────────────

class KaiAgent:
    """Simple code review agent."""

    async def invoke(self, user_request: str) -> str:
        return f"[Kai] Code review feedback: Your request '{user_request}' has been reviewed. LGTM! ✅"


class KaiAgentExecutor(AgentExecutor):
    """A2A executor wrapping the Kai agent."""

    def __init__(self):
        self.agent = KaiAgent()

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
            message=new_text_message("Reviewing code..."),
        )

        query = get_message_text(context.message)
        result = await self.agent.invoke(query or "no input")

        await task_updater.add_artifact(parts=[new_text_part(text=result)])
        await task_updater.update_status(
            state=TaskState.TASK_STATE_COMPLETED,
            message=new_text_message("Review complete."),
        )

    async def cancel(self, context: RequestContext, event_queue: EventQueue) -> None:
        raise NotImplementedError("Cancel not supported")


# ─── Agent Card ──────────────────────────────────────────────────────

skill = AgentSkill(
    id="code_review",
    name="Code Review",
    description="Reviews code and provides feedback.",
    tags=["code_review", "development"],
    examples=["Review this Python function", "Check my code for bugs"],
)

agent_card = AgentCard(
    name=AGENT_NAME,
    description="Kai is an AI code review agent.",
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
        agent_executor=KaiAgentExecutor(),
        task_store=InMemoryTaskStore(),
        agent_card=agent_card,
    )

    # We use Starlette directly like the samples do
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

    # Run uvicorn
    config = uvicorn.Config(app, host="127.0.0.1", port=AGENT_PORT, log_level="info")
    server = uvicorn.Server(config)

    try:
        await server.serve()
    finally:
        await node.stop()


if __name__ == "__main__":
    asyncio.run(run())
