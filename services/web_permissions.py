from __future__ import annotations

import json
import re
import threading
from pathlib import Path

FILENAME = "web_permissions.json"
MAX_HOSTS = 200

_HOST_RX = re.compile(r"^[a-z0-9]([a-z0-9-]*[a-z0-9])?(\.[a-z0-9]([a-z0-9-]*[a-z0-9])?)+$")
_lock = threading.Lock()
_denied: set[str] = set()


def _path() -> Path:
    import app_paths
    return Path(app_paths.PROJECT_ROOT) / "data" / FILENAME


def normalize_host(host) -> str:
    h = str(host or "").strip().lower().strip(".")
    try:
        h = h.encode("idna").decode("ascii")
    except (UnicodeError, ValueError):
        return ""
    return h if len(h) <= 253 and _HOST_RX.match(h) else ""


def _load() -> list[str]:
    try:
        data = json.loads(_path().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    hosts = data.get("post_hosts") if isinstance(data, dict) else None
    out: list[str] = []
    for h in hosts if isinstance(hosts, list) else []:
        h = normalize_host(h)
        if h and h not in out:
            out.append(h)
    return out


def _save(hosts: list[str]) -> bool:
    path = _path()
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps({"post_hosts": hosts}, ensure_ascii=False, indent=2),
                        encoding="utf-8")
        return True
    except OSError as e:
        print(f"[web] не удалось сохранить разрешения сайтов: {e}")
        return False


def allowed_hosts() -> list[str]:
    with _lock:
        return _load()


def is_allowed(host) -> bool:
    h = normalize_host(host)
    return bool(h) and h in allowed_hosts()


def is_denied(host) -> bool:
    return normalize_host(host) in _denied


def allow(host) -> bool:
    h = normalize_host(host)
    if not h:
        return False
    with _lock:
        hosts = _load()
        if h not in hosts:
            hosts = (hosts + [h])[-MAX_HOSTS:]
            if not _save(hosts):
                return False
        _denied.discard(h)
    return True


def deny(host) -> bool:
    h = normalize_host(host)
    if not h:
        return False
    with _lock:
        hosts = _load()
        if h in hosts:
            _save([x for x in hosts if x != h])
        _denied.add(h)
    return True
