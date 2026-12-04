from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.db.session import engine
from app.routers import api_router
from config import config, logger


@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info("App starting")
    yield
    await engine.dispose()
    logger.info("App stopping")


app = FastAPI(
    title=config.APP_NAME,
    description="Backend for the Integraate Innovations AI agent assignment",
    version="0.1.0",
    lifespan=lifespan,
    debug=config.DEBUG,
    docs_url="/docs",
    redoc_url="/redoc",
    openapi_url="/openapi.json",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=config.CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(api_router)


@app.get("/")
async def root():
    return {"message": config.APP_NAME, "docs": "/docs"}
