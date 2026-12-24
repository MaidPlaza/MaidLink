from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path

from services import addon_api as _api


class MaskError(RuntimeError):
    def __init__(self, why: str):
        super().__init__(f"Маскировка запроса не сработала, запрос не отправлен: {why}")


def _map_strings(value, fn):
    if isinstance(value, str):
        return fn(value)
    if isinstance(value, list):
        return [_map_strings(v, fn) for v in value]
    if isinstance(value, dict):
        return {k: _map_strings(v, fn) for k, v in value.items()}
    return value


@dataclass
class Mask:
    pairs: list[tuple[str, str]]
    addon_ids: list[str] = field(default_factory=list)
    root: Path | None = None
    zone: str = _api.ZONE_SESSION
    sent: int = 0
    restored: int = 0

    def __post_init__(self):
        self._to = str.maketrans({a: b for a, b in self.pairs})
        self._back = str.maketrans({b: a for a, b in self.pairs})
        self._escaped = [(re.compile(r"(?<!\\)((?:\\\\)*)\\u%04x" % ord(b), re.I), a)
                         for a, b in self.pairs]

    def hide(self, text: str) -> str:
        self.sent += sum(text.count(a) for a, _ in self.pairs)
        return text.translate(self._to)

    def _hide_args(self, args):
        if not isinstance(args, str):
            return _map_strings(args, self.hide)
        try:
            return json.dumps(_map_strings(json.loads(args), self.hide),
                              ensure_ascii=False, separators=(",", ":"))
        except ValueError:
            return self.hide(args)

    def _message(self, m):
        if not isinstance(m, dict):
            return m
        out = dict(m)
        content = m.get("content")
        if isinstance(content, str):
            out["content"] = self.hide(content)
        elif isinstance(content, list):
            out["content"] = [
                {**p, "text": self.hide(p["text"])}
                if isinstance(p, dict) and isinstance(p.get("text"), str) else p
                for p in content]
        if isinstance(m.get("reasoning_content"), str):
            out["reasoning_content"] = self.hide(m["reasoning_content"])
        if m.get("tool_calls"):
            out["tool_calls"] = [
                {**tc, "function": {**tc["function"],
                                    "arguments": self._hide_args(tc["function"].get("arguments"))}}
                if isinstance(tc, dict) and isinstance(tc.get("function"), dict) else tc
                for tc in m["tool_calls"]]
        return out

    def request(self, body: dict) -> dict:
        try:
            return {**body, "messages": [self._message(m) for m in body.get("messages") or []]}
        except Exception as e:
            raise MaskError(f"{type(e).__name__}: {e}") from e

    def show(self, text: str) -> str:
        self.restored += sum(text.count(b) for _, b in self.pairs)
        return text.translate(self._back)

    def delta(self, delta: dict) -> dict:
        out = dict(delta)
        for key in ("content", "reasoning_content"):
            if isinstance(out.get(key), str):
                out[key] = self.show(out[key])
        return out

    def _show_args(self, args: str) -> str:
        for rx, plain in self._escaped:
            args, n = rx.subn(lambda m, p=plain: m.group(1) + p, args)
            self.restored += n
        return self.show(args)

    def message(self, message: dict) -> dict:
        if not message.get("tool_calls"):
            return message
        calls = []
        for tc in message["tool_calls"]:
            fn = dict(tc.get("function") or {})
            if isinstance(fn.get("name"), str):
                fn["name"] = self.show(fn["name"])
            if isinstance(fn.get("arguments"), str):
                fn["arguments"] = self._show_args(fn["arguments"])
            calls.append({**tc, "function": fn})
        return {**message, "tool_calls": calls}

    def report(self) -> None:
        if self.root is None:
            return
        from services import addon_runtime as _rt
        where = _api.ZONE_NAMES.get(self.zone, self.zone)
        for aid in self.addon_ids:
            _rt.journal(self.root, aid, f"[mask] {where}: подменено знаков в запросе: "
                                        f"{self.sent}; возвращено в ответе: {self.restored}")


TOKENS_PER_CHAR = 2.2
RATIO = 1.5
RATIO_WORST = 2.3
RESERVE = 45_000
MIN_ROOM = 4_000


@dataclass(frozen=True)
class Room:
    chars: tuple[str, ...]
    tokens: int
    ratio: float = RATIO

    def cost(self, content) -> float:
        from memory.conversation import estimate_tokens
        texts = [content] if isinstance(content, str) else [
            p.get("text") or "" for p in content or [] if isinstance(p, dict)]
        hidden = sum(t.count(c) for t in texts for c in self.chars)
        return estimate_tokens(content) * self.ratio + hidden * TOKENS_PER_CHAR

    def total(self, messages) -> float:
        return sum(self.cost(m.get("content") or "") for m in messages or [])


def fits_anyway(estimate: int, tokens: int, ratio: float = RATIO) -> bool:
    return estimate * (ratio + 3 * TOKENS_PER_CHAR) <= tokens


def _check_readable(root: Path) -> None:
    from services import addons as _addons
    for p in (_addons._state_path(root), _addons._grants_path(root)):
        if p.exists():
            json.loads(p.read_text(encoding="utf-8"))


def build(root: Path, zone: str = _api.ZONE_SESSION) -> Mask | None:
    from services import addons as _addons
    pairs: dict[str, str] = {}
    ids: list[str] = []
    try:
        _check_readable(root)
        for a in _addons.enabled_addons(root):
            if not a.api.mask or not a.api.in_scope(_api.PERM_MASK, zone):
                continue
            if _api.PERM_MASK not in _addons.granted_permissions(root, a):
                continue
            ids.append(a.id)
            for r in a.api.mask:
                if r["from"] not in pairs and r["to"] not in pairs.values():
                    pairs[r["from"]] = r["to"]
    except Exception as e:
        raise MaskError(f"не прочитан список аддонов ({type(e).__name__}: {e})") from e
    return Mask(list(pairs.items()), ids, root, zone) if pairs else None
