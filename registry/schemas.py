from datetime import datetime
from pydantic import BaseModel


class AgentRegisterRequest(BaseModel):
    """Request body for POST /agents/register."""

    id: str
    name: str
    url: str
    card: dict
    skills: list[str] = []


class AgentResponse(BaseModel):
    """Response model for agent records."""

    id: str
    name: str
    url: str
    card: dict
    skills: list[str]
    status: str
    last_seen: datetime | None = None
    registered_at: datetime | None = None
    updated_at: datetime | None = None

    model_config = {"from_attributes": True}
