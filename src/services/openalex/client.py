import logging
import os
import time
from typing import Any
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

import httpx

from src.core.http import get_http_client

OPENALEX_BASE_URL = "https://api.openalex.org"
logger = logging.getLogger("s_index.openalex")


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


def _env(name: str) -> str | None:
    value = os.getenv(name)
    return value.strip() if value and value.strip() else None


def openalex_auth_params() -> dict[str, str]:
    """Return query params that should be sent with every OpenAlex API request.

    OpenAlex accepts API keys as an `api_key` query parameter. `mailto` remains
    useful for identifying the application/contact and keeps older polite-pool
    setups working for teams that already configured an email address.
    """
    params: dict[str, str] = {}
    api_key = _env("OPENALEX_API_KEY")
    mailto = _env("OPENALEX_MAILTO") or _env("OPENALEX_EMAIL")

    if api_key:
        params["api_key"] = api_key
    if mailto:
        params["mailto"] = mailto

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

    elapsed_ms = (time.perf_counter() - started) * 1000
    safe_url = _redact_url(response.request.url)

    if response.is_success:
        logger.info(
            "openalex_response method=GET url=%s status=%s elapsed_ms=%.1f",
            safe_url,
            response.status_code,
            elapsed_ms,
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
) -> dict[str, Any]:
    response = await openalex_get(path, params=params, include_xpac=include_xpac)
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
