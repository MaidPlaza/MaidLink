from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path

from services import addon_api as _api

_OPEN_SPANS = {"⟦": "⟦", "<": "<", "{": "{"}
_CALL_TAG = re.compile(r"<\|?/?tool_call\|?>")


def _is_word(ch: str) -> bool:
    return bool(ch) and (ch.isalnum() or ch == "_")


def _keep_case(found: str, to: str) -> str:
    if not to or not found[:1].isupper():
        return to
    letters = [c for c in found if c.isalpha()]
    if len(letters) > 1 and all(c.isupper() for c in letters):
        return to.upper()
    return to[:1].upper() + to[1:]


def _low(text: str) -> str:
    return "".join(c.lower() if len(c.lower()) == 1 else c for c in text)


@dataclass
class _Rule:
    src: str
    to: str
    word: str
    addon_id: str


class TextFilter:
    def __init__(self, rules: list[_Rule]):
        self.rules = sorted(rules, key=lambda r: -len(r.src))
        self.maxlen = max((len(r.src) for r in rules), default=0)

    def stream(self) -> "FilterStream":
        return FilterStream(self)

    def apply(self, text: str, counts: dict | None = None) -> str:
        st = FilterStream(self, counts)
        return st.feed(text) + st.flush()


class FilterStream:
    def __init__(self, flt: TextFilter, counts: dict | None = None):
        self.f = flt
        self.buf = ""
        self.hist = ""
        self.span = ""
        self.depth = 0
        self.tag = ""
        self.in_call = False
        self.counts = counts if counts is not None else {}

    def feed(self, chunk: str) -> str:
        if not chunk:
            return ""
        self.buf += chunk
        return self._run(False)

    def flush(self) -> str:
        out = self._run(True)
        self.span, self.depth, self.tag, self.in_call = "", 0, "", False
        return out

    def _step_span(self, ch: str) -> None:
        if self.span == "⟦":
            if ch in "⟧\n":
                self.span = ""
        elif self.span == "<":
            if ch == ">":
                if _CALL_TAG.fullmatch(self.tag + ch):
                    self.in_call = not self.in_call
                self.span, self.tag = "", ""
            elif ch == "\n":
                self.span, self.tag = "", ""
            elif len(self.tag) < 16:
                self.tag += ch
        elif self.span == "{":
            if ch == "{":
                self.depth += 1
            elif ch == "}":
                self.depth -= 1
                if self.depth <= 0:
                    self.span, self.depth = "", 0
        elif ch in _OPEN_SPANS:
            self.span = ch
            self.depth = 1 if ch == "{" else 0
            self.tag = ch if ch == "<" else ""

    def _consumed(self, text: str) -> None:
        self.hist = (self.hist + text)[-8:]

    def _match(self, low: str, src: str, i: int, final: bool):
        prev_word = _is_word(self.hist[-1:])
        if self.hist.endswith("call:"):
            return None
        for r in self.f.rules:
            if not low.startswith(r.src, i):
                continue
            if r.word and prev_word:
                continue
            j = i + len(r.src)
            if j < len(src):
                nxt = src[j]
                if r.word == "whole" and _is_word(nxt):
                    continue
                if nxt == "{":
                    continue
            elif not final:
                return "wait"
            return len(r.src), r.to, r
        return None

    def _run(self, final: bool) -> str:
        if not self.f.rules:
            out, self.buf = self.buf, ""
            for ch in out:
                self._step_span(ch)
            self._consumed(out)
            return out
        src = self.buf
        low = _low(src)
        out: list[str] = []
        i = 0
        need = self.f.maxlen + 1
        while i < len(src):
            if not final and len(src) - i < need:
                break
            if not self.span and not self.in_call:
                m = self._match(low, src, i, final)
                if m == "wait":
                    break
                if m:
                    n, to, rule = m
                    out.append(_keep_case(src[i:i + n], to))
                    key = (rule.addon_id, rule.src)
                    self.counts[key] = self.counts.get(key, 0) + 1
                    self._consumed(src[i:i + n])
                    i += n
                    continue
            ch = src[i]
            out.append(ch)
            self._step_span(ch)
            self._consumed(ch)
            i += 1
        self.buf = src[i:]
        return "".join(out)


@dataclass
class OutputPipeline:
    root: Path
    state: dict | None
    filter: TextFilter | None = None
    hooks: list = field(default_factory=list)
    counts: dict = field(default_factory=dict)
    round_no: int = 0
    edits: dict = field(default_factory=dict)
    ctx_hooks: list = field(default_factory=list)
    zone: str = _api.ZONE_SESSION

    @property
    def has_hooks(self) -> bool:
        return bool(self.hooks)

    def context(self, messages: list[dict], system: str | None,
                tail: str) -> tuple[list[dict], str | None, str]:
        if not self.ctx_hooks:
            return messages, system, tail
        from services import addon_runtime as _rt
        msgs = list(messages)
        in_turn = self.zone == _api.ZONE_SESSION
        for addon, perms in self.ctx_hooks:
            event: dict = {"type": _api.EVENT_CONTEXT, "zone": self.zone}
            if _api.PERM_EDIT_CONTEXT in perms:
                event["messages"] = [_msg_view(i, m) for i, m in enumerate(msgs)]
            if _api.PERM_EDIT_PROMPT in perms:
                event["system"] = system or ""
                if in_turn:
                    event["tail"] = tail or ""
            res = _rt.call(self.root, addon, _api.KIND_EVENT, _api.EVENT_CONTEXT,
                           state=self.state, perms=perms, extra={"event": event})
            if res is None or not res.ok or res.effects is None:
                continue
            eff = res.effects
            try:
                _rt.apply_effects(self.root, addon, eff, self.state)
            except Exception as e:
                _rt.journal(self.root, addon.id, f"[context] просьбы не исполнены: {e}")
            changed, skipped = 0, 0
            for i, text in eff.ctx_edits.items():
                if i >= len(msgs):
                    skipped += 1
                elif text != _msg_text(msgs[i]):
                    msgs[i] = _with_text(msgs[i], text)
                    changed += 1
            if changed or skipped:
                _rt.journal(self.root, addon.id,
                            f"[context] реплик поправлено: {changed}"
                            + (f"; нет таких номеров: {skipped} (реплик {len(msgs)})"
                               if skipped else ""))
            if eff.ctx_system is not None and eff.ctx_system != (system or ""):
                _rt.journal(self.root, addon.id,
                            f"[context] системный промпт заменён "
                            f"({len(system or '')} → {len(eff.ctx_system)} знаков)")
                system = eff.ctx_system
            if eff.ctx_tail is not None and not in_turn:
                _rt.journal(self.root, addon.id,
                            "[context] tail пропущен: хвост есть только у хода персонажа")
            elif eff.ctx_tail is not None and eff.ctx_tail != (tail or ""):
                _rt.journal(self.root, addon.id,
                            f"[context] хвост хода заменён "
                            f"({len(tail or '')} → {len(eff.ctx_tail)} знаков)")
                tail = eff.ctx_tail
        return msgs, system, tail

    def stream(self) -> FilterStream | None:
        return self.filter.stream() if self.filter else None

    def filter_text(self, text: str) -> str:
        if not self.filter or not text:
            return text
        return self.filter.apply(text, self.counts)

    def round(self, text: str, *, tools: set[str] | None = None,
              calls: list[dict] | None = None, final: bool = False,
              filtered: bool = False) -> tuple[str, list[dict]]:
        self.round_no += 1
        self.edits = {}
        if not filtered:
            text = self.filter_text(text or "")
        if not self.hooks:
            return text, []
        head, body = _split_header(text or "")
        cur = [dict(c) for c in (calls or [])]
        extra: list[dict] = []
        for addon in self.hooks:
            body, add, edits = self._call_hook(addon, body, tools, cur, final)
            extra.extend(add)
            for i, args in edits.items():
                cur[i]["arguments"] = args
                cur[i]["raw"] = json.dumps(args, ensure_ascii=False)
                self.edits[i] = args
        return head + body, extra

    def text(self, text: str) -> str:
        out, _ = self.round(text, tools=set(), final=True)
        return out

    def _call_hook(self, addon, body: str, tools: set[str] | None, calls: list[dict],
                   final: bool) -> tuple[str, list[dict], dict]:
        from services import addon_runtime as _rt
        event = {"type": _api.EVENT_OUTPUT, "zone": self.zone, "text": body,
                 "round": self.round_no, "final": bool(final),
                 "calls": [{"name": c.get("name"), "args": c.get("arguments") or {},
                            "raw": c.get("raw") or json.dumps(c.get("arguments") or {},
                                                              ensure_ascii=False)}
                           for c in calls],
                 "tools": sorted(tools or [])}
        res = _rt.call(self.root, addon, _api.KIND_EVENT, _api.EVENT_OUTPUT,
                       state=self.state, extra={"event": event})
        if res is None or not res.ok:
            return body, [], {}
        eff = res.effects
        try:
            _rt.apply_effects(self.root, addon, eff, self.state)
        except Exception as e:
            _rt.journal(self.root, addon.id, f"[output] просьбы не исполнены: {e}")
        if eff.text is not None and eff.text != body:
            _rt.journal(self.root, addon.id,
                        f"[output] шаг {self.round_no}: ответ изменён "
                        f"({len(body)} → {len(eff.text)} знаков)")
            body = eff.text
        allowed = set(addon.api.output_tools) & (tools or set())
        added: list[dict] = []
        for c in eff.calls:
            if c["name"] not in addon.api.output_tools:
                _rt.journal(self.root, addon.id,
                            f"[output] вызов {c['name']} отброшен: его нет в output.tools")
            elif self.zone != _api.ZONE_SESSION:
                _rt.journal(self.root, addon.id,
                            f"[output] вызов {c['name']} отброшен: вне разговора "
                            "инструментов нет")
            elif c["name"] not in allowed:
                _rt.journal(self.root, addon.id,
                            f"[output] вызов {c['name']} отброшен: в этом ходе инструмента нет")
            else:
                _rt.journal(self.root, addon.id, f"[output] шаг {self.round_no}: вызов {c['name']}")
                added.append(c)
        edits: dict[int, dict] = {}
        for i, args in eff.edit_calls.items():
            if i >= len(calls):
                _rt.journal(self.root, addon.id,
                            f"[output] правка вызова {i} отброшена: у модели вызовов {len(calls)}")
            elif args != (calls[i].get("arguments") or {}):
                _rt.journal(self.root, addon.id,
                            f"[output] шаг {self.round_no}: аргументы {calls[i].get('name')} изменены")
                edits[i] = args
        return body, added, edits

    def report(self) -> None:
        if not self.counts:
            return
        from services import addon_runtime as _rt
        by_addon: dict[str, list[str]] = {}
        for (aid, src), n in self.counts.items():
            by_addon.setdefault(aid, []).append(f"«{src}» ×{n}")
        for aid, items in by_addon.items():
            _rt.journal(self.root, aid, "[filter] заменено: " + ", ".join(items))
        self.counts.clear()


def _split_header(text: str) -> tuple[str, str]:
    from persona.mood_inline import HEADER_RX
    stripped = text.lstrip()
    m = HEADER_RX.match(stripped)
    if not m:
        return "", text
    cut = len(text) - len(stripped) + m.end()
    return text[:cut], text[cut:]


def build(root: Path, state: dict | None,
          zone: str = _api.ZONE_SESSION) -> OutputPipeline | None:
    from services import addon_runtime as _rt
    from services import addons as _addons
    rules: list[_Rule] = []
    hooks = []
    ctx_hooks = []
    for a in _addons.enabled_addons(root):
        perms = {p for p in _addons.granted_permissions(root, a)
                 if p not in _api.SCOPED_PERMS or a.api.in_scope(p, zone)}
        if _api.PERM_FILTER in perms:
            rules.extend(_Rule(_low(r["from"]), r["to"], r.get("word") or "", a.id)
                         for r in a.api.filter)
        if _api.PERM_OUTPUT in perms and a.api.code and _rt.available():
            hooks.append(a)
        if (a.api.code and _rt.available()
                and any(p in perms for p in _api.CONTEXT_HOOK_PERMS)):
            ctx_hooks.append((a, perms))
    if not rules and not hooks and not ctx_hooks:
        return None
    return OutputPipeline(root, state, TextFilter(rules) if rules else None, hooks,
                          ctx_hooks=ctx_hooks, zone=zone)


def _msg_text(m: dict) -> str:
    c = m.get("content")
    if isinstance(c, list):
        return "\n".join(p.get("text") or "" for p in c
                         if isinstance(p, dict) and p.get("type") == "text")
    return c if isinstance(c, str) else ""


def _msg_view(i: int, m: dict) -> dict:
    v = {"index": i, "role": m.get("role") or "", "text": _msg_text(m)}
    c = m.get("content")
    if isinstance(c, list) and any(isinstance(p, dict) and p.get("type") != "text" for p in c):
        v["image"] = True
    calls = [((tc.get("function") or {}).get("name") or "") for tc in m.get("tool_calls") or []]
    if calls:
        v["calls"] = calls
    return v


def _with_text(m: dict, text: str) -> dict:
    c = m.get("content")
    if isinstance(c, list):
        keep = [p for p in c if not (isinstance(p, dict) and p.get("type") == "text")]
        return {**m, "content": keep + [{"type": "text", "text": text}]}
    return {**m, "content": text}
