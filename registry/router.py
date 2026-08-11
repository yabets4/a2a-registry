import logging
from fastapi import APIRouter, Depends, HTTPException, Query, WebSocket, WebSocketDisconnect, status
from sqlalchemy.ext.asyncio import AsyncSession

from registry.auth import verify_bearer_token, verify_ws_token
from registry.crud import (
    deregister_agent,
    list_agents,
    register_agent,
    set_agent_offline,
)
from registry.database import get_db
from registry.schemas import AgentRegisterRequest, AgentResponse
from registry.websocket import manager

logger = logging.getLogger("registry.router")

router = APIRouter(prefix="/agents", tags=["agents"])


@router.post("/register", response_model=AgentResponse, status_code=status.HTTP_200_OK)
async def register(
    data: AgentRegisterRequest,
    _token: str = Depends(verify_bearer_token),
    db: AsyncSession = Depends(get_db),
):
    """Register or re-register an agent. Upserts by id, sets status=online."""
    agent, is_new = await register_agent(db, data)
    agent_data = agent.to_dict()

    # Broadcast to all connected WS clients
    if is_new:
        await manager.broadcast_agent_joined(agent_data, exclude=agent.id)
        logger.info(f"Agent registered (new): {agent.id}")
    else:
        await manager.broadcast_agent_updated(agent_data, exclude=agent.id)
        logger.info(f"Agent re-registered (updated): {agent.id}")

    return agent_data


@router.delete("/{agent_id}", status_code=status.HTTP_200_OK)
async def deregister(
    agent_id: str,
    _token: str = Depends(verify_bearer_token),
    db: AsyncSession = Depends(get_db),
):
    """Explicitly deregister an agent — marks offline, broadcasts agent_left."""
    agent = await deregister_agent(db, agent_id)
    if not agent:
        raise HTTPException(status_code=404, detail=f"Agent '{agent_id}' not found")

    await manager.broadcast_agent_left(agent_id)
    logger.info(f"Agent deregistered: {agent_id}")

    return {"status": "ok", "agent_id": agent_id}


@router.get("", response_model=list[AgentResponse])
async def list_all(
    skill: str | None = Query(None, description="Filter by skill tag"),
    db: AsyncSession = Depends(get_db),
):
    """List all online agents. Optional ?skill= filter. No auth required (read-only fallback)."""
    agents = await list_agents(db, skill=skill)
    return [a.to_dict() for a in agents]


@router.websocket("/stream")
async def websocket_stream(
    websocket: WebSocket,
    token: str = Query(...),
    agent_id: str = Query(...),
    db: AsyncSession = Depends(get_db),
):
    """WebSocket endpoint for live agent discovery.

    Connect with: ws://host:port/agents/stream?token=<bearer>&agent_id=<id>
    On connect: receives {"event": "sync", "agents": [...]}
    Then live: agent_joined, agent_updated, agent_left events.
    Connection drop = server marks agent offline + broadcasts agent_left.
    """
    # Validate token
    if not verify_ws_token(token):
        await websocket.close(code=4003, reason="Invalid token")
        return

    # Accept and register
    await manager.connect(agent_id, websocket)

    try:
        # Send initial sync with all online agents
        agents = await list_agents(db)
        await manager.send_sync(websocket, [a.to_dict() for a in agents])

        # Keep alive — wait for disconnect
        while True:
            # We don't expect the client to send data, but we need to
            # keep receiving to detect disconnects. Ping/pong is handled
            # by the WS protocol layer automatically.
            try:
                await websocket.receive_text()
            except WebSocketDisconnect:
                break

    except WebSocketDisconnect:
        pass
    except Exception as e:
        logger.error(f"WS error for {agent_id}: {e}")
    finally:
        # Agent disconnected — mark offline and broadcast
        manager.disconnect(agent_id)
        await set_agent_offline(db, agent_id)
        await manager.broadcast_agent_left(agent_id)
        logger.info(f"Agent WS dropped, marked offline: {agent_id}")
