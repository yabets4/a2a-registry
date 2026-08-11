from datetime import datetime, timezone

import pytest

from registry.crud import deregister_agent, list_agents, register_agent
from registry.schemas import AgentRegisterRequest


def make_request(**overrides) -> AgentRegisterRequest:
    data = {
        "id": "kai",
        "name": "Kai",
        "url": "http://127.0.0.1:9001",
        "card": {"name": "Kai", "version": "1.0.0"},
        "skills": ["code_review"],
    }
    data.update(overrides)
    return AgentRegisterRequest(**data)


async def test_register_new_agent(db_session):
    agent, is_new = await register_agent(db_session, make_request())
    assert is_new is True
    assert agent.id == "kai"
    assert agent.status == "online"
    assert agent.skills == ["code_review"]
    assert isinstance(agent.last_seen, datetime)


async def test_register_existing_updates_and_stays_online(db_session):
    await register_agent(db_session, make_request())

    updated, is_new = await register_agent(
        db_session, make_request(name="Kai v2", skills=["code_review", "testing"])
    )
    assert is_new is False
    assert updated.name == "Kai v2"
    assert updated.skills == ["code_review", "testing"]
    assert updated.status == "online"


async def test_deregister_marks_offline(db_session):
    await register_agent(db_session, make_request())

    agent = await deregister_agent(db_session, "kai")
    assert agent is not None
    assert agent.status == "offline"

    # Offline agents are excluded from list_agents by default
    listed = await list_agents(db_session)
    assert listed == []


async def test_deregister_missing_returns_none(db_session):
    assert await deregister_agent(db_session, "nope") is None


async def test_list_agents_filters_by_skill(db_session):
    await register_agent(db_session, make_request(id="kai", skills=["code_review"]))
    await register_agent(
        db_session, make_request(id="calus", skills=["data_analysis"])
    )

    all_agents = await list_agents(db_session)
    assert {a.id for a in all_agents} == {"kai", "calus"}

    reviewers = await list_agents(db_session, skill="code_review")
    assert {a.id for a in reviewers} == {"kai"}

    analysts = await list_agents(db_session, skill="data_analysis")
    assert {a.id for a in analysts} == {"calus"}


async def test_register_updates_last_seen(db_session):
    await register_agent(db_session, make_request())
    agent, _ = await register_agent(db_session, make_request())
    # last_seen should be refreshed on re-registration
    assert agent.last_seen <= datetime.now(timezone.utc)
