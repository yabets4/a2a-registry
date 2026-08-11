import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from registry.database import init_db
from registry.router import router as agents_router

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(name)-25s | %(levelname)-7s | %(message)s",
)
logger = logging.getLogger("registry")


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Startup/shutdown lifecycle."""
    logger.info("Initializing database tables...")
    await init_db()
    logger.info("Registry server ready.")
    yield
    logger.info("Registry server shutting down.")


app = FastAPI(
    title="A2A Agent Registry",
    description="Lightweight registry for A2A agent discovery — register, discover via WebSocket push, track liveness.",
    version="1.0.0",
    lifespan=lifespan,
)

# CORS — allow all origins for dev
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Mount the agents router (REST + WS)
app.include_router(agents_router)


@app.get("/health")
def health():
    """Health check endpoint."""
    return {"status": "healthy", "service": "a2a-registry"}
