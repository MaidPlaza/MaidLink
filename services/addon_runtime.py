from __future__ import annotations

import json
import sys
import threading
import time
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Callable

from services import addon_api as _api
from services import addon_state as _store
from services import widget_field as _field

MEMORY_LIMIT = 32 * 1024 * 1024
MAX_CODE_BYTES = 512 * 1024
MAX_FAILURES = 5
NOTICE_INTERVAL_S = 5.0
SOUND_INTERVAL_S = 1.0
SAY_INTERVAL_S = 1.0
RECENT_MESSAGES = 6
RECENT_CHARS = 2000
LOG_MAX_BYTES = 256 * 1024

TIMEOUTS = {
    "load": 1.0,
    _api.KIND_TOOL: 1.0,
    _api.EVENT_PROMPT: 0.1,
    _api.EVENT_TURN_START: 0.5,
    _api.EVENT_TURN_END: 0.5,
    _api.EVENT_TURN_CANCELLED: 0.5,
    _api.EVENT_TOOL_STARTED: 0.2,
    _api.EVENT_TOOL_DONE: 0.2,
    _api.EVENT_TIMER: 0.5,
    _api.EVENT_OUTPUT: 0.2,
    _api.EVENT_INPUT: 0.2,
    _api.EVENT_CONTEXT: 0.5,
    _api.KIND_ACTION: 0.5,
    _api.KIND_COMMAND: 0.5,
    _api.KIND_PANEL: 0.2,
}

BOOTSTRAP_JS = r"""
(() => {
  'use strict';
  const kill = ['WebAssembly', 'SharedArrayBuffer', 'Atomics', 'ArrayBuffer', 'DataView',
    'Int8Array', 'Uint8Array', 'Uint8ClampedArray', 'Int16Array', 'Uint16Array',
    'Int32Array', 'Uint32Array', 'Float16Array', 'Float32Array', 'Float64Array',
    'BigInt64Array', 'BigUint64Array', 'FinalizationRegistry', 'WeakRef'];
  for (const n of kill) { try { delete globalThis[n]; } catch (e) {} }
  for (const n of ['setTimeout', 'clearTimeout', '__timer_manager']) {
    try { globalThis[n] = undefined; } catch (e) {}
  }
  const logs = [];
  const show = (a) => {
    if (typeof a === 'string') return a;
    try { return JSON.stringify(a); } catch (e) { return String(a); }
  };
  const put = (level) => (...args) => {
    if (logs.length < 50) logs.push((level + ' ' + args.map(show).join(' ')).slice(0, 300));
  };
  const con = Object.freeze({ log: put('log'), info: put('info'), warn: put('warn'),
                              error: put('error'), debug: put('debug') });
  Object.defineProperty(globalThis, 'console', { value: con, writable: false, configurable: false });

  const reg = { tool: new Map(), event: new Map(), action: new Map(), command: new Map(), panel: null };
  const EVENTS = new Set(%EVENTS%);
  const NAME = /^[a-z][a-z0-9_]{0,40}$/;
  let sealed = false;
  const check = (what, name, fn) => {
    if (sealed) throw new Error(what + ': обработчики регистрируются только при загрузке аддона');
    if (typeof fn !== 'function') throw new TypeError(what + ': нужна функция');
    if (name !== null && !NAME.test(String(name))) throw new TypeError(what + ': плохое имя «' + name + '»');
  };
  const addon = Object.freeze({
    tool(name, fn) { check('addon.tool', name, fn); reg.tool.set(String(name), fn); },
    on(event, fn) {
      check('addon.on', event, fn);
      if (!EVENTS.has(event)) throw new TypeError('addon.on: незнакомое событие «' + event + '»');
      reg.event.set(event, fn);
    },
    action(name, fn) { check('addon.action', name, fn); reg.action.set(String(name), fn); },
    command(name, fn) { check('addon.command', name, fn); reg.command.set(String(name), fn); },
    panel(fn) { check('addon.panel', null, fn); reg.panel = fn; },
  });
  Object.defineProperty(globalThis, 'addon', { value: addon, writable: false, configurable: false });

  const call = (kind, name, input) => {
    logs.length = 0;
    const fn = kind === 'panel' ? reg.panel : (reg[kind] ? reg[kind].get(name) : undefined);
    if (typeof fn !== 'function') {
      return JSON.stringify({ ok: false, error: 'нет обработчика ' + kind + ' «' + name + '»', logs: [] });
    }
    try {
      const ctx = JSON.parse(input);
      const r = (kind === 'tool' || kind === 'action' || kind === 'command') ? fn(ctx.args || {}, ctx) : fn(ctx);
      if (r && typeof r.then === 'function') {
        throw new Error('обработчик вернул Promise: обработчики должны быть синхронными');
      }
      return JSON.stringify({ ok: true, value: r === undefined ? null : r, logs: logs.slice() });
    } catch (e) {
      const text = (e && e.stack) ? String(e.stack) : String(e);
      return JSON.stringify({ ok: false, error: text.slice(0, 1000), logs: logs.slice() });
    }
  };
  const seal = () => {
    sealed = true;
    return JSON.stringify({ tools: [...reg.tool.keys()], events: [...reg.event.keys()],
                            actions: [...reg.action.keys()], commands: [...reg.command.keys()],
                            panel: !!reg.panel,
                            logs: logs.splice(0) });
  };
  Object.defineProperty(globalThis, '__maid_call', { value: call, writable: false, configurable: false });
  Object.defineProperty(globalThis, '__maid_seal', { value: seal, writable: false, configurable: false });
})();
""".replace("%EVENTS%", json.dumps(list(_api.EVENTS)))


class AddonCodeError(Exception):
    pass


@dataclass
class _Engine:
    addon_id: str
    signature: tuple
    character_id: str
    ctx: object
    handlers: dict
    lock: threading.Lock = field(default_factory=threading.Lock)
    broken: bool = False


@dataclass
class CallResult:
    ok: bool
    effects: _api.Effects | None = None
    panel: dict | None = None
    error: str = ""


_engines: dict[str, _Engine] = {}
_failures: dict[str, int] = {}
_last_notice: dict[str, float] = {}
_registry_lock = threading.Lock()

on_auto_disable: Callable[[str, str], None] | None = None
session_provider: Callable[[dict | None], dict] | None = None
_last_sound: dict[str, float] = {}
_last_say: dict[str, float] = {}


def available() -> bool:
    try:
        import py_mini_racer
        return True
    except Exception:
        return False


def log_path(root: Path, addon_id: str) -> Path:
    return Path(root) / "logs" / "addons" / f"{_store._safe(addon_id)}.log"


def journal(root: Path, addon_id: str, *lines: str) -> None:
    if not lines:
        return
    p = log_path(root, addon_id)
    try:
        p.parent.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        with p.open("a", encoding="utf-8") as f:
            for line in lines:
                f.write(f"{stamp} {line}\n")
        if p.stat().st_size > LOG_MAX_BYTES:
            tail = p.read_bytes()[-LOG_MAX_BYTES // 2:]
            cut = tail.find(b"\n")
            p.write_bytes(tail[cut + 1:] if cut >= 0 else tail)
    except OSError:
        pass


def _signature(addon) -> tuple:
    from services import addons as _addons
    code = _addons.addon_path(addon, addon.api.code)
    try:
        st = code.stat() if code else None
    except OSError:
        st = None
    man = addon.root / "addon.yaml" if addon.root else None
    try:
        mst = man.stat() if man else None
    except OSError:
        mst = None
    return (str(code), st and st.st_mtime_ns, st and st.st_size,
            mst and mst.st_mtime_ns)


def _close(eng: _Engine | None) -> None:
    if eng is None:
        return
    if not eng.lock.acquire(timeout=3):
        return
    try:
        eng.ctx.close()
    except Exception:
        pass
    finally:
        eng.lock.release()


def reset(addon_id: str | None = None) -> None:
    with _registry_lock:
        ids = [addon_id] if addon_id else list(_engines)
        for i in ids:
            _close(_engines.pop(i, None))
    _cancel_timers(addon_id)
    drop_ask(addon_id)
    events = sys.modules.get("services.addon_events")
    if events is not None:
        events.invalidate()


def _cancel_timers(addon_id: str | None) -> None:
    events = sys.modules.get("services.addon_events")
    if events is not None:
        events.cancel_timers(addon_id)


def _load(root: Path, addon, character_id: str) -> _Engine:
    from py_mini_racer import MiniRacer
    from services import addons as _addons
    code_path = _addons.addon_path(addon, addon.api.code)
    if code_path is None or not code_path.is_file():
        raise AddonCodeError(f"нет файла кода {addon.api.code}")
    raw = code_path.read_bytes()
    if len(raw) > MAX_CODE_BYTES:
        raise AddonCodeError(f"код больше {MAX_CODE_BYTES // 1024} КБ")
    source = raw.decode("utf-8-sig")
    ctx = MiniRacer()
    try:
        ctx.set_hard_memory_limit(MEMORY_LIMIT)
        ctx.eval(BOOTSTRAP_JS, timeout_sec=TIMEOUTS["load"])
        ctx.eval(source, timeout_sec=TIMEOUTS["load"])
        handlers = json.loads(ctx.call("__maid_seal", timeout_sec=TIMEOUTS["load"]))
        ctx.eval("0", timeout_sec=TIMEOUTS["load"])
    except Exception as e:
        _close_ctx(ctx)
        raise AddonCodeError(f"код не загрузился: {_short(e)}") from None
    logs = handlers.pop("logs", None) or []
    if logs:
        journal(root, addon.id, *[f"[загрузка] {line}" for line in logs])
    declared = {t["name"] for t in addon.api.tools}
    extra = sorted(set(handlers.get("tools") or []) - declared)
    if extra:
        journal(root, addon.id, "инструменты без описания в манифесте не вызываются: "
                + ", ".join(extra))
    declared = {c["name"] for c in addon.api.commands}
    extra = sorted(set(handlers.get("commands") or []) - declared)
    if extra:
        journal(root, addon.id, "команды без описания в манифесте не вызываются: "
                + ", ".join(extra))
    return _Engine(addon.id, _signature(addon), character_id, ctx, handlers)


def _close_ctx(ctx) -> None:
    try:
        ctx.close()
    except Exception:
        pass


def _short(e: BaseException) -> str:
    text = str(e).strip().splitlines()
    head = text[0] if text else ""
    return f"{type(e).__name__}: {head}"[:300]


def _engine(root: Path, addon, character_id: str) -> _Engine:
    sig = _signature(addon)
    code_changed = False
    with _registry_lock:
        eng = _engines.get(addon.id)
        if eng is not None and (eng.broken or eng.signature != sig
                                or eng.character_id != character_id):
            code_changed = eng.signature != sig
            _close(_engines.pop(addon.id, None))
            eng = None
        if eng is None:
            eng = _load(root, addon, character_id)
            _engines[addon.id] = eng
    if code_changed:
        _cancel_timers(addon.id)
    return eng


def handlers(root: Path, addon, character_id: str = "") -> dict:
    return dict(_engine(root, addon, character_id).handlers)


def character_id_of(state: dict | None) -> str:
    return str((state or {}).get("character_id") or "")


def character_snapshot(state: dict | None) -> dict:
    state = state or {}
    ch, persona, identity = state.get("character"), state.get("persona"), state.get("identity")
    name = getattr(ch, "name", None)
    if name is None and isinstance(ch, dict):
        name = ch.get("name")
    try:
        tier = getattr(persona, "tier", None)
    except Exception:
        tier = None
    return {"id": character_id_of(state), "name": name or "",
            "tier": tier or "", "mood": getattr(identity, "mood_state", None) or ""}


def recent_messages(state: dict | None) -> list[dict]:
    history = (state or {}).get("history")
    if history is None:
        return []
    try:
        msgs = history.get_last_n(RECENT_MESSAGES * 2)
    except Exception:
        return []
    out = []
    for m in msgs:
        role, text = m.get("role"), m.get("content")
        if role in ("user", "assistant") and isinstance(text, str) and text.strip():
            if (m.get("mood") or {}).get("kind") == "marker":
                continue
            out.append({"role": role, "text": text[:RECENT_CHARS]})
    return out[-RECENT_MESSAGES:]


def app_info() -> dict:
    try:
        from app_paths import app_version
        version = app_version()
    except Exception:
        version = ""
    return {"version": version, "api": _api.API_VERSION}


def session_info(state: dict | None) -> dict:
    info = {"generating": False, "model": "", "provider": "", "voice": False}
    if session_provider is not None:
        try:
            got = session_provider(state) or {}
            info.update({k: got[k] for k in info if k in got})
        except Exception:
            pass
    return info


def build_input(root: Path, addon, perms: set[str], state: dict | None,
                extra: dict | None = None) -> dict:
    inp = {"addon": {"id": addon.id},
           "now": datetime.now().isoformat(timespec="seconds"),
           "settings": _store.settings_values(root, addon),
           "app": app_info()}
    cid = character_id_of(state)
    if _api.PERM_STORAGE in perms:
        inp["storage"] = _store.load_storage(root, addon.id, cid)
    if _api.PERM_READ_CHARACTER in perms:
        inp["character"] = character_snapshot(state)
    if _api.PERM_READ_CHAT in perms:
        inp["recent"] = recent_messages(state)
    if _api.PERM_READ_SESSION in perms:
        inp["session"] = session_info(state)
    if _api.PERM_PANEL in perms:
        inp["panel"] = _field.panel_flags(cid, addon.id)
    for key, value in (extra or {}).items():
        if key == "turn" and _api.PERM_READ_CHAT not in perms:
            continue
        inp[key] = value
    return inp


def call(root: Path, addon, kind: str, name: str, *, state: dict | None = None,
         extra: dict | None = None, perms: set[str] | None = None) -> CallResult | None:
    if not available() or not addon.api.code:
        return None
    if perms is None:
        from services import addons as _addons
        perms = _addons.granted_permissions(root, addon)
    cid = character_id_of(state)
    try:
        eng = _engine(root, addon, cid)
    except AddonCodeError as e:
        return _failed(root, addon, str(e))
    js_kind = _api.KIND_EVENT if kind == _api.KIND_EVENT else kind
    if not _has_handler(eng, addon, js_kind, name):
        return None
    budget = TIMEOUTS.get(name if kind == _api.KIND_EVENT else kind, 0.5)
    try:
        payload = json.dumps(build_input(root, addon, perms, state, extra), ensure_ascii=False)
    except (TypeError, ValueError) as e:
        return _failed(root, addon, f"вход не собрался: {e}")
    error = ""
    out = None
    with eng.lock:
        started = time.perf_counter()
        try:
            out = eng.ctx.call("__maid_call", js_kind, name, payload, timeout_sec=budget)
            left = max(0.02, budget - (time.perf_counter() - started))
            eng.ctx.eval("0", timeout_sec=left)
        except Exception as e:
            eng.broken = True
            error = "время вышло" if "Timeout" in type(e).__name__ else _short(e)
            if "OOM" in type(e).__name__:
                error = "память кончилась"
    if error:
        return _failed(root, addon, f"{kind} {name}: {error}")
    try:
        data = json.loads(out) if isinstance(out, str) else None
        if not isinstance(data, dict):
            raise ValueError("ответ — не объект")
    except ValueError as e:
        return _failed(root, addon, f"{kind} {name}: непонятный ответ ({e})")
    logs = data.get("logs") or []
    if logs:
        journal(root, addon.id, *[f"[{kind} {name}] {line}" for line in logs[:50]])
    if not data.get("ok"):
        return _failed(root, addon, f"{kind} {name}: {str(data.get('error'))[:1000]}")
    _failures.pop(addon.id, None)
    value = data.get("value")
    if kind == _api.KIND_PANEL:
        tree, notes = _api.clean_panel(value)
        if notes:
            journal(root, addon.id, *[f"[панель] {n}" for n in notes])
        return CallResult(ok=tree is not None, panel=tree, error="; ".join(notes))
    eff = _api.clean_effects(kind, name, value, perms)
    if eff.dropped:
        journal(root, addon.id, *[f"[{kind} {name}] отброшено: {d}" for d in eff.dropped])
    return CallResult(ok=True, effects=eff)


def _has_handler(eng: _Engine, addon, js_kind: str, name: str) -> bool:
    h = eng.handlers
    if js_kind == _api.KIND_TOOL:
        return name in (h.get("tools") or []) and any(t["name"] == name for t in addon.api.tools)
    if js_kind == _api.KIND_EVENT:
        return name in (h.get("events") or [])
    if js_kind == _api.KIND_ACTION:
        return name in (h.get("actions") or [])
    if js_kind == _api.KIND_COMMAND:
        return (name in (h.get("commands") or [])
                and any(c["name"] == name for c in addon.api.commands))
    if js_kind == _api.KIND_PANEL:
        return bool(h.get("panel"))
    return False


def _failed(root: Path, addon, error: str) -> CallResult:
    n = _failures.get(addon.id, 0) + 1
    _failures[addon.id] = n
    journal(root, addon.id, f"ошибка ({n}/{MAX_FAILURES}): {error}")
    print(f"[addons] {addon.id}: {error[:200]}")
    if n >= MAX_FAILURES:
        _failures.pop(addon.id, None)
        reason = f"Код аддона {MAX_FAILURES} раз подряд не сработал. Последняя ошибка: {error[:200]}"
        try:
            from services import addons as _addons
            _addons.mark_failed(root, addon.id, reason)
        except Exception as e:
            print(f"[addons] {addon.id}: не выключен: {e}")
        reset(addon.id)
        if on_auto_disable is not None:
            try:
                on_auto_disable(addon.id, reason)
            except Exception:
                pass
    return CallResult(ok=False, error=error)


_asks: dict[str, dict] = {}
_asks_lock = threading.Lock()


def open_ask(addon_id: str, kind: str, spec: dict, character_id: str) -> str:
    import secrets
    token = secrets.token_urlsafe(12)
    with _asks_lock:
        _asks[addon_id] = dict(spec, kind=kind, token=token, character_id=character_id,
                               expires=time.monotonic() + _api.ASK_TTL_S)
    return token


def take_ask(addon_id: str, token: str, character_id: str) -> tuple[dict | None, str]:
    with _asks_lock:
        ask = _asks.get(addon_id)
        if not ask or not token or ask["token"] != token:
            return None, "аддон уже не ждёт этого ответа"
        del _asks[addon_id]
    if ask["expires"] < time.monotonic():
        return None, "окно устарело — повторите действие"
    if ask["character_id"] != character_id:
        return None, "окно устарело: сменился персонаж"
    return ask, ""


def drop_ask(addon_id: str | None = None, token: str | None = None) -> None:
    with _asks_lock:
        if addon_id is None:
            _asks.clear()
        elif token is None or (_asks.get(addon_id) or {}).get("token") == token:
            _asks.pop(addon_id, None)


def apply_effects(root: Path, addon, eff: _api.Effects, state: dict | None) -> dict:
    cid = character_id_of(state)
    if eff.storage is not None:
        if cid:
            _store.save_storage(root, addon.id, cid, eff.storage)
        else:
            journal(root, addon.id, "хранилище не записано: персонаж не выбран")
    notice = eff.notice
    if notice:
        now = time.monotonic()
        if now - _last_notice.get(addon.id, -1e9) < NOTICE_INTERVAL_S:
            journal(root, addon.id, f"плашка пропущена (чаще раза в {NOTICE_INTERVAL_S:.0f} с)")
            notice = None
        else:
            _last_notice[addon.id] = now
    if eff.timers:
        from services import addon_events as _events
        _events.apply_timers(root, addon, eff.timers, cid)
    sound = eff.sound
    if sound:
        now = time.monotonic()
        if now - _last_sound.get(addon.id, -1e9) < SOUND_INTERVAL_S:
            journal(root, addon.id, f"звук пропущен (чаще раза в {SOUND_INTERVAL_S:.0f} с)")
            sound = None
        else:
            _last_sound[addon.id] = now
    dialog = imp = None
    if eff.dialog:
        d = eff.dialog
        dialog = {k: v for k, v in d.items() if k not in ("action", "args")}
        dialog["token"] = open_ask(addon.id, d["kind"], d, cid)
    elif eff.import_:
        i = eff.import_
        imp = {"accept": i["accept"], "title": i["title"],
               "token": open_ask(addon.id, "import", i, cid)}
    say = None
    if eff.interact:
        item = next((i for i in addon.api.interactions if i["id"] == eff.interact), None)
        now = time.monotonic()
        if item is None:
            journal(root, addon.id, f"interact: действия «{eff.interact}» нет в interactions манифеста")
        elif now - _last_say.get(addon.id, -1e9) < SAY_INTERVAL_S:
            journal(root, addon.id, f"действие пропущено (чаще раза в {SAY_INTERVAL_S:.0f} с)")
        else:
            from services import addon_input as _ai
            _last_say[addon.id] = now
            say = _ai.chip(_ai.fill(item["token"], _ai.name_fields(state)))
    return {"notice": notice, "panel": bool(eff.panel or eff.open_panel), "sound": sound,
            "reply": eff.reply, "open": bool(eff.open_panel), "dialog": dialog,
            "export": eff.export, "import": imp, "say": say}


def render_panel(root: Path, addon, state: dict | None) -> dict | None:
    from services import addons as _addons
    perms = _addons.granted_permissions(root, addon)
    if _api.PERM_PANEL not in perms:
        return None
    res = call(root, addon, _api.KIND_PANEL, "panel", state=state, perms=perms)
    return res.panel if res and res.ok else None
