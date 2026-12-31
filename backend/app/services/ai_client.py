"""Shared OpenAI-compatible client: timeouts, error mapping and structured outputs.

Every AI feature goes through here so an upstream failure (timeout, rate limit,
provider outage, unusable output) reaches the API as a 502 with a friendly message
rather than a 500.
"""

from __future__ import annotations

import json
import logging
import time
from typing import Any

import openai
from fastapi import HTTPException, status
from openai import AsyncOpenAI
from pydantic import BaseModel

from app.core.config import settings
from app.services.ai_usage import AIDailyLimitError

log = logging.getLogger(__name__)

UPSTREAM_MESSAGE = "The AI service is not responding right now. Please try again in a moment."
UNUSABLE_MESSAGE = "The AI returned an answer we could not use. Please try again."


class AINotConfiguredError(RuntimeError):
    """No API key: endpoints answer 503."""

    def __init__(self) -> None:
        super().__init__("AI is not configured (missing OPENAI_API_KEY).")


class AIUpstreamError(RuntimeError):
    """Provider failed or produced unusable output: endpoints answer 502 with ``str(self)``."""

    def __init__(self, message: str = UPSTREAM_MESSAGE) -> None:
        super().__init__(message)


def ai_configured() -> bool:
    return bool(settings.openai_api_key and settings.openai_api_key.strip())


def make_ai_client() -> AsyncOpenAI:
    if not ai_configured():
        raise AINotConfiguredError()
    return AsyncOpenAI(
        api_key=(settings.openai_api_key or "").strip(),
        base_url=settings.openai_base_url.strip() if settings.openai_base_url else None,
        timeout=settings.ai_request_timeout_s,
        max_retries=settings.ai_max_retries,
    )


class Deadline:
    """Overall time budget for one request, kept under the hosting function limit."""

    def __init__(self, seconds: float | None = None) -> None:
        self.ends = time.monotonic() + (seconds if seconds is not None else settings.ai_total_deadline_s)

    def remaining(self) -> float:
        return self.ends - time.monotonic()

    def call_timeout(self) -> float:
        """Timeout for the next upstream call; raises once too little time is left to be useful."""
        left = self.remaining()
        if left < 3:
            raise AIUpstreamError("The AI took too long to answer. Please try again with a shorter request.")
        return min(settings.ai_request_timeout_s, left)


async def create_completion(client: AsyncOpenAI, *, deadline: Deadline | None = None, **kwargs: Any) -> Any:
    """``chat.completions.create`` with a per-call timeout; any provider error becomes AIUpstreamError."""
    timeout = deadline.call_timeout() if deadline else settings.ai_request_timeout_s
    try:
        return await client.with_options(timeout=timeout).chat.completions.create(**kwargs)
    except AIUpstreamError:
        raise
    except openai.APIError as e:
        log.warning("AI upstream error (%s): %s", type(e).__name__, str(e)[:300])
        raise AIUpstreamError() from e
    except Exception as e:  # network stack, SDK bugs: never surface as a 500
        log.warning("AI call failed (%s): %s", type(e).__name__, str(e)[:300])
        raise AIUpstreamError() from e


# Providers (or models) that rejected json_schema: skip straight to JSON mode for them afterwards.
_NO_JSON_SCHEMA: set[tuple[str, str]] = set()


def _schema_format(name: str, model_cls: type[BaseModel]) -> dict[str, Any]:
    return {
        "type": "json_schema",
        "json_schema": {"name": name, "schema": model_cls.model_json_schema(), "strict": False},
    }


async def create_json_completion(
    client: AsyncOpenAI,
    *,
    schema_name: str,
    schema: type[BaseModel],
    deadline: Deadline | None = None,
    **kwargs: Any,
) -> Any:
    """Ask for JSON matching ``schema``: structured outputs where supported, JSON mode otherwise."""
    key = (settings.openai_base_url or "openai", str(kwargs.get("model")))
    if settings.ai_structured_outputs and key not in _NO_JSON_SCHEMA:
        try:
            return await client.with_options(
                timeout=deadline.call_timeout() if deadline else settings.ai_request_timeout_s
            ).chat.completions.create(response_format=_schema_format(schema_name, schema), **kwargs)
        except openai.BadRequestError as e:
            log.info("json_schema not supported for %s, falling back to JSON mode: %s", key, str(e)[:200])
            _NO_JSON_SCHEMA.add(key)
        except openai.APIError as e:
            log.warning("AI upstream error (%s): %s", type(e).__name__, str(e)[:300])
            raise AIUpstreamError() from e
        except Exception as e:
            log.warning("AI call failed (%s): %s", type(e).__name__, str(e)[:300])
            raise AIUpstreamError() from e
    return await create_completion(client, deadline=deadline, response_format={"type": "json_object"}, **kwargs)


def parse_json_reply(completion: Any, schema: type[BaseModel]) -> Any:
    """Validate the first choice against ``schema``; unusable output raises AIUpstreamError."""
    try:
        raw = completion.choices[0].message.content or ""
    except (AttributeError, IndexError) as e:
        raise AIUpstreamError(UNUSABLE_MESSAGE) from e
    if not raw.strip():
        raise AIUpstreamError(UNUSABLE_MESSAGE)
    try:
        return schema.model_validate(json.loads(raw))
    except Exception as e:
        raise AIUpstreamError(UNUSABLE_MESSAGE) from e


def language_rule(locale: str | None) -> str:
    """Reply-language instruction shared by the one-shot features (draft, digest)."""
    loc = (locale or "").strip().lower()
    if loc.startswith("fa"):
        return "Write all human-readable text in Persian (Farsi). Keep JSON keys, ids and paths in English."
    return "Write all human-readable text in English. Keep JSON keys, ids and paths as specified."


def ai_http_error(e: Exception) -> HTTPException:
    """Map an AI failure to an HTTP error: 400 bad input, 429 daily limit, 503 not configured, 502 anything upstream."""
    if isinstance(e, ValueError):
        return HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))
    if isinstance(e, AIDailyLimitError):
        return HTTPException(status_code=status.HTTP_429_TOO_MANY_REQUESTS, detail=str(e))
    if isinstance(e, AINotConfiguredError):
        return HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(e))
    if isinstance(e, AIUpstreamError):
        return HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=str(e))
    return HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=UPSTREAM_MESSAGE)
