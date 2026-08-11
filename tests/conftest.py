import os
import sys
from pathlib import Path

# Make project root importable regardless of CWD
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy import text
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

# Point the app at a dedicated test database (never the dev DB).
TEST_DB_NAME = "a2a_registry_test"
TEST_DB_URL = f"postgresql+asyncpg://postgres:7400@127.0.0.1:5432/{TEST_DB_NAME}"
ADMIN_DB_URL = TEST_DB_URL.replace(f"/{TEST_DB_NAME}", "/postgres")

os.environ["DATABASE_URL"] = TEST_DB_URL

from registry.database import get_db  # noqa: E402
from registry.models import Base  # noqa: E402

import main as app_module  # noqa: E402


@pytest_asyncio.fixture(scope="session")
async def engine():
    """Create the test database + tables once per session."""
    admin_engine = create_async_engine(ADMIN_DB_URL, isolation_level="AUTOCOMMIT")
    async with admin_engine.connect() as conn:
        exists = await conn.execute(
            text("SELECT 1 FROM pg_database WHERE datname = :name"),
            {"name": TEST_DB_NAME},
        )
        if not exists.scalar():
            await conn.execute(text(f'CREATE DATABASE "{TEST_DB_NAME}"'))
    await admin_engine.dispose()

    eng = create_async_engine(TEST_DB_URL)
    async with eng.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    yield eng
    async with eng.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
    await eng.dispose()


@pytest_asyncio.fixture
async def session_factory(engine):
    yield async_sessionmaker(bind=engine, expire_on_commit=False)


@pytest_asyncio.fixture
async def db_session(session_factory):
    async with session_factory() as session:
        yield session


@pytest_asyncio.fixture(autouse=True)
async def clean_table(engine):
    """Truncate the agents table before each test."""
    async with engine.begin() as conn:
        await conn.execute(text("TRUNCATE TABLE agents"))
    yield


@pytest_asyncio.fixture
async def client(session_factory):
    """FastAPI app over an in-process ASGI transport, with test DB sessions."""

    async def override_get_db():
        async with session_factory() as session:
            yield session

    app_module.app.dependency_overrides[get_db] = override_get_db
    transport = ASGITransport(app=app_module.app)
    async with AsyncClient(transport=transport, base_url="http://test") as c:
        yield c
    app_module.app.dependency_overrides.clear()
