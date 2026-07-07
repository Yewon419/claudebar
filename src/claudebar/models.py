from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone


@dataclass(frozen=True)
class OAuthCredentials:
    access_token: str
    expires_at_ms: int
    subscription_type: str | None

    def is_expired(self, now: datetime | None = None) -> bool:
        current = now if now is not None else datetime.now(timezone.utc)
        return current.timestamp() * 1000 >= self.expires_at_ms


@dataclass(frozen=True)
class UsageWindow:
    label: str
    used_percent: float
    resets_at: datetime | None


@dataclass(frozen=True)
class UsageSnapshot:
    windows: tuple[UsageWindow, ...]
    fetched_at: datetime
