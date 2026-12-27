"""Asynchronous, zero-lag live screen and cursor streaming for Linux agents.

Replaces slow full-resolution polling with an adaptive 15-20 FPS async stream that:
- Captures screenshots on a worker thread (``asyncio.to_thread``) so the event loop never blocks.
- Downscales frames and encodes JPEG at configurable quality (default 70%).
- Uses fast frame hashing so frames are emitted ONLY when pixels or cursor/window state change.
- Streams cursor ``(x, y)`` coordinates, click ripples, active window title, and current action step
  over WebSockets or Server-Sent Events (SSE).
"""

from __future__ import annotations

import asyncio
import base64
import hashlib
import io
import json
import os
import shutil
import subprocess
import time
from collections import deque
from dataclasses import asdict, dataclass, field
from typing import Any, AsyncIterator, Callable

from dontcare.computer.screen import active_window, screen_size, take_screenshot
from dontcare.logger import logger

DEFAULT_STREAM_FPS = 15
MIN_STREAM_FPS = 1
MAX_STREAM_FPS = 20
DEFAULT_JPEG_QUALITY = 70
DEFAULT_STREAM_MAX_WIDTH = 1280


@dataclass
class LiveStreamConfig:
    fps: int = DEFAULT_STREAM_FPS
    jpeg_quality: int = DEFAULT_JPEG_QUALITY
    max_width: int = DEFAULT_STREAM_MAX_WIDTH
    speed_preset: str = "balanced"  # "eco" | "balanced" | "ultra"
    require_approval_for_clicks: bool = True
    require_approval_for_shell: bool = True

    def clamp(self) -> "LiveStreamConfig":
        self.fps = max(MIN_STREAM_FPS, min(MAX_STREAM_FPS, int(self.fps)))
        self.jpeg_quality = max(30, min(95, int(self.jpeg_quality)))
        self.max_width = max(480, min(1920, int(self.max_width)))
        if self.speed_preset not in ("eco", "balanced", "ultra"):
            self.speed_preset = "balanced"
        return self

    def apply_preset(self, preset: str) -> "LiveStreamConfig":
        p = preset.strip().lower()
        if p == "eco":
            self.fps, self.jpeg_quality, self.max_width, self.speed_preset = 8, 55, 960, "eco"
        elif p == "ultra":
            self.fps, self.jpeg_quality, self.max_width, self.speed_preset = 20, 80, 1440, "ultra"
        else:
            self.fps, self.jpeg_quality, self.max_width, self.speed_preset = 15, 70, 1280, "balanced"
        return self

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class ClickRipple:
    x: float
    y: float
    button: str = "left"
    timestamp: float = field(default_factory=time.time)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class CursorTelemetry:
    x: float = 0.0
    y: float = 0.0
    screen_width: int = 1280
    screen_height: int = 720
    app_name: str = ""
    window_title: str = ""
    action_step: str = "Idle"
    ripples: list[dict[str, Any]] = field(default_factory=list)
    updated_at: float = field(default_factory=time.time)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def get_cursor_position() -> tuple[float, float] | None:
    """Best-effort cursor position lookup on Linux/desktop without blocking asyncio."""
    try:
        import pyautogui  # type: ignore[import-not-found]

        pos = pyautogui.position()
        return float(pos.x), float(pos.y)
    except Exception:  # noqa: BLE001
        pass
    if shutil.which("xdotool") and os.environ.get("DISPLAY"):
        try:
            out = subprocess.run(
                ["xdotool", "getmouselocation", "--shell"],
                capture_output=True,
                text=True,
                timeout=1,
            ).stdout
            coords: dict[str, float] = {}
            for line in out.splitlines():
                if "=" in line:
                    k, v = line.split("=", 1)
                    if k in ("X", "Y"):
                        coords[k] = float(v)
            if "X" in coords and "Y" in coords:
                return coords["X"], coords["Y"]
        except (OSError, ValueError, subprocess.TimeoutExpired):
            pass
    return None


def capture_compressed_frame(
    max_width: int = DEFAULT_STREAM_MAX_WIDTH,
    quality: int = DEFAULT_JPEG_QUALITY,
) -> tuple[bytes, int, int, str] | None:
    """Capture and compress one JPEG frame suitable for low-latency streaming.

    Returns ``(jpeg_bytes, width, height, sha1_digest)`` or ``None`` if no display is active.
    """
    try:
        import mss  # type: ignore[import-not-found]
        from PIL import Image

        factory = getattr(mss, "MSS", None) or mss.mss
        with factory() as sct:
            mon = sct.monitors[1] if len(sct.monitors) > 1 else sct.monitors[0]
            grab = sct.grab(mon)
            img = Image.frombytes("RGB", grab.size, grab.bgra, "raw", "BGRX")
        width, height = img.size
        if width > max_width:
            scale = max_width / float(width)
            target = (max_width, max(1, int(height * scale)))
            img = img.resize(target, Image.Resampling.BILINEAR)
        buf = io.BytesIO()
        img.save(buf, "JPEG", quality=quality, optimize=False)
        data = buf.getvalue()
        digest = hashlib.sha1(data, usedforsecurity=False).hexdigest()
        return data, width, height, digest
    except Exception:  # noqa: BLE001 — fall back to platform screenshot helper
        pass

    shot = take_screenshot(max_width=max_width)
    if shot is None:
        return None
    data = shot.data
    try:
        from PIL import Image

        img = Image.open(io.BytesIO(data)).convert("RGB")
        if img.width > max_width:
            scale = max_width / float(img.width)
            img = img.resize((max_width, max(1, int(img.height * scale))), Image.Resampling.BILINEAR)
        buf = io.BytesIO()
        img.save(buf, "JPEG", quality=quality, optimize=False)
        data = buf.getvalue()
    except Exception:  # noqa: BLE001
        pass
    digest = hashlib.sha1(data, usedforsecurity=False).hexdigest()
    return data, shot.width or 1280, shot.height or 720, digest


async def run_gui_action_async(fn: Callable[..., Any], *args: Any, **kwargs: Any) -> Any:
    """Execute blocking X11/Wayland/subprocess GUI actions on a worker thread."""
    return await asyncio.to_thread(fn, *args, **kwargs)


class LiveScreenStreamer:
    """Maintains cursor telemetry, click ripples, and adaptive frame diffs."""

    def __init__(self, config: LiveStreamConfig | None = None) -> None:
        self.config = (config or LiveStreamConfig()).clamp()
        self.cursor = CursorTelemetry()
        self._ripples: deque[ClickRipple] = deque(maxlen=12)
        self._last_frame_hash: str = ""
        self._last_cursor_sig: tuple[Any, ...] = ()
        self._subscribers: set[asyncio.Queue[dict[str, Any]]] = set()
        self._seq: int = 0

    def update_config(self, updates: dict[str, Any]) -> LiveStreamConfig:
        if updates.get("speed_preset") and "fps" not in updates:
            self.config.apply_preset(str(updates["speed_preset"]))
        for key in (
            "fps",
            "jpeg_quality",
            "max_width",
            "speed_preset",
            "require_approval_for_clicks",
            "require_approval_for_shell",
        ):
            if key in updates and updates[key] is not None:
                setattr(self.config, key, updates[key])
        self.config.clamp()
        return self.config

    def record_cursor(
        self,
        *,
        x: float | None = None,
        y: float | None = None,
        click_button: str | None = None,
        action_step: str | None = None,
        window_title: str | None = None,
        app_name: str | None = None,
    ) -> dict[str, Any]:
        if x is not None:
            self.cursor.x = float(x)
        if y is not None:
            self.cursor.y = float(y)
        if action_step is not None:
            self.cursor.action_step = str(action_step)[:140]
        if window_title is not None:
            self.cursor.window_title = str(window_title)[:160]
        if app_name is not None:
            self.cursor.app_name = str(app_name)[:80]
        if click_button:
            self._ripples.append(
                ClickRipple(x=self.cursor.x, y=self.cursor.y, button=str(click_button))
            )
        now = time.time()
        # Keep ripples from the last 1.2 seconds only
        self.cursor.ripples = [r.to_dict() for r in self._ripples if now - r.timestamp <= 1.2]
        self.cursor.updated_at = now
        event = {"type": "telemetry", "seq": self._next_seq(), "cursor": self.cursor.to_dict()}
        self._fanout(event)
        return event

    def _next_seq(self) -> int:
        self._seq += 1
        return self._seq

    def _fanout(self, event: dict[str, Any]) -> None:
        for q in list(self._subscribers):
            try:
                if q.full():
                    q.get_nowait()
                q.put_nowait(event)
            except asyncio.QueueFull:
                pass

    def subscribe(self) -> asyncio.Queue[dict[str, Any]]:
        q: asyncio.Queue[dict[str, Any]] = asyncio.Queue(maxsize=4)
        self._subscribers.add(q)
        return q

    def unsubscribe(self, q: asyncio.Queue[dict[str, Any]]) -> None:
        self._subscribers.discard(q)

    async def poll_once(self) -> dict[str, Any] | None:
        """Capture one frame & telemetry snapshot off the event loop; return None if unchanged."""
        pos, win, frame, size = await asyncio.gather(
            asyncio.to_thread(get_cursor_position),
            asyncio.to_thread(active_window),
            asyncio.to_thread(
                capture_compressed_frame, self.config.max_width, self.config.jpeg_quality
            ),
            asyncio.to_thread(screen_size),
        )
        if size and size[0] > 0 and size[1] > 0:
            self.cursor.screen_width, self.cursor.screen_height = size
        if pos is not None:
            self.cursor.x, self.cursor.y = pos
        if win:
            app, title = win
            if app:
                self.cursor.app_name = app
            if title:
                self.cursor.window_title = title

        now = time.time()
        self.cursor.ripples = [r.to_dict() for r in self._ripples if now - r.timestamp <= 1.2]
        cursor_sig = (
            round(self.cursor.x, 1),
            round(self.cursor.y, 1),
            self.cursor.window_title,
            self.cursor.action_step,
            len(self.cursor.ripples),
        )

        frame_changed = frame is not None and frame[3] != self._last_frame_hash
        cursor_changed = cursor_sig != self._last_cursor_sig

        if not frame_changed and not cursor_changed:
            return None

        self._last_cursor_sig = cursor_sig
        self.cursor.updated_at = now
        payload: dict[str, Any] = {
            "type": "frame" if frame_changed else "telemetry",
            "seq": self._next_seq(),
            "ts": now,
            "fps_target": self.config.fps,
            "quality": self.config.jpeg_quality,
            "cursor": self.cursor.to_dict(),
            "headless": frame is None,
        }
        if frame_changed and frame is not None:
            jpeg_bytes, width, height, digest = frame
            self._last_frame_hash = digest
            self.cursor.screen_width = width
            self.cursor.screen_height = height
            payload["mime"] = "image/jpeg"
            payload["width"] = width
            payload["height"] = height
            payload["frame_hash"] = digest[:12]
            payload["image"] = base64.b64encode(jpeg_bytes).decode("ascii")
        return payload

    async def stream_events(self, *, stop_event: asyncio.Event | None = None) -> AsyncIterator[dict[str, Any]]:
        """Yield adaptive diff-based screen & cursor events at 15-20 FPS."""
        idle_ticks = 0
        while stop_event is None or not stop_event.is_set():
            started = time.monotonic()
            try:
                event = await self.poll_once()
            except Exception as exc:  # noqa: BLE001
                logger.debug("live stream poll error: {}", exc)
                event = None
            if event is not None:
                idle_ticks = 0
                yield event
            else:
                idle_ticks = min(idle_ticks + 1, 20)

            target_fps = self.config.fps if idle_ticks < 6 else max(4, self.config.fps // 3)
            interval = 1.0 / float(max(1, target_fps))
            elapsed = time.monotonic() - started
            sleep_for = max(0.01, interval - elapsed)
            await asyncio.sleep(sleep_for)


def format_sse(event: dict[str, Any]) -> str:
    """Format a streaming event dict as a Server-Sent Events (SSE) payload."""
    return f"data: {json.dumps(event, separators=(',', ':'))}\n\n"
