from __future__ import annotations

import json
import os
import sys
import threading
import time

usage_log_path = None
USAGE_LOG_MAX_BYTES = 2 * 1024 * 1024
_usage_log_lock = threading.Lock()


def log_usage(**row) -> None:
    path = usage_log_path
    if not path:
        return
    try:
        with _usage_log_lock:
            path.parent.mkdir(parents=True, exist_ok=True)
            if path.exists() and path.stat().st_size > USAGE_LOG_MAX_BYTES:
                os.replace(path, path.with_name(path.name + ".1"))
            with open(path, "a", encoding="utf-8") as f:
                f.write(json.dumps({"t": time.strftime("%Y-%m-%d %H:%M:%S"), **row},
                                   ensure_ascii=False) + "\n")
    except Exception:
        pass


PRINT_KEEP = 8


def _part_chars(message: dict) -> int:
    n = 0
    content = message.get("content")
    if isinstance(content, str):
        n += len(content)
    elif isinstance(content, list):
        for part in content:
            if isinstance(part, dict) and isinstance(part.get("text"), str):
                n += len(part["text"])
    if message.get("tool_calls"):
        n += len(json.dumps(message["tool_calls"], ensure_ascii=False, default=str))
    return n


def request_print(body: dict) -> list[tuple[str, str, int]]:
    import hashlib

    def _h(obj) -> str:
        return hashlib.md5(json.dumps(obj, ensure_ascii=False, sort_keys=True,
                                      default=str).encode("utf-8")).hexdigest()

    parts: list[tuple[str, str, int]] = []
    tools = body.get("tools")
    if tools:
        parts.append(("tools", _h(tools),
                      len(json.dumps(tools, ensure_ascii=False, default=str))))
    for i, m in enumerate(body.get("messages") or []):
        if not isinstance(m, dict):
            continue
        role = str(m.get("role") or "")
        name = "system" if role == "system" and i == 0 else f"{role}#{i}"
        parts.append((name, _h(m), _part_chars(m)))
    return parts


def common_prefix(parts: list, prev: list) -> tuple[int, str]:
    same = 0
    for i, part in enumerate(parts):
        if i >= len(prev):
            return same, ""
        if prev[i][1] != part[1]:
            return same, part[0]
        same += part[2]
    return same, ""


class PrefixTracker:
    def __init__(self, keep: int = PRINT_KEEP):
        self._keep = keep
        self._recent: dict = {}
        self._lock = threading.Lock()

    def note(self, line, parts: list, now: float | None = None) -> dict:
        now = time.monotonic() if now is None else now
        out: dict = {"chars": sum(p[2] for p in parts), "same": 0, "brk": ""}
        with self._lock:
            recent = self._recent.setdefault(line, [])
            best = None
            for at, prev in recent:
                same, brk = common_prefix(parts, prev)
                if best is None or same >= best[0]:
                    best = (same, brk, at)
            if best is not None:
                out["same"], out["brk"] = best[0], best[1]
                out["age"] = round(now - best[2], 1)
            recent.append((now, parts))
            del recent[:-self._keep]
        return out


def is_remote(llm_config) -> bool:
    return bool((getattr(llm_config, "remote_base", "") or "").strip())


def api_key(env_name: str) -> str:
    name = (env_name or "").strip()
    if not name:
        return ""
    key = os.environ.get(name, "").strip()
    if not key and sys.platform == "win32":
        try:
            import winreg
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Environment") as k:
                key = str(winreg.QueryValueEx(k, name)[0]).strip()
        except OSError:
            key = ""
    return key


def store_api_key(env_name: str, key: str) -> None:
    name = (env_name or "").strip()
    if not name:
        raise ValueError("не задано имя переменной ключа")
    key = (key or "").strip()
    if sys.platform == "win32":
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Environment", 0,
                            winreg.KEY_SET_VALUE) as k:
            if key:
                winreg.SetValueEx(k, name, 0, winreg.REG_SZ, key)
            else:
                try:
                    winreg.DeleteValue(k, name)
                except FileNotFoundError:
                    pass
    if key:
        os.environ[name] = key
    else:
        os.environ.pop(name, None)


def provider_name(llm_config) -> str:
    return base_name(_base(llm_config))


def base_name(base: str) -> str:
    from config import cloud_host
    return cloud_host(base)


def needs_key(base: str) -> bool:
    import ipaddress
    from urllib.parse import urlsplit
    try:
        host = (urlsplit((base or "").strip()).hostname or "").lower()
    except ValueError:
        return True
    if host == "localhost" or host.endswith(".localhost"):
        return False
    try:
        ip = ipaddress.ip_address(host)
    except ValueError:
        return True
    return not (ip.is_loopback or ip.is_private)


def probe(base: str, key: str) -> tuple[bool | None, list[str]]:
    import httpx
    from config import normalize_cloud_base
    try:
        r = httpx.get(f"{normalize_cloud_base(base)}/models", timeout=10.0,
                      headers={"Authorization": f"Bearer {key}"} if key else {})
    except (httpx.HTTPError, httpx.InvalidURL, ValueError):
        return None, []
    if r.status_code == 401:
        return False, []
    if r.status_code != 200:
        return None, []
    ids: list[str] = []
    try:
        data = r.json()
        items = data.get("data") if isinstance(data, dict) else data
        for item in items if isinstance(items, list) else []:
            name = item.get("id") if isinstance(item, dict) else item
            if isinstance(name, str) and name.strip():
                ids.append(name.strip())
    except Exception:
        ids = []
    return True, ids


def request_cost(llm_config, prompt: int, cached: int, completion: int) -> float | None:
    rates = getattr(llm_config, "remote_pricing", None) or {}
    if not rates:
        return None
    cached = max(0, min(int(cached or 0), int(prompt or 0)))
    return ((int(prompt or 0) - cached) * float(rates.get("input") or 0.0)
            + cached * float(rates.get("cached") or 0.0)
            + int(completion or 0) * float(rates.get("output") or 0.0)) / 1_000_000


IMAGE_TURN_MARKER = "*отправляет снимок*"
_FRAME_NOTE = ("[Служебная вставка, не слова ⟪собеседника|собеседницы⟫: это снимок из твоего "
               "сообщения выше — так он выглядит на самом деле.]")
_USER_IMAGE_NOTE = "[изображение — эта модель картинок не видит]"
_FRAME_NOTE_MANY = ("[Служебная вставка, не слова ⟪собеседника|собеседницы⟫: это снимки из твоих "
                    "сообщений выше, по порядку, — так они выглядят на самом деле.]")


def strict_messages(messages: list[dict], images: bool = True) -> list[dict]:
    out: list[dict] = []
    pending: list[str] = []
    frames: list[dict] = []
    n = 0
    for m in messages:
        role = m.get("role")
        if role == "assistant" and isinstance(m.get("content"), list):
            text_parts: list[str] = []
            for part in m["content"]:
                if not isinstance(part, dict):
                    continue
                if part.get("type") == "image_url":
                    if images:
                        frames.append(part)
                    text_parts.append(IMAGE_TURN_MARKER)
                elif part.get("type") == "text" and (part.get("text") or "").strip():
                    text_parts.append(part["text"].strip())
            m = dict(m)
            m["content"] = "\n".join(text_parts)
        elif role == "user" and not images and isinstance(m.get("content"), list):
            text_parts = []
            for part in m["content"]:
                if not isinstance(part, dict):
                    continue
                if part.get("type") == "image_url":
                    text_parts.append(_USER_IMAGE_NOTE)
                elif part.get("type") == "text" and (part.get("text") or "").strip():
                    text_parts.append(part["text"].strip())
            m = dict(m)
            m["content"] = "\n".join(text_parts)
        elif role == "user" and frames:
            note = {"type": "text", "text": _FRAME_NOTE_MANY if len(frames) > 1 else _FRAME_NOTE}
            own = m.get("content")
            own_parts = (list(own) if isinstance(own, list)
                         else [{"type": "text", "text": own or ""}])
            m = dict(m)
            m["content"] = frames + [note] + own_parts
            frames = []
        if role == "assistant" and m.get("tool_calls"):
            calls = []
            pending = []
            for tc in m["tool_calls"]:
                fn = tc.get("function") or {}
                args = fn.get("arguments")
                if not isinstance(args, str):
                    args = json.dumps(args or {}, ensure_ascii=False, default=str)
                n += 1
                cid = str(tc.get("id") or f"call_{n}")
                calls.append({"id": cid, "type": "function",
                              "function": {"name": fn.get("name") or "", "arguments": args}})
                pending.append(cid)
            nm = dict(m)
            nm["tool_calls"] = calls
            if nm.get("content") is None:
                nm["content"] = ""
            out.append(nm)
        elif role == "tool":
            nm = dict(m)
            cid = nm.get("tool_call_id")
            if cid in pending:
                pending.remove(cid)
            elif pending:
                nm["tool_call_id"] = pending.pop(0)
            elif not cid:
                n += 1
                nm["tool_call_id"] = f"call_{n}"
            c = nm.get("content")
            if not isinstance(c, str):
                nm["content"] = "" if c is None else json.dumps(c, ensure_ascii=False,
                                                                default=str)
            out.append(nm)
        elif m.get("content") is None:
            nm = dict(m)
            nm["content"] = ""
            out.append(nm)
        else:
            out.append(m)
    if frames:
        note = {"type": "text", "text": _FRAME_NOTE_MANY if len(frames) > 1 else _FRAME_NOTE}
        out.append({"role": "user", "content": frames + [note]})
    return out


def _base(llm_config) -> str:
    return (getattr(llm_config, "remote_base", "") or "").strip().rstrip("/")


def chat_url(llm_config) -> str:
    return f"{_base(llm_config)}/chat/completions"


def models_url(llm_config) -> str:
    return f"{_base(llm_config)}/models"


def headers(llm_config) -> dict:
    key = api_key(getattr(llm_config, "remote_key_env", ""))
    return {"Authorization": f"Bearer {key}"} if key else {}
