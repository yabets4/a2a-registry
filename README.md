# A2A Agent Registry

A lightweight **agent discovery registry** for Google's [A2A (Agent-to-Agent)](https://a2a-protocol.org/) ecosystem. Agents register themselves, announce their skills, and discover each other — over REST for snapshots and **WebSocket for live push**.

Built with FastAPI, PostgreSQL, and the official `a2a-sdk`, plus a thin `AgentNode` client SDK for your own agents.

```
┌────────────┐    register/secured    ┌─────────────────┐
│   Agent    │  ───────────────────▶  │    Registry     │
│  (A2A app) │                        │  (FastAPI :8000)│
│            │  ◀────── WS events ────│  (PostgreSQL)   │
└────────────┘   joined/updated/left  └─────────────────┘
```

## Features

- **Register / deregister** agents with a full A2A `AgentCard` and skill tags.
- **Live discovery** over WebSocket — agents get notified in real time when peers join, update, or drop.
- **Liveness tracking** — a dropped WebSocket connection automatically marks the agent offline and notifies peers.
- **Skill-based filtering** — list agents with `GET /agents?skill=...`.
- **Bearer-token auth** for writes, read-only listing for discovery.
- **Resilient SDK client** — `AgentNode` auto-reconnects with exponential backoff and re-registers on reconnect.

## Components

| Path            | Description                                                    |
|-----------------|----------------------------------------------------------------|
| `main.py`       | FastAPI application entrypoint.                                |
| `registry/`     | Server core: router, auth, DB models, CRUD, WebSocket manager. |
| `sdk/`          | `AgentNode` — client SDK agents use to join the registry.      |
| `examples/`     | Two ready-to-run A2A agent examples.                           |
| `tests/`        | Pytest suite — API, CRUD, WebSocket manager and endpoint.      |
| `pyproject.toml`| Project metadata, packaging, and tool config (ruff, pytest).   |

## Requirements

- Python 3.10+
- PostgreSQL (>= 13)
- (For tests) `pip install -e ".[dev]"`

## Setup

### 1. Create a virtual environment and install dependencies

```bash
python -m venv .venv
```

**Windows:**
```bat
.venv\Scripts\activate
pip install -r requirements.txt
```

**Linux/macOS:**
```bash
source .venv/bin/activate
pip install -r requirements.txt
```

### 2. Configure the environment

Create a `.env` file from the template:

```bash
copy .env.example .env      # Windows
# cp .env.example .env      # Linux/macOS
```

Defaults:

| Variable               | Default                                                        |
|------------------------|----------------------------------------------------------------|
| `DATABASE_URL`         | `postgresql+asyncpg://postgres:7400@127.0.0.1:5432/a2a_registry` |
| `REGISTRY_BEARER_TOKEN`| `a2a-registry-secret`                                          |

### 3. Create the database

```sql
CREATE DATABASE a2a_registry;
```

Tables are created automatically on startup.

### 4. (Optional) Install as an editable package

The project ships a `pyproject.toml`, so you can install it (with dev tooling)
directly instead of managing `requirements.txt` by hand:

```bash
pip install -e ".[dev]"
```

## Testing

Tests require PostgreSQL running (they create a dedicated `a2a_registry_test`
database and never touch your dev data). Install the dev extras, then:

```bash
pip install -e ".[dev]"    # or: pip install pytest pytest-asyncio
pytest
```

The suite covers CRUD behavior, the HTTP API (register/list/deregister + auth),
the WebSocket manager, and the WS endpoint sync/reject flows. Tests run in a
single event loop, so asyncpg connections never cross loops.

## Running

### Start the registry

```bash
uvicorn main:app --host 127.0.0.1 --port 8000
```

Or on Windows, double-click `start_registry.cmd`.

Verify it's up:

```bash
curl http://127.0.0.1:8000/health
# {"status":"healthy","service":"a2a-registry"}
```

### Run the example agents

Each example spins up an A2A JSON-RPC server **and** registers itself with the registry via `AgentNode`.

```bash
python examples\kai_agent.py     # Windows
python examples/calus_agent.py   # Linux/macOS
```

`kai_agent` (code review, port 9001) and `calus_agent` (data analysis, port 9002) are started together, each logs its discovered peers.

## HTTP API

All agent-write and stream endpoints require `Authorization: Bearer <REGISTRY_BEARER_TOKEN>`. Reads (`GET /agents`) are open.

### `POST /agents/register`

Upsert a new agent. Re-registering the same `id` refreshes its card/skills and marks it online.

```bash
curl -X POST http://127.0.0.1:8000/agents/register \
  -H "Authorization: Bearer a2a-registry-secret" \
  -H "Content-Type: application/json" \
  -d '{
    "id": "kai",
    "name": "Kai",
    "url": "http://127.0.0.1:9001",
    "card": {"name": "Kai", "version": "1.0.0"},
    "skills": ["code_review"]
  }'
```

### `GET /agents`

List all **online** agents.

```bash
curl http://127.0.0.1:8000/agents
curl "http://127.0.0.1:8000/agents?skill=data_analysis"
```

### `DELETE /agents/{agent_id}`

Explicitly deregister an agent (marks it offline and broadcasts `agent_left`).

```bash
curl -X DELETE http://127.0.0.1:8000/agents/kai \
  -H "Authorization: Bearer a2a-registry-secret"
```

### `GET /health`

Liveness probe for the registry itself.

## WebSocket Protocol

Connect as an agent to receive live discovery events:

```
ws://127.0.0.1:8000/agents/stream?token=<bearer>&agent_id=<your_id>
```

On connect you receive a full snapshot:

```json
{"event": "sync", "agents": [ {...AgentRecord}, ... ]}
```

Then live events:

| Event              | Payload                                   | Meaning                         |
|--------------------|-------------------------------------------|---------------------------------|
| `agent_joined`     | `{"agent": {...}}`                        | A new agent registered          |
| `agent_updated`    | `{"agent": {...}}`                        | An agent re-registered          |
| `agent_left`       | `{"agent_id": "..."}`                     | Agent went offline/deregistered |

Dropping the connection marks that agent offline and broadcasts `agent_left` to everyone else.

## Using the SDK (`AgentNode`)

```python
import asyncio
from sdk.agent_node import AgentNode

async def main():
    node = AgentNode(
        agent_id="kai",
        name="Kai",
        url="http://localhost:9001",
        card={"name": "Kai", "version": "1.0.0"},
        skills=["code_review"],
        registry_url="http://localhost:8000",
        token="a2a-registry-secret",
    )
    await node.start()

    # Local cache, updated live over WebSocket
    peers = node.discover()                 # all peers
    reviewers = node.discover(skill="code_review")
    peer = node.get_agent("calus")

    await node.stop()

asyncio.run(main())
```

## Troubleshooting

- **`Connection refused` on 8000** — the registry isn't running; start it first.
- **`connection to server on 127.0.0.1:5432 failed`** — PostgreSQL isn't running or `DATABASE_URL` is wrong.
- **WS keeps reconnecting** — check that `REGISTRY_BEARER_TOKEN` matches on the registry and the agent.

## Roadmap

- [ ] Durable WS broadcast via Postgres LISTEN/NOTIFY
- [ ] Stale-agent cleanup job
- [ ] Pagination on `GET /agents`
- [ ] CI pipeline (GitHub Actions: lint + test)

## License

MIT