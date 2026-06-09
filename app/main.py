import logging
import time
from contextlib import asynccontextmanager
from fastapi import Depends, FastAPI, Request
from app.agent_service import AgentService

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s.%(msecs)03d  %(threadName)-22s | %(message)s",
    datefmt="%H:%M:%S",
)
logger = logging.getLogger("app")

@asynccontextmanager
async def lifespan(app: FastAPI):
    app.state.agent = AgentService(max_workers=16)
    logger.info("startup: AgentService gotowy")
    yield
    logger.info("shutdown: zamykam AgentService")
    app.state.agent.shutdown()

app = FastAPI(title="Pulapka Event Loopa", lifespan=lifespan)

def get_agent(request: Request) -> AgentService:
    return request.app.state.agent

@app.get("/ping")
async def ping() -> dict[str, object]:
    return {"ping": "pong", "ts": time.time()}

@app.get("/heavy-blocking")
async def heavy_blocking() -> dict[str, object]:
    """[ZLE] async def + synchroniczny time.sleep -> BLOKUJE event loop."""
    logger.warning("[BAD] sync work in event loop - server will hang 5s")
    time.sleep(5)
    return {"mode": "blocking-on-event-loop"}

@app.get("/heavy-good")
async def heavy_good(agent: AgentService = Depends(get_agent)) -> dict[str, object]:
    """[DOBRZE] async def + ThreadPoolExecutor. Event loop wolny."""
    result = await agent.ainvoke_graph("hello")
    return {"mode": "thread-pool-executor", **result}

@app.get("/heavy-cpu")
async def heavy_cpu(
    iterations: int = 10_000_000,
    agent: AgentService = Depends(get_agent),
) -> dict[str, object]:
    """[GIL DEMO] Pure-Python CPU burn w ThreadPoolExecutor."""
    result = await agent.acpu_burn(iterations)
    return {"mode": "cpu-burn-pure-python", **result}