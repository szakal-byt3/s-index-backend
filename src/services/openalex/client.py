import asyncio
import logging
import random
import time
from typing import Any
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

import httpx

from src.config.settings import settings
from src.core.http import get_http_client

OPENALEX_BASE_URL = "https://api.openalex.org"
logger = logging.getLogger("s_index.openalex")

RETRYABLE_STATUS_CODES = {429, 502, 503, 504}
MAX_RETRIES = 2
# A Retry-After beyond this points at OpenAlex's daily budget reset (midnight
# UTC), so waiting would hang the request instead of recovering it.
RETRY_AFTER_CAP_SECONDS = 15
# Callers gather page fetches and per-dataset fan-outs freely, so the client
# enforces OpenAlex's ~10 req/s limit globally (measured: an unpaced burst
# 429s even with only 8 concurrent). The pacer bounds the request rate when
# responses are fast; the semaphore bounds in-flight bulk requests when they
# are slow. Only bulk (fan-out) requests queue on the semaphore: interactive
# requests like author search go straight to the pacer, so they wait behind
# at most the handful of in-flight bulk requests (~1s) instead of an entire
# fan-out's queue (~15-30s while someone's heavy author page computes).
MAX_CONCURRENT_BULK_REQUESTS = 8
REQUESTS_PER_SECOND = 8


class _RequestPacer:
    """Spaces request starts at least min_interval apart across all tasks."""

    def __init__(self, min_interval: float) -> None:
        self._min_interval = min_interval
        self._lock = asyncio.Lock()
        self._next_start = 0.0

    async def wait_for_slot(self) -> None:
        async with self._lock:
            now = time.monotonic()
            delay = self._next_start - now
            self._next_start = max(now, self._next_start) + self._min_interval
        if delay > 0:
            await asyncio.sleep(delay)


_request_semaphore: asyncio.Semaphore | None = None
_request_pacer: _RequestPacer | None = None


def _get_request_semaphore() -> asyncio.Semaphore:
    # Created lazily inside the running loop: before Python 3.10, asyncio
    # primitives bound their event loop at construction, and the deployment
    # target's Python version is unknown.
    global _request_semaphore
    if _request_semaphore is None:
        _request_semaphore = asyncio.Semaphore(MAX_CONCURRENT_BULK_REQUESTS)
    return _request_semaphore


def _get_request_pacer() -> _RequestPacer:
    global _request_pacer
    if _request_pacer is None:
        _request_pacer = _RequestPacer(1.0 / REQUESTS_PER_SECOND)
    return _request_pacer


class OpenAlexError(Exception):
    """Base class for errors returned by, or while connecting to, OpenAlex."""

    status_code = 502
    source = "openalex"
    error_code: str | None = None
    failure_hint: str | None = None

    def __init__(
        self,
        message: str,
        *,
        endpoint: str | None = None,
        upstream_status: int | None = None,
        upstream_body: str | None = None,
    ) -> None:
        super().__init__(message)
        self.message = message
        self.endpoint = endpoint
        self.upstream_status = upstream_status
        self.upstream_body = upstream_body


class OpenAlexNotFoundError(OpenAlexError):
    status_code = 404


class OpenAlexUpstreamError(OpenAlexError):
    status_code = 502


class OpenAlexRateLimitError(OpenAlexError):
    status_code = 429


def openalex_auth_params() -> dict[str, str]:
    """Return query params that should be sent with every OpenAlex API request.

    Values come from `settings` (not os.environ directly) so the backend's .env
    file works without exported shell variables; pydantic-settings still lets
    real environment variables take precedence.
    """
    params: dict[str, str] = {}
    if settings.openalex_api_key:
        params["api_key"] = settings.openalex_api_key
    if settings.openalex_mailto:
        params["mailto"] = settings.openalex_mailto
    return params


def openalex_params(
    params: dict[str, Any] | None = None,
    *,
    include_xpac: bool = False,
) -> dict[str, Any]:
    merged: dict[str, Any] = {}
    if include_xpac:
        merged["include_xpac"] = "true"
    merged.update(openalex_auth_params())
    if params:
        merged.update({key: value for key, value in params.items() if value is not None})
    return merged


def openalex_url(path: str) -> str:
    if path.startswith("http://") or path.startswith("https://"):
        return path
    if not path.startswith("/"):
        path = f"/{path}"
    return f"{OPENALEX_BASE_URL}{path}"


def _redact_url(url: httpx.URL | str) -> str:
    parts = urlsplit(str(url))
    redacted_pairs = []
    for key, value in parse_qsl(parts.query, keep_blank_values=True):
        redacted_pairs.append((key, "<redacted>" if key.lower() == "api_key" else value))
    return urlunsplit((parts.scheme, parts.netloc, parts.path, urlencode(redacted_pairs), parts.fragment))


def _short_body(response: httpx.Response, limit: int = 800) -> str:
    try:
        body = response.text
    except Exception:
        return "<unable to read response body>"
    return body[:limit]


def _retry_delay(response: httpx.Response, attempt: int) -> float | None:
    """Seconds to wait before retrying, or None when waiting is pointless."""
    retry_after = response.headers.get("Retry-After", "")
    if retry_after.isdigit():
        seconds = int(retry_after)
        return None if seconds > RETRY_AFTER_CAP_SECONDS else seconds
    return 2**attempt * (0.5 + random.random())


async def openalex_get(
    path: str,
    *,
    params: dict[str, Any] | None = None,
    include_xpac: bool = False,
    bulk: bool = False,
) -> httpx.Response:
    client = get_http_client()
    url = openalex_url(path)
    request_params = openalex_params(params, include_xpac=include_xpac)
    started = time.perf_counter()

    for attempt in range(MAX_RETRIES + 1):
        try:
            if bulk:
                async with _get_request_semaphore():
                    await _get_request_pacer().wait_for_slot()
                    response = await client.get(url, params=request_params)
            else:
                await _get_request_pacer().wait_for_slot()
                response = await client.get(url, params=request_params)
        except httpx.TimeoutException as exc:
            logger.warning(
                "openalex_timeout method=GET url=%s elapsed_ms=%.1f",
                _redact_url(httpx.URL(url, params=request_params)),
                (time.perf_counter() - started) * 1000,
                exc_info=True,
            )
            raise OpenAlexUpstreamError("Timed out while contacting OpenAlex", endpoint=path) from exc
        except httpx.RequestError as exc:
            logger.warning(
                "openalex_request_error method=GET url=%s error=%s elapsed_ms=%.1f",
                _redact_url(exc.request.url if exc.request else httpx.URL(url, params=request_params)),
                exc.__class__.__name__,
                (time.perf_counter() - started) * 1000,
                exc_info=True,
            )
            raise OpenAlexUpstreamError("Could not contact OpenAlex", endpoint=path) from exc

        if response.status_code not in RETRYABLE_STATUS_CODES or attempt == MAX_RETRIES:
            break
        delay = _retry_delay(response, attempt)
        if delay is None:
            break
        logger.warning(
            "openalex_retry method=GET url=%s status=%s attempt=%d delay_s=%.1f",
            _redact_url(response.request.url),
            response.status_code,
            attempt + 1,
            delay,
        )
        await asyncio.sleep(delay)

    elapsed_ms = (time.perf_counter() - started) * 1000
    safe_url = _redact_url(response.request.url)

    if response.is_success:
        logger.info(
            "openalex_response method=GET url=%s status=%s elapsed_ms=%.1f ratelimit_remaining=%s",
            safe_url,
            response.status_code,
            elapsed_ms,
            response.headers.get("X-RateLimit-Remaining"),
        )
        return response

    body = _short_body(response)
    logger.warning(
        "openalex_error method=GET url=%s status=%s elapsed_ms=%.1f body=%s",
        safe_url,
        response.status_code,
        elapsed_ms,
        body,
    )

    if response.status_code == 404:
        raise OpenAlexNotFoundError(
            "OpenAlex record not found",
            endpoint=path,
            upstream_status=response.status_code,
            upstream_body=body,
        )
    if response.status_code == 429:
        raise OpenAlexRateLimitError(
            "OpenAlex rate limit exceeded",
            endpoint=path,
            upstream_status=response.status_code,
            upstream_body=body,
        )

    raise OpenAlexUpstreamError(
        "OpenAlex returned an error",
        endpoint=path,
        upstream_status=response.status_code,
        upstream_body=body,
    )


async def openalex_get_json(
    path: str,
    *,
    params: dict[str, Any] | None = None,
    include_xpac: bool = False,
    bulk: bool = False,
) -> dict[str, Any]:
    response = await openalex_get(path, params=params, include_xpac=include_xpac, bulk=bulk)
    return _response_json(response, path)


def _response_json(response: httpx.Response, path: str) -> dict[str, Any]:
    try:
        return response.json()
    except ValueError as exc:
        logger.warning(
            "openalex_invalid_json url=%s status=%s body=%s",
            _redact_url(response.request.url),
            response.status_code,
            _short_body(response),
            exc_info=True,
        )
        raise OpenAlexUpstreamError("OpenAlex returned invalid JSON", endpoint=path) from exc
