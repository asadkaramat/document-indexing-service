import logging
import sys
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from contextlib import asynccontextmanager
from pythonjsonlogger import jsonlogger
from prometheus_fastapi_instrumentator import Instrumentator
from app.database import get_pool, close_pool
from app.routes import auth, users, tenants


def _configure_logging():
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(jsonlogger.JsonFormatter(
        "%(asctime)s %(levelname)s %(name)s %(message)s"
    ))
    root = logging.getLogger()
    root.handlers = [handler]
    root.setLevel(logging.INFO)


_configure_logging()
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info("auth-service starting", extra={"service": "auth-service"})
    await get_pool()
    yield
    await close_pool()


app = FastAPI(title="Auth Service", lifespan=lifespan)

Instrumentator().instrument(app).expose(app, endpoint="/metrics")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth.router)
app.include_router(users.router)
app.include_router(tenants.router)


@app.get("/health")
async def health():
    return {"status": "ok"}
