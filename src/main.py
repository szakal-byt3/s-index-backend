from contextlib import asynccontextmanager

import httpx
from fastapi import FastAPI

from src.api.routes import health
from src.api.routes.openalex import authors, sampling, s_index, works
from src.core.http import set_http_client


@asynccontextmanager
async def lifespan(app: FastAPI):
    client = httpx.AsyncClient(timeout=30.0)
    set_http_client(client)
    yield
    await client.aclose()


app = FastAPI(title="S-Index API", lifespan=lifespan)

app.include_router(health.router)
app.include_router(authors.router, prefix="/api/openalex", tags=["OpenAlex Authors"])
app.include_router(works.router, prefix="/api/openalex", tags=["OpenAlex Works"])
app.include_router(sampling.router, prefix="/api/openalex", tags=["OpenAlex Sampling"])
app.include_router(s_index.router, prefix="/api/openalex", tags=["OpenAlex S-Index"])
