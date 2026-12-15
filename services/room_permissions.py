from __future__ import annotations

import json
import threading
import time
import uuid
from pathlib import Path

FILENAME = "room_permissions.json"
KINDS = ("edit_user_files", "web_with_user_files")
DECISIONS = ("once", "session", "always", "deny")
ASK_TIMEOUT_S = 120.0

DENIED_TEXT = {
    "edit_user_files": (
        "⟪Господин⟫ не ⟪разрешил⟫ менять ⟪его⟫ файл — файл не тронут. В этом разговоре "
        "больше об этом не проси. Если правка нужна, положи правленую копию рядом "
        "новым файлом — новый файл твой."),
    "web_with_user_files": (
        "⟪Господин⟫ не ⟪разрешил⟫ обращаться в интернет, пока перед тобой ⟪его⟫ файл, — "
        "запрос не отправлен. В этом разговоре больше об этом не проси; ответь по "
        "тому, что уже знаешь, или предложи поискать отдельно, в следующей реплике."),
}
NO_ANSWER_TEXT = {
    "edit_user_files": (
        "⟪Господин⟫ не ⟪ответил⟫ на вопрос о разрешении — ⟪его⟫ файл не тронут. Скажи ⟪ему⟫ "
        "об этом одной фразой; правленую копию можно положить рядом новым файлом."),
    "web_with_user_files": (
        "⟪Господин⟫ не ⟪ответил⟫ на вопрос о разрешении — запрос в интернет не "
        "отправлен. Скажи ⟪ему⟫ об этом одной фразой и ответь по тому, что уже есть."),
}
NOBODY_TEXT = {
    "edit_user_files": (
        "Сейчас спросить ⟪Господина|Госпожу⟫ некому, а менять ⟪его⟫ файл можно только с ⟪его⟫ "
        "разрешения — файл не тронут. Правленую копию можно положить рядом новым "
        "файлом."),
    "web_with_user_files": (
        "Сейчас спросить ⟪Господина|Госпожу⟫ некому, а в интернет рядом с ⟪его⟫ файлом можно "
        "только с ⟪его⟫ разрешения — запрос не отправлен."),
}

_lock = threading.Lock()


def _path() -> Path:
    import app_paths
    return Path(app_paths.PROJECT_ROOT) / "data" / FILENAME


def _load() -> dict:
    try:
        data = json.loads(_path().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def _save(data: dict) -> bool:
    path = _path()
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        return True
    except OSError as e:
        print(f"[room] не удалось сохранить доверие: {e}")
        return False


def is_always(character_id: str, kind: str) -> bool:
    with _lock:
        return bool((_load().get(str(character_id)) or {}).get(kind) == "always")


def get_levels(character_id: str) -> dict:
    with _lock:
        saved = _load().get(str(character_id)) or {}
    return {k: ("always" if saved.get(k) == "always" else "ask") for k in KINDS}


def set_level(character_id: str, kind: str, level: str) -> bool:
    if kind not in KINDS or level not in ("always", "ask") or not character_id:
        return False
    with _lock:
        data = _load()
        entry = dict(data.get(str(character_id)) or {})
        if level == "always":
            entry[kind] = "always"
        else:
            entry.pop(kind, None)
        if entry:
            data[str(character_id)] = entry
        else:
            data.pop(str(character_id), None)
        return _save(data)


def session_granted(state, kind: str) -> bool:
    return bool(state is not None and kind in (state.get("room_grants") or ()))


def session_denied(state, kind: str) -> bool:
    return bool(state is not None and kind in (state.get("room_denials") or ()))


def remember(state, character_id: str, kind: str, decision: str) -> None:
    if kind not in KINDS:
        return
    if decision == "always":
        set_level(character_id, kind, "always")
    if state is None:
        return
    if decision in ("session", "always"):
        state["room_grants"] = set(state.get("room_grants") or ()) | {kind}
        state["room_denials"] = set(state.get("room_denials") or ()) - {kind}
    elif decision == "deny":
        state["room_denials"] = set(state.get("room_denials") or ()) | {kind}


def reset_session(state) -> None:
    if state is None:
        return
    for key in ("room_grants", "room_denials", "room_reads", "room_web_ok_trace"):
        state.pop(key, None)


class _Pending:
    def __init__(self) -> None:
        self.id = uuid.uuid4().hex[:16]
        self.event = threading.Event()
        self.decision: str | None = None


_pending: dict[str, _Pending] = {}


def resolve(request_id: str, decision: str) -> bool:
    if decision not in DECISIONS:
        return False
    with _lock:
        p = _pending.get(str(request_id))
        if p is None or p.event.is_set():
            return False
        p.decision = decision
        p.event.set()
    return True


def ask_and_wait(send, payload: dict, *, timeout: float = ASK_TIMEOUT_S,
                 cancelled=None) -> str | None:
    p = _Pending()
    with _lock:
        _pending[p.id] = p
    try:
        send({"type": "room_approval", "id": p.id, "timeout": int(timeout), **payload})
        deadline = time.monotonic() + timeout
        while not p.event.wait(0.2):
            if time.monotonic() >= deadline or (cancelled is not None and cancelled()):
                break
        return p.decision
    finally:
        with _lock:
            _pending.pop(p.id, None)
        try:
            send({"type": "room_approval_closed", "id": p.id,
                  "decision": p.decision or "timeout"})
        except Exception:
            pass
