import logging
import time
import uuid
from contextlib import asynccontextmanager

import httpx
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from src.api.routes import health
from src.api.routes.openalex import authors, s_index, sampling, works
from src.config.settings import settings
from src.core.http import set_http_client
from src.services.openalex.client import (
    OpenAlexError,
    OpenAlexNotFoundError,
    OpenAlexRateLimitError,
    OpenAlexUpstreamError,
)

logging.basicConfig(
    level=settings.log_level.upper(),
    format="%(asctime)s %(levelname)s %(name)s %(message)s",
)
logger = logging.getLogger("s_index.api")


@asynccontextmanager
async def lifespan(app: FastAPI):
    client = httpx.AsyncClient(timeout=30.0)
    set_http_client(client)
    logger.info(
        "startup openalex_api_key_configured=%s openalex_mailto_configured=%s",
        bool(settings.openalex_api_key),
        bool(settings.openalex_mailto),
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
        return "OpenAlex daily budget or burst limit hit; retry shortly."
    if exc.upstream_status and exc.upstream_status >= 500:
        return "OpenAlex returned a server-side error."
    return None


def _openalex_error_content(request: Request, exc: OpenAlexError) -> dict:
    request_id = getattr(request.state, "request_id", None)
    content = {
        "detail": exc.message,
        "source": exc.source,
        "upstream_status": exc.upstream_status,
        "endpoint": exc.endpoint,
        "request_id": request_id,
        "failure_hint": exc.failure_hint or _openalex_failure_hint(exc),
    }
    if exc.error_code:
        content["code"] = exc.error_code
    for field in ("total_count", "max_results"):
        value = getattr(exc, field, None)
        if value is not None:
            content[field] = value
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
    allow_origins=settings.allowed_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(health.router)
app.include_router(works.router, prefix="/api/openalex", tags=["OpenAlex Works"])
app.include_router(sampling.router, prefix="/api/openalex", tags=["OpenAlex Sampling"])
app.include_router(s_index.router, prefix="/api/openalex", tags=["OpenAlex S-Index"])
# The authors router must stay last: its /id/{openalex_id:path} and
# /orcid/{orcid:path} catch-alls match slashes, so any router registered after
# it would have routes like /id/{id}/s-index swallowed by the author lookup.
app.include_router(authors.router, prefix="/api/openalex", tags=["OpenAlex Authors"])
