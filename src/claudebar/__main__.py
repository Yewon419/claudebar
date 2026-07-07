from __future__ import annotations

import argparse
import logging
import sys
from datetime import datetime, timezone

from claudebar.credentials import CredentialsError, load_credentials
from claudebar.tray import TrayApp, format_reset
from claudebar.usage_api import UsageApiError, fetch_usage


def _run_once() -> int:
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
        reset = format_reset(window, now)
        suffix = f"  [{reset}]" if reset else ""
        print(f"  {window.label:<24} {window.used_percent:6.1f}%{suffix}")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(prog="claudebar")
    parser.add_argument(
        "--once",
        action="store_true",
        help="print a usage snapshot to stdout instead of running the tray app",
    )
    args = parser.parse_args()

    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")

    if args.once:
        return _run_once()

    TrayApp().run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
