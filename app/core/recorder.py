from __future__ import annotations

import threading
import time
from typing import Any

from pynput import keyboard, mouse


class InputRecorder:
    """Record local mouse and keyboard events with relative timestamps."""

    MOUSE_MOVE_INTERVAL = 0.025

    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._events: list[dict[str, Any]] = []
        self._running = False
        self._paused = False
        self._started_at = 0.0
        self._pause_started_at = 0.0
        self._paused_total = 0.0
        self._last_move_at = 0.0
        self._ignore_rect: tuple[int, int, int, int] | None = None
        self._held_modifiers: set[str] = set()
        self._suppress_escape_release = False
        self._mouse_listener: mouse.Listener | None = None
        self._keyboard_listener: keyboard.Listener | None = None

    @property
    def is_running(self) -> bool:
        with self._lock:
            return self._running

    @property
    def is_paused(self) -> bool:
        with self._lock:
            return self._paused

    @property
    def elapsed(self) -> float:
        with self._lock:
            if not self._started_at:
                return 0.0
            now = self._pause_started_at if self._paused else time.monotonic()
            return max(0.0, now - self._started_at - self._paused_total)

    def start(self, ignore_rect: tuple[int, int, int, int] | None = None) -> None:
        with self._lock:
            if self._running:
                raise RuntimeError("A recording is already in progress.")

            self._events = []
            self._paused = False
            self._started_at = time.monotonic()
            self._pause_started_at = 0.0
            self._paused_total = 0.0
            self._last_move_at = 0.0
            self._ignore_rect = ignore_rect
            self._held_modifiers.clear()
            self._suppress_escape_release = False
            self._running = True

            self._mouse_listener = mouse.Listener(
                on_move=self._on_move,
                on_click=self._on_click,
                on_scroll=self._on_scroll,
            )
            self._keyboard_listener = keyboard.Listener(
                on_press=self._on_key_press,
                on_release=self._on_key_release,
            )

            self._mouse_listener.start()
            self._keyboard_listener.start()

    def set_ignore_rect(self, rect: tuple[int, int, int, int] | None) -> None:
        with self._lock:
            self._ignore_rect = rect

    def pause(self) -> None:
        with self._lock:
            if self._running and not self._paused:
                self._paused = True
                self._pause_started_at = time.monotonic()

    def resume(self) -> None:
        with self._lock:
            if self._running and self._paused:
                self._paused_total += time.monotonic() - self._pause_started_at
                self._pause_started_at = 0.0
                self._paused = False

    def stop(self) -> dict[str, Any]:
        with self._lock:
            if not self._running:
                return {"events": [], "duration": 0.0}

            now = time.monotonic()
            if self._paused:
                self._paused_total += now - self._pause_started_at
                self._pause_started_at = 0.0
                self._paused = False

            duration = max(0.0, now - self._started_at - self._paused_total)
            self._running = False
            mouse_listener = self._mouse_listener
            keyboard_listener = self._keyboard_listener
            self._mouse_listener = None
            self._keyboard_listener = None
            self._ignore_rect = None
            self._held_modifiers.clear()
            self._suppress_escape_release = False
            events = list(self._events)

        for listener in (mouse_listener, keyboard_listener):
            if listener is not None:
                listener.stop()
        for listener in (mouse_listener, keyboard_listener):
            if listener is not None and listener.ident != threading.get_ident():
                listener.join(timeout=1.0)

        return {"events": events, "duration": duration}

    def _is_ignored(self, x: int, y: int) -> bool:
        with self._lock:
            rect = self._ignore_rect
        if rect is None:
            return False
        left, top, right, bottom = rect
        return left <= x <= right and top <= y <= bottom

    def _append(self, event: dict[str, Any]) -> None:
        with self._lock:
            if not self._running or self._paused:
                return
            now = time.monotonic()
            event["t"] = max(0.0, now - self._started_at - self._paused_total)
            self._events.append(event)

    @staticmethod
    def _encode_key(key: Any) -> dict[str, Any]:
        if isinstance(key, keyboard.KeyCode):
            if key.char is not None:
                return {"kind": "char", "value": key.char}
            if key.vk is not None:
                return {"kind": "vk", "value": int(key.vk)}
        if isinstance(key, keyboard.Key):
            return {"kind": "special", "value": key.name}
        return {"kind": "text", "value": str(key)}

    def _on_move(self, x: int, y: int) -> None:
        if self._is_ignored(int(x), int(y)):
            return
        now = time.monotonic()
        if now - self._last_move_at < self.MOUSE_MOVE_INTERVAL:
            return
        self._last_move_at = now
        self._append({"type": "mouse_move", "x": int(x), "y": int(y)})

    def _on_click(self, x: int, y: int, button: mouse.Button, pressed: bool) -> None:
        if self._is_ignored(int(x), int(y)):
            return
        self._append(
            {
                "type": "mouse_press" if pressed else "mouse_release",
                "x": int(x),
                "y": int(y),
                "button": button.name,
            }
        )

    def _on_scroll(self, x: int, y: int, dx: int, dy: int) -> None:
        if self._is_ignored(int(x), int(y)):
            return
        self._append(
            {
                "type": "mouse_scroll",
                "x": int(x),
                "y": int(y),
                "dx": int(dx),
                "dy": int(dy),
            }
        )

    def _on_key_press(self, key: Any) -> None:
        if isinstance(key, keyboard.Key):
            name = key.name or ""
            with self._lock:
                if name.startswith("ctrl") or name.startswith("alt"):
                    self._held_modifiers.add(name)
                if name == "esc" and any(
                    item.startswith("ctrl") for item in self._held_modifiers
                ) and any(item.startswith("alt") for item in self._held_modifiers):
                    self._suppress_escape_release = True
                    return

        self._append({"type": "key_press", "key": self._encode_key(key)})

    def _on_key_release(self, key: Any) -> None:
        if isinstance(key, keyboard.Key):
            name = key.name or ""
            with self._lock:
                if name == "esc" and self._suppress_escape_release:
                    self._suppress_escape_release = False
                    return
                if name.startswith("ctrl") or name.startswith("alt"):
                    self._held_modifiers.discard(name)

        self._append({"type": "key_release", "key": self._encode_key(key)})
