from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from registry.models import Agent
from registry.schemas import AgentRegisterRequest


async def register_agent(db: AsyncSession, data: AgentRegisterRequest) -> tuple[Agent, bool]:
    """Upsert an agent by id. Returns (agent, is_new)."""
    now = datetime.now(timezone.utc)

    existing = await db.get(Agent, data.id)
    if existing:
        existing.name = data.name
        existing.url = data.url
        existing.card = data.card
        existing.skills = data.skills
        existing.status = "online"
        existing.last_seen = now
        existing.updated_at = now
        await db.commit()
        await db.refresh(existing)
        return existing, False

    agent = Agent(
        id=data.id,
        name=data.name,
        url=data.url,
        card=data.card,
        skills=data.skills,
        status="online",
        last_seen=now,
        registered_at=now,
        updated_at=now,
    )
    db.add(agent)
    await db.commit()
    await db.refresh(agent)
    return agent, True


async def deregister_agent(db: AsyncSession, agent_id: str) -> Agent | None:
    """Soft-delete: set agent status to offline. Returns the agent or None."""
    agent = await db.get(Agent, agent_id)
    if not agent:
        return None
    agent.status = "offline"
    agent.updated_at = datetime.now(timezone.utc)
    await db.commit()
    await db.refresh(agent)
    return agent


async def set_agent_offline(db: AsyncSession, agent_id: str) -> Agent | None:
    """Mark an agent as offline (called on WS disconnect)."""
    return await deregister_agent(db, agent_id)


async def list_agents(
    db: AsyncSession, skill: str | None = None, include_offline: bool = False,
) -> list[Agent]:
    """List agents, optionally filtered by skill tag."""
    stmt = select(Agent)
    if not include_offline:
        stmt = stmt.where(Agent.status == "online")
    if skill:
        stmt = stmt.where(Agent.skills.any(skill))
    result = await db.execute(stmt)
    return list(result.scalars().all())


async def get_agent(db: AsyncSession, agent_id: str) -> Agent | None:
    """Get a single agent by id."""
    return await db.get(Agent, agent_id)
