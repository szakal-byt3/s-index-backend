import asyncio
import json
import logging
import random
import time
from collections import OrderedDict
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
CACHE_MAX_BYTES = 100 * 1024 * 1024


class OpenAlexError(Exception):
    """Base class for errors returned by, or while connecting to, OpenAlex."""

    status_code = 502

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


class _ResponseCache:
    """TTL cache of raw OpenAlex response bodies, bounded by total size."""

    def __init__(self, max_bytes: int) -> None:
        self._entries: OrderedDict[tuple, tuple[float, str, int]] = OrderedDict()
        self._max_bytes = max_bytes
        self._total_bytes = 0

    def get(self, key: tuple) -> str | None:
        entry = self._entries.get(key)
        if entry is None:
            return None
        expires_at, body, _size = entry
        if time.monotonic() >= expires_at:
            self._remove(key)
            return None
        return body

    def put(self, key: tuple, body: str, ttl_seconds: float) -> None:
        if key in self._entries:
            self._remove(key)
        size = len(body.encode("utf-8"))
        self._entries[key] = (time.monotonic() + ttl_seconds, body, size)
        self._total_bytes += size
        while self._total_bytes > self._max_bytes and self._entries:
            self._remove(next(iter(self._entries)))

    def _remove(self, key: tuple) -> None:
        _expires_at, _body, size = self._entries.pop(key)
        self._total_bytes -= size


_response_cache = _ResponseCache(CACHE_MAX_BYTES)
_inflight: dict[tuple, asyncio.Task[str]] = {}


def _cache_key(path: str, params: dict[str, Any] | None, include_xpac: bool) -> tuple:
    items = tuple(sorted((key, str(value)) for key, value in (params or {}).items() if value is not None))
    return (path, items, include_xpac)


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
) -> httpx.Response:
    client = get_http_client()
    url = openalex_url(path)
    request_params = openalex_params(params, include_xpac=include_xpac)
    started = time.perf_counter()

    for attempt in range(MAX_RETRIES + 1):
        try:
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
    cache: bool = True,
) -> dict[str, Any]:
    if not cache:
        response = await openalex_get(path, params=params, include_xpac=include_xpac)
        return _response_json(response, path)

    key = _cache_key(path, params, include_xpac)
    body = _response_cache.get(key)
    if body is None:
        task = _inflight.get(key)
        if task is None:
            # Single-flight: concurrent identical requests share one fetch.
            task = asyncio.ensure_future(_fetch_and_cache(key, path, params, include_xpac))
            _inflight[key] = task
            task.add_done_callback(lambda _task: _inflight.pop(key, None))
        # Shield: a timed-out/disconnected caller must not cancel the shared
        # fetch out from under the other requests awaiting it.
        body = await asyncio.shield(task)
    # Parse per caller so nobody mutates a shared cached object.
    return json.loads(body)


async def _fetch_and_cache(
    key: tuple,
    path: str,
    params: dict[str, Any] | None,
    include_xpac: bool,
) -> str:
    response = await openalex_get(path, params=params, include_xpac=include_xpac)
    _response_json(response, path)  # validate before caching
    _response_cache.put(key, response.text, settings.openalex_cache_ttl_seconds)
    return response.text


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
