from __future__ import annotations

import heapq
import itertools
import json
import queue
import threading
import time
from dataclasses import dataclass
from typing import Callable

from services import addon_api as _api
from services import addon_runtime as _rt

QUEUE_MAX = 256
CODE_ADDONS_TTL_S = 3.0
TOOL_TEXT_CHARS = 2000

state_provider: Callable[[], dict | None] = lambda: None
deliver: Callable[[object, dict, dict | None], None] | None = None

_queue: queue.Queue = queue.Queue(maxsize=QUEUE_MAX)
_worker: threading.Thread | None = None
_worker_lock = threading.Lock()
_full_warned = False
_code_on = [0.0, False]


def _root():
    from app_paths import PROJECT_ROOT
    return PROJECT_ROOT


def invalidate() -> None:
    _code_on[0] = 0.0


def _code_addons_on() -> bool:
    now = time.monotonic()
    if _code_on[0] and now - _code_on[0] < CODE_ADDONS_TTL_S:
        return _code_on[1]
    try:
        from services import addons as _addons
        on = any(a.api.code for a in _addons.enabled_addons(_root()))
    except Exception:
        on = False
    _code_on[0], _code_on[1] = now, on
    return on


def emit(event: str, *, state: dict | None = None, data: dict | None = None,
         turn: dict | None = None, only: str | None = None) -> None:
    global _full_warned
    if event not in _api.EVENTS or event in _api.INLINE_EVENTS:
        return
    if not _rt.available() or not _code_addons_on():
        return
    try:
        _queue.put_nowait((event, state, dict(data or {}), turn, only))
    except queue.Full:
        if not _full_warned:
            _full_warned = True
            print("[addons] очередь событий переполнена — лишние события пропущены")
        return
    _ensure_worker()


def _ensure_worker() -> None:
    global _worker
    with _worker_lock:
        if _worker is None or not _worker.is_alive():
            _worker = threading.Thread(target=_loop, name="addon-events", daemon=True)
            _worker.start()


def _loop() -> None:
    while True:
        item = _queue.get()
        try:
            dispatch(*item)
        except Exception as e:
            print(f"[addons] событие {item[0]}: {type(e).__name__}: {e}")
        finally:
            _queue.task_done()


def wait_idle(timeout: float = 5.0) -> bool:
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        if _queue.unfinished_tasks == 0:
            return True
        time.sleep(0.01)
    return False


def _cut(value, limit: int = TOOL_TEXT_CHARS):
    if isinstance(value, str):
        return value[:limit]
    try:
        text = json.dumps(value, ensure_ascii=False)
    except (TypeError, ValueError):
        return None
    return value if len(text) <= limit else text[:limit]


def _event_input(event: str, data: dict, perms: set[str]) -> dict:
    out = {"type": event}
    if event in _api.TOOL_EVENTS:
        for k in ("name", "status", "ms", "error"):
            if k in data:
                out[k] = data[k]
        if _api.PERM_READ_TOOLS in perms:
            if "args" in data:
                out["args"] = _cut(data["args"])
            if "result" in data:
                out["result"] = _cut(data["result"])
        return out
    out.update({k: v for k, v in data.items() if k not in ("args", "result")})
    return out


def _wants(event: str, perms: set[str]) -> bool:
    if event in _api.TOOL_EVENTS:
        return bool(perms & {_api.PERM_TOOL_EVENTS, _api.PERM_READ_TOOLS})
    return True


def dispatch(event: str, state: dict | None, data: dict | None = None,
             turn: dict | None = None, only: str | None = None) -> list[str]:
    from services import addons as _addons
    root = _root()
    done: list[str] = []
    for a in _addons.enabled_addons(root):
        if not a.api.code or (only and a.id != only):
            continue
        perms = _addons.granted_permissions(root, a)
        if not _wants(event, perms):
            continue
        extra = {"event": _event_input(event, data or {}, perms)}
        if turn is not None:
            extra["turn"] = turn
        res = _rt.call(root, a, _api.KIND_EVENT, event, state=state, extra=extra, perms=perms)
        if res is None or not res.ok or res.effects is None:
            continue
        done.append(a.id)
        out = _rt.apply_effects(root, a, res.effects, state)
        if deliver is not None and (out.get("notice") or out.get("panel") or out.get("sound")):
            try:
                deliver(a, out, state)
            except Exception as e:
                print(f"[addons] {a.id}: доставка в окно: {type(e).__name__}: {e}")
    return done


@dataclass
class _Timer:
    addon_id: str
    timer_id: str
    character_id: str
    due: float
    every: float | None
    gen: int
    count: int = 0


_timers: dict[tuple[str, str], _Timer] = {}
_heap: list[tuple[float, int, tuple[str, str], int]] = []
_cv = threading.Condition()
_gen = itertools.count(1)
_seq = itertools.count()
_scheduler: threading.Thread | None = None


def apply_timers(root, addon, specs: list[dict], character_id: str) -> None:
    notes: list[str] = []
    with _cv:
        for spec in specs:
            key = (addon.id, spec["id"])
            if spec.get("cancel"):
                _timers.pop(key, None)
                continue
            mine = sum(1 for k in _timers if k[0] == addon.id)
            if key not in _timers and mine >= _api.MAX_TIMERS:
                notes.append(f"таймер «{spec['id']}» не поставлен: уже {_api.MAX_TIMERS}")
                continue
            t = _Timer(addon.id, spec["id"], character_id,
                       time.monotonic() + spec["after"], spec.get("every"), next(_gen))
            _timers[key] = t
            heapq.heappush(_heap, (t.due, next(_seq), key, t.gen))
        _cv.notify()
    if notes:
        _rt.journal(root, addon.id, *notes)
    if specs:
        _ensure_scheduler()


def cancel_timers(addon_id: str | None = None) -> None:
    with _cv:
        for key in [k for k in _timers if addon_id is None or k[0] == addon_id]:
            _timers.pop(key, None)
        _cv.notify()


def active_timers(addon_id: str) -> list[str]:
    with _cv:
        return sorted(k[1] for k in _timers if k[0] == addon_id)


def _ensure_scheduler() -> None:
    global _scheduler
    with _worker_lock:
        if _scheduler is None or not _scheduler.is_alive():
            _scheduler = threading.Thread(target=_schedule_loop, name="addon-timers", daemon=True)
            _scheduler.start()


def _next_due() -> _Timer | None:
    while True:
        while _heap:
            due, _s, key, gen = _heap[0]
            t = _timers.get(key)
            if t is None or t.gen != gen:
                heapq.heappop(_heap)
                continue
            break
        if not _heap:
            _cv.wait()
            continue
        due, _s, key, gen = _heap[0]
        wait = due - time.monotonic()
        if wait > 0:
            _cv.wait(wait)
            continue
        heapq.heappop(_heap)
        t = _timers[key]
        t.count += 1
        if t.every:
            t.due = time.monotonic() + t.every
            heapq.heappush(_heap, (t.due, next(_seq), key, t.gen))
        else:
            _timers.pop(key, None)
        return t


def _schedule_loop() -> None:
    while True:
        with _cv:
            t = _next_due()
            fired = (t.addon_id, t.timer_id, t.character_id, t.count)
        try:
            _fire(*fired)
        except Exception as e:
            print(f"[addons] таймер {fired[0]}/{fired[1]}: {type(e).__name__}: {e}")


def _fire(addon_id: str, timer_id: str, character_id: str, count: int) -> None:
    state = state_provider()
    if _rt.character_id_of(state) != character_id:
        with _cv:
            _timers.pop((addon_id, timer_id), None)
        _rt.journal(_root(), addon_id, f"таймер «{timer_id}» снят: сменился персонаж")
        return
    emit(_api.EVENT_TIMER, state=state, data={"id": timer_id, "count": count}, only=addon_id)
