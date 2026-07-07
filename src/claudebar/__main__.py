from __future__ import annotations

import logging
import sys
from datetime import datetime, timezone

from claudebar.credentials import CredentialsError, load_credentials
from claudebar.models import UsageWindow
from claudebar.usage_api import UsageApiError, fetch_usage


def _format_reset(window: UsageWindow, now: datetime) -> str:
    if window.resets_at is None:
        return ""
    delta = window.resets_at - now
    total_minutes = int(delta.total_seconds() // 60)
    if total_minutes < 0:
        return "resets soon"
    days, rest = divmod(total_minutes, 60 * 24)
    hours, minutes = divmod(rest, 60)
    if days > 0:
        return f"resets in {days}d {hours}h"
    if hours > 0:
        return f"resets in {hours}h {minutes}m"
    return f"resets in {minutes}m"


def main() -> int:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")

    try:
        credentials = load_credentials()
    except CredentialsError as exc:
        print(f"credentials error: {exc}", file=sys.stderr)
        return 1

    if credentials.is_expired():
        print(
            "access token is expired. Run `claude` once to let the CLI refresh it.",
            file=sys.stderr,
        )
        return 1

    try:
        snapshot = fetch_usage(credentials.access_token)
    except UsageApiError as exc:
        print(f"usage fetch failed: {exc}", file=sys.stderr)
        return 1

    plan = credentials.subscription_type or "unknown plan"
    print(f"Claude usage ({plan})")
    now = datetime.now(timezone.utc)
    for window in snapshot.windows:
        reset = _format_reset(window, now)
        suffix = f"  [{reset}]" if reset else ""
        print(f"  {window.label:<24} {window.used_percent:6.1f}%{suffix}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
