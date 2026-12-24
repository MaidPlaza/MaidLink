from __future__ import annotations

import json
import re
import threading
from pathlib import Path

from services import addon_api as _api

STATE_DIR = "addon_state"
SETTINGS_FILE = "addon_settings.json"

_lock = threading.Lock()


def _safe(name: str) -> str:
    return re.sub(r"[^A-Za-z0-9_~.-]", "_", str(name or ""))[:120].strip(".") or "_"


def storage_path(root: Path, addon_id: str, character_id: str) -> Path:
    return Path(root) / "data" / STATE_DIR / _safe(addon_id) / f"{_safe(character_id)}.json"


def _read(p: Path) -> dict:
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def _write(p: Path, data: dict) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(p.suffix + ".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")),
                   encoding="utf-8")
    tmp.replace(p)


def load_storage(root: Path, addon_id: str, character_id: str) -> dict:
    if not character_id:
        return {}
    return _read(storage_path(root, addon_id, character_id))


def save_storage(root: Path, addon_id: str, character_id: str, value: dict) -> None:
    if not character_id:
        return
    with _lock:
        _write(storage_path(root, addon_id, character_id), value)


def _settings_path(root: Path) -> Path:
    return Path(root) / "data" / SETTINGS_FILE


def settings_values(root: Path, addon) -> dict:
    saved = _read(_settings_path(root)).get(addon.id) or {}
    out = {}
    for s in addon.api.settings:
        value = s["default"]
        if s["key"] in saved:
            try:
                value = _api.clean_setting_value(s, saved[s["key"]])
            except ValueError:
                pass
        out[s["key"]] = value
    return out


def set_settings(root: Path, addon, changes: dict) -> dict:
    by_key = {s["key"]: s for s in addon.api.settings}
    clean = {}
    for key, value in (changes or {}).items():
        if key not in by_key:
            raise ValueError(f"у аддона нет настройки «{key}»")
        try:
            clean[key] = _api.clean_setting_value(by_key[key], value)
        except ValueError as e:
            raise ValueError(f"{key}: {e}") from None
    with _lock:
        data = _read(_settings_path(root))
        mine = dict(data.get(addon.id) or {})
        mine.update(clean)
        data[addon.id] = mine
        _write(_settings_path(root), data)
    return settings_values(root, addon)
