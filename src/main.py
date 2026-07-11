from contextlib import asynccontextmanager
import logging
import os
import time
import uuid

import httpx
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from src.api.routes import health
from src.api.routes.openalex import authors, sampling, s_index, works
from src.core.http import set_http_client
from src.services.openalex.client import (
    OpenAlexError,
    OpenAlexNotFoundError,
    OpenAlexRateLimitError,
    OpenAlexUpstreamError,
)


logging.basicConfig(
    level=os.getenv("LOG_LEVEL", "INFO").upper(),
    format="%(asctime)s %(levelname)s %(name)s %(message)s",
)
logger = logging.getLogger("s_index.api")


def _allowed_origins() -> list[str]:
    raw = os.getenv("FRONTEND_ORIGINS")
    if raw:
        return [origin.strip() for origin in raw.split(",") if origin.strip()]
    return [
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "http://localhost:4173",
        "http://127.0.0.1:4173",
    ]


@asynccontextmanager
async def lifespan(app: FastAPI):
    client = httpx.AsyncClient(timeout=30.0)
    set_http_client(client)
    logger.info(
        "startup openalex_api_key_configured=%s openalex_mailto_configured=%s",
        bool(os.getenv("OPENALEX_API_KEY")),
        bool(os.getenv("OPENALEX_MAILTO") or os.getenv("OPENALEX_EMAIL")),
    )
    yield
    await client.aclose()


app = FastAPI(title="S-Index API", lifespan=lifespan)


@app.middleware("http")
async def request_logging_middleware(request: Request, call_next):
    request_id = request.headers.get("x-request-id") or getattr(request.state, "request_id", None) or str(uuid.uuid4())
    request.state.request_id = request_id
    started = time.perf_counter()
    logger.info(
        "request_start request_id=%s method=%s path=%s query=%s client=%s",
        request_id,
        request.method,
        request.url.path,
        request.url.query,
        request.client.host if request.client else None,
    )

    try:
        response = await call_next(request)
    except Exception:
        logger.exception(
            "request_exception request_id=%s method=%s path=%s elapsed_ms=%.1f",
            request_id,
            request.method,
            request.url.path,
            (time.perf_counter() - started) * 1000,
        )
        raise

    elapsed_ms = (time.perf_counter() - started) * 1000
    response.headers["X-Request-ID"] = request_id
    logger.info(
        "request_end request_id=%s method=%s path=%s status=%s elapsed_ms=%.1f",
        request_id,
        request.method,
        request.url.path,
        response.status_code,
        elapsed_ms,
    )
    return response


def _openalex_failure_hint(exc: OpenAlexError) -> str | None:
    if exc.upstream_status == 400:
        return "OpenAlex rejected the request parameters; this is usually a backend query/field issue."
    if exc.upstream_status == 429:
        return "OpenAlex rate limited the request. Configure OPENALEX_API_KEY or retry later."
    if exc.upstream_status and exc.upstream_status >= 500:
        return "OpenAlex returned a server-side error."
    return None


def _openalex_error_content(request: Request, exc: OpenAlexError) -> dict:
    request_id = getattr(request.state, "request_id", None)
    content = {
        "detail": exc.message,
        "source": "openalex",
        "upstream_status": exc.upstream_status,
        "endpoint": exc.endpoint,
        "request_id": request_id,
        "failure_hint": _openalex_failure_hint(exc),
    }
    if exc.upstream_body:
        # This is intentionally included in the API response so browser DevTools
        # can show the exact OpenAlex diagnostic without needing server access.
        # API keys are only sent as query params and are redacted from URL logs.
        content["upstream_body"] = exc.upstream_body
    return content


@app.exception_handler(OpenAlexNotFoundError)
async def openalex_not_found_handler(request: Request, exc: OpenAlexNotFoundError):
    return JSONResponse(status_code=404, content=_openalex_error_content(request, exc))


@app.exception_handler(OpenAlexRateLimitError)
async def openalex_rate_limit_handler(request: Request, exc: OpenAlexRateLimitError):
    return JSONResponse(status_code=429, content=_openalex_error_content(request, exc))


@app.exception_handler(OpenAlexUpstreamError)
async def openalex_upstream_handler(request: Request, exc: OpenAlexUpstreamError):
    request_id = getattr(request.state, "request_id", None)
    logger.warning(
        "openalex_upstream_failure request_id=%s endpoint=%s upstream_status=%s body=%s",
        request_id,
        exc.endpoint,
        exc.upstream_status,
        exc.upstream_body,
    )
    return JSONResponse(status_code=502, content=_openalex_error_content(request, exc))


@app.exception_handler(OpenAlexError)
async def openalex_error_handler(request: Request, exc: OpenAlexError):
    return JSONResponse(status_code=exc.status_code, content=_openalex_error_content(request, exc))


@app.exception_handler(RequestValidationError)
async def validation_error_handler(request: Request, exc: RequestValidationError):
    request_id = getattr(request.state, "request_id", None)
    logger.warning(
        "request_validation_error request_id=%s method=%s path=%s errors=%s",
        request_id,
        request.method,
        request.url.path,
        exc.errors(),
    )
    return JSONResponse(
        status_code=422,
        content={
            "detail": exc.errors(),
            "source": "s-index-api",
            "request_id": request_id,
            "failure_hint": "The request did not match the backend route/query schema.",
        },
    )


@app.exception_handler(Exception)
async def unhandled_exception_handler(request: Request, exc: Exception):
    request_id = getattr(request.state, "request_id", None)
    logger.exception(
        "unhandled_exception request_id=%s method=%s path=%s",
        request_id,
        request.method,
        request.url.path,
    )
    return JSONResponse(
        status_code=500,
        content={
            "detail": "The S-Index backend encountered an unexpected error.",
            "source": "s-index-api",
            "request_id": request_id,
            "failure_hint": "This is likely an application-side error. Check the backend logs for the matching request_id.",
        },
    )


app.add_middleware(
    CORSMiddleware,
    allow_origins=_allowed_origins(),
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(health.router)
app.include_router(authors.router, prefix="/api/openalex", tags=["OpenAlex Authors"])
app.include_router(works.router, prefix="/api/openalex", tags=["OpenAlex Works"])
app.include_router(sampling.router, prefix="/api/openalex", tags=["OpenAlex Sampling"])
app.include_router(s_index.router, prefix="/api/openalex", tags=["OpenAlex S-Index"])
