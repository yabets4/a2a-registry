from registry.config import get_settings

TOKEN = get_settings().REGISTRY_BEARER_TOKEN

AUTH_HEADERS = {"Authorization": f"Bearer {TOKEN}"}

PAYLOAD = {
    "id": "kai",
    "name": "Kai",
    "url": "http://127.0.0.1:9001",
    "card": {"name": "Kai", "version": "1.0.0", "skills": ["code_review"]},
    "skills": ["code_review"],
}


async def test_health(client):
    resp = await client.get("/health")
    assert resp.status_code == 200
    assert resp.json()["status"] == "healthy"


async def test_register_requires_token(client):
    resp = await client.post("/agents/register", json=PAYLOAD)
    assert resp.status_code == 401


async def test_register_rejects_bad_token(client):
    resp = await client.post(
        "/agents/register",
        json=PAYLOAD,
        headers={"Authorization": "Bearer wrong-token"},
    )
    assert resp.status_code == 403


async def test_register_and_list(client):
    resp = await client.post(
        "/agents/register", json=PAYLOAD, headers=AUTH_HEADERS
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["id"] == "kai"
    assert body["status"] == "online"

    listed = await client.get("/agents")
    assert listed.status_code == 200
    assert [a["id"] for a in listed.json()] == ["kai"]


async def test_list_skill_filter(client):
    await client.post("/agents/register", json=PAYLOAD, headers=AUTH_HEADERS)
    await client.post(
        "/agents/register",
        json={**PAYLOAD, "id": "calus", "skills": ["data_analysis"]},
        headers=AUTH_HEADERS,
    )

    analysts = await client.get("/agents", params={"skill": "data_analysis"})
    assert [a["id"] for a in analysts.json()] == ["calus"]

    reviewers = await client.get("/agents", params={"skill": "code_review"})
    assert [a["id"] for a in reviewers.json()] == ["kai"]


async def test_deregister(client):
    await client.post("/agents/register", json=PAYLOAD, headers=AUTH_HEADERS)

    resp = await client.delete("/agents/kai", headers=AUTH_HEADERS)
    assert resp.status_code == 200
    assert resp.json()["status"] == "ok"

    listed = await client.get("/agents")
    assert listed.json() == []


async def test_deregister_missing_returns_404(client):
    resp = await client.delete("/agents/nope", headers=AUTH_HEADERS)
    assert resp.status_code == 404


async def test_deregister_requires_token(client):
    resp = await client.delete("/agents/kai")
    assert resp.status_code == 401
