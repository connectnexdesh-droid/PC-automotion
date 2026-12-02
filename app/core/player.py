from __future__ import annotations

import threading
import time
from typing import Any

from PySide6.QtCore import QThread, Signal
from pynput import keyboard, mouse


class PlaybackWorker(QThread):
    """Replay a macro on a worker thread so the UI stays responsive."""

    progress = Signal(int, int)
    failed = Signal(str)
    completed = Signal()

    def __init__(
        self,
        events: list[dict[str, Any]],
        speed: float = 1.0,
        repeat: int = 1,
    ) -> None:
        super().__init__()
        self.events = events
        self.speed = max(0.1, float(speed))
        self.repeat = max(1, int(repeat))
        self._stop_event = threading.Event()
        self._pause_event = threading.Event()

    @property
    def is_paused(self) -> bool:
        return self._pause_event.is_set()

    def pause(self) -> None:
        self._pause_event.set()

    def resume(self) -> None:
        self._pause_event.clear()

    def stop(self) -> None:
        self._stop_event.set()
        self._pause_event.clear()

    def run(self) -> None:
        mouse_controller = None
        keyboard_controller = None
        pressed_keys: set[Any] = set()
        pressed_buttons: set[Any] = set()

        try:
            mouse_controller = mouse.Controller()
            keyboard_controller = keyboard.Controller()

            if not self.events:
                return

            total = len(self.events) * self.repeat
            completed = 0

            for _ in range(self.repeat):
                if self._stop_event.is_set():
                    break

                clock = [time.monotonic()]
                for event in self.events:
                    if self._stop_event.is_set():
                        break

                    due_at = max(0.0, float(event.get("t", 0.0))) / self.speed
                    if not self._wait_until(due_at, clock):
                        break

                    self._apply_event(
                        event,
                        mouse_controller,
                        keyboard_controller,
                        pressed_keys,
                        pressed_buttons,
                    )
                    completed += 1
                    self.progress.emit(completed, total)

                if self._stop_event.is_set():
                    break
        except Exception as exc:
            self.failed.emit(f"Playback stopped: {exc}")
        finally:
            if keyboard_controller is not None:
                for key in tuple(pressed_keys):
                    try:
                        keyboard_controller.release(key)
                    except Exception:
                        pass
            if mouse_controller is not None:
                for button in tuple(pressed_buttons):
                    try:
                        mouse_controller.release(button)
                    except Exception:
                        pass
            self.completed.emit()

    def _wait_until(self, due_at: float, clock: list[float]) -> bool:
        while not self._stop_event.is_set():
            if self._pause_event.is_set():
                paused_at = time.monotonic()
                while self._pause_event.is_set() and not self._stop_event.wait(0.04):
                    pass
                clock[0] += time.monotonic() - paused_at
                continue

            remaining = clock[0] + due_at - time.monotonic()
            if remaining <= 0:
                return True
            self._stop_event.wait(min(remaining, 0.02))

        return False

    @staticmethod
    def _decode_key(payload: dict[str, Any]) -> Any:
        kind = payload.get("kind")
        value = payload.get("value")

        if kind == "char":
            return keyboard.KeyCode.from_char(str(value))
        if kind == "vk":
            return keyboard.KeyCode.from_vk(int(value))
        if kind == "special":
            key = getattr(keyboard.Key, str(value), None)
            if key is None:
                raise ValueError(f"Unsupported keyboard key: {value}")
            return key

        raise ValueError(f"Unsupported keyboard key format: {kind}")

    @staticmethod
    def _apply_event(
        event: dict[str, Any],
        mouse_controller: mouse.Controller,
        keyboard_controller: keyboard.Controller,
        pressed_keys: set[Any],
        pressed_buttons: set[Any],
    ) -> None:
        event_type = event.get("type")

        if event_type == "mouse_move":
            mouse_controller.position = (int(event["x"]), int(event["y"]))
            return

        if event_type in ("mouse_press", "mouse_release"):
            button = getattr(mouse.Button, str(event.get("button")), None)
            if button is None:
                raise ValueError(f"Unsupported mouse button: {event.get('button')}")
            mouse_controller.position = (int(event["x"]), int(event["y"]))
            if event_type == "mouse_press":
                mouse_controller.press(button)
                pressed_buttons.add(button)
            else:
                mouse_controller.release(button)
                pressed_buttons.discard(button)
            return

        if event_type == "mouse_scroll":
            mouse_controller.position = (int(event["x"]), int(event["y"]))
            mouse_controller.scroll(int(event.get("dx", 0)), int(event.get("dy", 0)))
            return

        if event_type in ("key_press", "key_release"):
            key = PlaybackWorker._decode_key(event["key"])
            if event_type == "key_press":
                keyboard_controller.press(key)
                pressed_keys.add(key)
            else:
                keyboard_controller.release(key)
                pressed_keys.discard(key)
            return

        raise ValueError(f"Unsupported event type: {event_type}")
