from __future__ import annotations

import json
import re
from datetime import datetime
from pathlib import Path
from typing import Any


MACRO_DIR = Path.home() / "Documents" / "PC Automation" / "Macros"


def ensure_macro_dir() -> Path:
    MACRO_DIR.mkdir(parents=True, exist_ok=True)
    return MACRO_DIR


def _safe_name(name: str) -> str:
    cleaned = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "-", name).strip(" .-")
    return cleaned[:80] or "Untitled recording"


def save_macro(
    name: str,
    events: list[dict[str, Any]],
    duration: float,
) -> Path:
    folder = ensure_macro_dir()
    safe_name = _safe_name(name)
    timestamp = datetime.now().strftime("%Y%m%d-%H%M%S-%f")
    path = folder / f"{safe_name} - {timestamp}.json"

    payload = {
        "schema_version": 1,
        "name": safe_name,
        "created_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "duration": round(max(0.0, float(duration)), 3),
        "event_count": len(events),
        "events": events,
    }

    path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    return path


def load_macro(path: str | Path) -> dict[str, Any]:
    macro_path = Path(path)
    payload = json.loads(macro_path.read_text(encoding="utf-8"))

    if not isinstance(payload, dict) or not isinstance(payload.get("events"), list):
        raise ValueError("This file is not a valid PC Automation macro.")

    for event in payload["events"]:
        if not isinstance(event, dict) or "type" not in event:
            raise ValueError("The macro contains an invalid event.")

    payload.setdefault("name", macro_path.stem)
    payload.setdefault("duration", 0.0)
    payload.setdefault("event_count", len(payload["events"]))
    return payload



def update_macro_events(path: str | Path, events: list[dict[str, Any]]) -> Path:
    """Atomically replace a macro's event list without changing its identity."""
    import math
    import os
    import tempfile

    macro_path = Path(path).resolve()
    allowed_root = MACRO_DIR.resolve()
    if allowed_root not in macro_path.parents or macro_path.suffix.lower() != ".json":
        raise ValueError("The selected file is outside the macro folder.")
    if not isinstance(events, list):
        raise ValueError("Macro events must be a list.")

    previous_time = -1.0
    for index, event in enumerate(events):
        event_type = event.get("type") if isinstance(event, dict) else None
        if not isinstance(event_type, str) or event_type not in {
            "mouse_move", "mouse_press", "mouse_release", "mouse_scroll",
            "key_press", "key_release",
        }:
            raise ValueError(f"Action {index + 1} has an unsupported event format.")
        try:
            event_time = float(event.get("t", 0.0))
        except (TypeError, ValueError):
            raise ValueError(f"Action {index + 1} has an invalid time value.") from None
        if not math.isfinite(event_time) or event_time < 0 or event_time < previous_time:
            raise ValueError("Action times must be finite, non-negative, and chronological.")
        previous_time = event_time

    payload = load_macro(macro_path)
    payload["events"] = events
    payload["event_count"] = len(events)
    payload["duration"] = max(
        float(payload.get("duration", 0.0)),
        max((float(event.get("t", 0.0)) for event in events), default=0.0),
    )

    temporary_path: str | None = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            dir=str(allowed_root),
            prefix=".macro-edit-",
            suffix=".tmp",
            delete=False,
        ) as handle:
            temporary_path = handle.name
            json.dump(payload, handle, ensure_ascii=False, indent=2)
            handle.write("\\n")
        os.replace(temporary_path, macro_path)
    finally:
        if temporary_path and os.path.exists(temporary_path):
            os.unlink(temporary_path)
    return macro_path


def list_macros() -> list[Path]:
    folder = ensure_macro_dir()
    return sorted(
        folder.glob("*.json"),
        key=lambda item: item.stat().st_mtime,
        reverse=True,
    )


def delete_macro(path: str | Path) -> None:
    macro_path = Path(path).resolve()
    allowed_root = MACRO_DIR.resolve()
    if allowed_root not in macro_path.parents or macro_path.suffix.lower() != ".json":
        raise ValueError("The selected file is outside the macro folder.")
    macro_path.unlink(missing_ok=True)


def rename_macro(path: str | Path, new_name: str) -> Path:
    macro_path = Path(path).resolve()
    allowed_root = MACRO_DIR.resolve()
    if allowed_root not in macro_path.parents or macro_path.suffix.lower() != ".json":
        raise ValueError("The selected file is outside the macro folder.")

    safe_name = _safe_name(new_name)
    timestamp = datetime.now().strftime("%Y%m%d-%H%M%S-%f")
    new_path = macro_path.with_name(f"{safe_name} - {timestamp}.json")
    macro_path.rename(new_path)

    payload = load_macro(new_path)
    payload["name"] = safe_name
    new_path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    return new_path
