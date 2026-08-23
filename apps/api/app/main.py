import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.core.config import get_settings
from app.core.logging import setup_logging
from app.routers import (
    health,
    quality_assessments,
    readiness,
    scenes,
    sites,
    sources,
    spectral_comparisons,
)

setup_logging()
logger = logging.getLogger(__name__)
settings = get_settings()


@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info("hayq-earthpulse-api starting up (environment=%s)", settings.environment)
    yield
    logger.info("hayq-earthpulse-api shutting down")


app = FastAPI(title="HAYQ EarthPulse API", version="0.1.0", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_methods=["GET"],
    allow_headers=["*"],
)
app.include_router(health.router)
app.include_router(readiness.router)
app.include_router(sites.router)
app.include_router(sources.router)
app.include_router(scenes.router)
app.include_router(quality_assessments.router)
app.include_router(spectral_comparisons.router)
