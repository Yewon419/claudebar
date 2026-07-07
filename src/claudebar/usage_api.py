from __future__ import annotations

import logging
import time
from datetime import datetime, timezone

import httpx

from claudebar.models import UsageSnapshot, UsageWindow

logger = logging.getLogger("claudebar")

USAGE_URL = "https://api.anthropic.com/api/oauth/usage"
# Endpoint contract mirrors CodexBar's ClaudeOAuthUsageFetcher: the OAuth usage
# endpoint requires this beta header and a claude-code User-Agent.
BETA_HEADER = "oauth-2025-04-20"
FALLBACK_CLI_VERSION = "2.1.0"
TIMEOUT_SECONDS = 30.0
MAX_ATTEMPTS = 3
RETRY_BACKOFF_SECONDS = 2.0

WINDOW_LABELS = {
    "five_hour": "Session (5h)",
    "seven_day": "Weekly (7d)",
    "seven_day_opus": "Weekly Opus (7d)",
    "seven_day_sonnet": "Weekly Sonnet (7d)",
}

LIMIT_KIND_LABELS = {
    "session": "Session (5h)",
    "weekly_all": "Weekly (7d)",
}


class UsageApiError(Exception):
    pass


class UnauthorizedError(UsageApiError):
    pass


def fetch_usage(access_token: str) -> UsageSnapshot:
    headers = {
        "Authorization": f"Bearer {access_token}",
        "Accept": "application/json",
        "Content-Type": "application/json",
        "anthropic-beta": BETA_HEADER,
        "User-Agent": f"claude-code/{FALLBACK_CLI_VERSION}",
    }

    last_error: Exception | None = None
    for attempt in range(1, MAX_ATTEMPTS + 1):
        try:
            response = httpx.get(USAGE_URL, headers=headers, timeout=TIMEOUT_SECONDS)
        except httpx.HTTPError as exc:
            logger.warning("GET %s attempt %d/%d failed: %s", USAGE_URL, attempt, MAX_ATTEMPTS, exc)
            last_error = exc
            if attempt < MAX_ATTEMPTS:
                time.sleep(RETRY_BACKOFF_SECONDS * attempt)
            continue

        if response.status_code == 200:
            return _parse_usage(response.json())
        if response.status_code == 401:
            raise UnauthorizedError(
                f"GET {USAGE_URL} -> 401 unauthorized. Run `claude` to re-authenticate."
            )
        if response.status_code == 429:
            retry_after = response.headers.get("Retry-After", "unknown")
            raise UsageApiError(
                f"GET {USAGE_URL} -> 429 rate limited (Retry-After: {retry_after}). "
                f"Body: {response.text[:400]}"
            )
        if 500 <= response.status_code < 600:
            logger.warning(
                "GET %s attempt %d/%d -> HTTP %d: %s",
                USAGE_URL,
                attempt,
                MAX_ATTEMPTS,
                response.status_code,
                response.text[:200],
            )
            last_error = UsageApiError(
                f"GET {USAGE_URL} -> HTTP {response.status_code}. Body: {response.text[:400]}"
            )
            if attempt < MAX_ATTEMPTS:
                time.sleep(RETRY_BACKOFF_SECONDS * attempt)
            continue
        raise UsageApiError(
            f"GET {USAGE_URL} -> HTTP {response.status_code}. Body: {response.text[:400]}"
        )

    raise UsageApiError(f"GET {USAGE_URL} failed after {MAX_ATTEMPTS} attempts") from last_error


def _parse_usage(payload: object) -> UsageSnapshot:
    if not isinstance(payload, dict):
        raise UsageApiError(f"usage response is not an object: {type(payload).__name__}")

    # `limits[]` is the complete source when present (it includes model-scoped
    # windows absent from the flat fields); the flat fields are the fallback.
    windows: list[UsageWindow] = []
    limits = payload.get("limits")
    if isinstance(limits, list):
        for entry in limits:
            window = _parse_limit_entry(entry)
            if window is not None:
                windows.append(window)

    if not windows:
        for key, label in WINDOW_LABELS.items():
            window = _parse_window(payload.get(key), label)
            if window is not None:
                windows.append(window)

    if not windows:
        raise UsageApiError(f"usage response contained no known windows: keys={sorted(payload)}")
    return UsageSnapshot(windows=tuple(windows), fetched_at=datetime.now(timezone.utc))


def _parse_window(value: object, label: str) -> UsageWindow | None:
    if not isinstance(value, dict):
        return None
    utilization = value.get("utilization")
    if not isinstance(utilization, (int, float)):
        return None
    return UsageWindow(
        label=label,
        used_percent=float(utilization),
        resets_at=_parse_iso8601(value.get("resets_at")),
    )


def _parse_limit_entry(value: object) -> UsageWindow | None:
    """`limits[]` entry: kind/group classify the limit, scope.model.display_name
    names a model-scoped limit. `is_active` is a status flag, not a filter —
    inactive windows still carry real usage."""
    if not isinstance(value, dict):
        return None
    percent = value.get("percent")
    if not isinstance(percent, (int, float)):
        return None

    scope = value.get("scope")
    model_name: str | None = None
    if isinstance(scope, dict):
        model = scope.get("model")
        if isinstance(model, dict):
            display_name = model.get("display_name")
            if isinstance(display_name, str):
                model_name = display_name

    kind = value.get("kind")
    group = value.get("group")
    base = kind if isinstance(kind, str) else group if isinstance(group, str) else "limit"
    label = LIMIT_KIND_LABELS.get(base, base)
    if model_name:
        if base == "weekly_scoped":
            label = f"Weekly {model_name} (7d)"
        else:
            label = f"{label} ({model_name})"
    return UsageWindow(
        label=label,
        used_percent=float(percent),
        resets_at=_parse_iso8601(value.get("resets_at")),
    )


def _parse_iso8601(value: object) -> datetime | None:
    if not isinstance(value, str) or not value:
        return None
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        logger.warning("unparseable resets_at value: %r", value)
        return None
