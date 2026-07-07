from __future__ import annotations

import logging
import threading
from dataclasses import dataclass
from datetime import datetime, timezone

import pystray
from PIL import Image, ImageDraw, ImageFont

from claudebar.credentials import CredentialsError, load_credentials
from claudebar.models import UsageSnapshot, UsageWindow
from claudebar.usage_api import UsageApiError, fetch_usage

logger = logging.getLogger("claudebar")

REFRESH_INTERVAL_SECONDS = 600.0
ICON_SIZE = 64
RING_WIDTH = 7
FONT_FILENAME = "segoeui.ttf"
FONT_SIZE = 30

COLOR_OK = (46, 160, 67, 255)
COLOR_WARN = (219, 154, 4, 255)
COLOR_HIGH = (218, 54, 51, 255)
COLOR_ERROR = (110, 118, 129, 255)
COLOR_TRACK = (110, 118, 129, 120)


@dataclass(frozen=True)
class TrayView:
    snapshot: UsageSnapshot | None
    error: str | None


def _severity_color(percent: float) -> tuple[int, int, int, int]:
    if percent >= 80:
        return COLOR_HIGH
    if percent >= 50:
        return COLOR_WARN
    return COLOR_OK


def _load_font() -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    try:
        return ImageFont.truetype(FONT_FILENAME, FONT_SIZE)
    except OSError:
        logger.warning("font %s unavailable, falling back to default", FONT_FILENAME)
        return ImageFont.load_default()


def render_icon(percent: float | None) -> Image.Image:
    """Ring shows session utilization; center shows the rounded percent.
    percent=None renders the error state."""
    image = Image.new("RGBA", (ICON_SIZE, ICON_SIZE), (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)
    inset = RING_WIDTH // 2
    box = (inset, inset, ICON_SIZE - inset, ICON_SIZE - inset)
    draw.arc(box, start=0, end=360, fill=COLOR_TRACK, width=RING_WIDTH)

    if percent is None:
        color = COLOR_ERROR
        text = "!"
    else:
        color = _severity_color(percent)
        sweep = 360 * min(max(percent, 0.0), 100.0) / 100.0
        if sweep > 0:
            draw.arc(box, start=-90, end=-90 + sweep, fill=color, width=RING_WIDTH)
        text = f"{round(percent)}"

    font = _load_font()
    draw.text((ICON_SIZE / 2, ICON_SIZE / 2), text, fill=color, font=font, anchor="mm")
    return image


def format_reset(window: UsageWindow, now: datetime) -> str:
    if window.resets_at is None:
        return ""
    total_minutes = int((window.resets_at - now).total_seconds() // 60)
    if total_minutes < 0:
        return "resets soon"
    days, rest = divmod(total_minutes, 60 * 24)
    hours, minutes = divmod(rest, 60)
    if days > 0:
        return f"resets in {days}d {hours}h"
    if hours > 0:
        return f"resets in {hours}h {minutes}m"
    return f"resets in {minutes}m"


def _session_percent(snapshot: UsageSnapshot) -> float:
    for window in snapshot.windows:
        if window.label.startswith("Session"):
            return window.used_percent
    return snapshot.windows[0].used_percent


def fetch_view() -> TrayView:
    try:
        credentials = load_credentials()
    except CredentialsError as exc:
        return TrayView(snapshot=None, error=str(exc))
    if credentials.is_expired():
        return TrayView(
            snapshot=None,
            error="access token expired — run `claude` once to refresh it",
        )
    try:
        return TrayView(snapshot=fetch_usage(credentials.access_token), error=None)
    except UsageApiError as exc:
        return TrayView(snapshot=None, error=str(exc))


class TrayApp:
    def __init__(self) -> None:
        self._view = TrayView(snapshot=None, error="loading…")
        self._view_lock = threading.Lock()
        self._refresh_lock = threading.Lock()
        self._stop = threading.Event()
        self._wake = threading.Event()
        self._icon = pystray.Icon(
            "claudebar",
            icon=render_icon(None),
            title="claudebar: loading…",
            menu=pystray.Menu(self._menu_items),
        )

    def _current_view(self) -> TrayView:
        with self._view_lock:
            return self._view

    def _set_view(self, view: TrayView) -> None:
        with self._view_lock:
            self._view = view

    def _menu_items(self) -> list[pystray.MenuItem]:
        view = self._current_view()
        items: list[pystray.MenuItem] = []
        if view.snapshot is not None:
            now = datetime.now(timezone.utc)
            for window in view.snapshot.windows:
                reset = format_reset(window, now)
                suffix = f" — {reset}" if reset else ""
                items.append(
                    pystray.MenuItem(
                        f"{window.label}: {window.used_percent:.0f}%{suffix}",
                        None,
                        enabled=False,
                    )
                )
        else:
            items.append(pystray.MenuItem(view.error or "no data", None, enabled=False))
        items.append(pystray.Menu.SEPARATOR)
        items.append(pystray.MenuItem("Refresh now", self._on_refresh))
        items.append(pystray.MenuItem("Quit", self._on_quit))
        return items

    def _refresh(self) -> None:
        with self._refresh_lock:
            view = fetch_view()
            self._set_view(view)
            if view.snapshot is not None:
                percent = _session_percent(view.snapshot)
                self._icon.icon = render_icon(percent)
                now = datetime.now(timezone.utc)
                lines = [
                    f"{w.label}: {w.used_percent:.0f}% ({format_reset(w, now)})"
                    for w in view.snapshot.windows
                ]
                self._icon.title = "\n".join(lines)[:127]
            else:
                self._icon.icon = render_icon(None)
                self._icon.title = f"claudebar: {view.error}"[:127]
            self._icon.update_menu()

    def _refresh_loop(self) -> None:
        while not self._stop.is_set():
            try:
                self._refresh()
            except Exception:
                logger.exception("refresh failed unexpectedly")
            self._wake.wait(REFRESH_INTERVAL_SECONDS)
            self._wake.clear()

    def _on_refresh(self) -> None:
        self._wake.set()

    def _on_quit(self) -> None:
        self._stop.set()
        self._wake.set()
        self._icon.stop()

    def run(self) -> None:
        worker = threading.Thread(target=self._refresh_loop, name="refresh", daemon=True)
        worker.start()
        self._icon.run()
