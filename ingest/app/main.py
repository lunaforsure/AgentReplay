from __future__ import annotations

import math
from contextlib import asynccontextmanager
from typing import AsyncIterator

from fastapi import FastAPI, Request
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from . import models  
from .config import get_settings
from .db import Base, engine
from .limits import BodySizeLimitMiddleware
from .routers import account, activity, auth_events, evidence, govern, regression, runs, spans, usage


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    settings = get_settings()
    if settings.environment == "development":

        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
    yield


def create_app() -> FastAPI:
    app = FastAPI(title="AgentReplay Ingest API", version="0.1.0", lifespan=lifespan)

    @app.exception_handler(RequestValidationError)
    async def validation_exception_handler(
        _request: Request, exc: RequestValidationError
    ) -> JSONResponse:
        # Python's json.loads accepts NaN/Infinity by default; Starlette's
        # JSONResponse rejects non-finite floats when rendering error["input"].
        detail = jsonable_encoder(
            exc.errors(),
            custom_encoder={float: lambda v: v if math.isfinite(v) else str(v)},
        )
        return JSONResponse(status_code=422, content={"detail": detail})

    settings = get_settings()
    app.add_middleware(BodySizeLimitMiddleware, max_bytes=settings.max_request_bytes)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    app.include_router(account.router)
    app.include_router(spans.router)
    app.include_router(runs.router)
    app.include_router(activity.router)
    app.include_router(regression.router)
    app.include_router(auth_events.router)
    app.include_router(usage.router)
    app.include_router(govern.router)
    app.include_router(evidence.router)

    @app.get("/healthz", tags=["meta"])
    async def healthz() -> dict:
        return {"status": "ok"}

    return app


app = create_app()
