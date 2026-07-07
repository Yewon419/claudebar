from __future__ import annotations

import json
from pathlib import Path

from claudebar.models import OAuthCredentials

CREDENTIALS_PATH = Path.home() / ".claude" / ".credentials.json"


class CredentialsError(Exception):
    pass


def load_credentials(path: Path = CREDENTIALS_PATH) -> OAuthCredentials:
    """Read Claude Code OAuth credentials. Token refresh is owned by the Claude
    CLI (it rotates refresh tokens), so an expired token here means: run `claude`."""
    try:
        raw = path.read_text(encoding="utf-8")
    except FileNotFoundError as exc:
        raise CredentialsError(f"credentials file not found: {path}") from exc
    except OSError as exc:
        raise CredentialsError(f"cannot read credentials file {path}: {exc}") from exc

    try:
        data = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise CredentialsError(f"credentials file {path} is not valid JSON: {exc}") from exc

    if not isinstance(data, dict):
        raise CredentialsError(f"credentials file {path}: top level is not an object")

    oauth = data.get("claudeAiOauth")
    if not isinstance(oauth, dict):
        raise CredentialsError(f"credentials file {path}: missing 'claudeAiOauth' object")

    access_token = oauth.get("accessToken")
    expires_at = oauth.get("expiresAt")
    subscription = oauth.get("subscriptionType")
    if not isinstance(access_token, str) or not access_token:
        raise CredentialsError(f"credentials file {path}: 'accessToken' missing or empty")
    if not isinstance(expires_at, int):
        raise CredentialsError(f"credentials file {path}: 'expiresAt' missing or not an int")

    return OAuthCredentials(
        access_token=access_token,
        expires_at_ms=expires_at,
        subscription_type=subscription if isinstance(subscription, str) else None,
    )
