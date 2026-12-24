from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

from services import addon_api as _api
from services.addon_output import FilterStream, TextFilter, _low, _Rule

ACTION_RX = re.compile(r"⟦\s*" + re.escape(_api.INTERACTION_PREFIX)
                       + r"\s*([^⟧]{1,120}?)\s*⟧")
NO_NAME, NO_NAME_ACC = "персонаж", "персонажа"


@dataclass
class InputResult:
    typed: str
    screen: str
    model: str
    history: str
    intercepted: bool = False
    by: object | None = None
    reply: str | None = None
    changed: dict = field(default_factory=dict)

    def mark(self, layer: str, addon_id: str) -> None:
        ids = self.changed.setdefault(layer, [])
        if addon_id not in ids:
            ids.append(addon_id)


def name_fields(state: dict | None) -> dict[str, str]:
    ch = (state or {}).get("character") if isinstance(state, dict) else None
    name = (getattr(ch, "name", "") or "").strip()
    if not name:
        return {"{name}": NO_NAME, "{name_acc}": NO_NAME_ACC}
    from services import gestures as _g
    acc = _g.accusative(name, getattr(ch, "gender", "") or "female")
    return {"{name}": name, "{name_acc}": acc or name}


def fill(template: str, fields: dict[str, str]) -> str:
    out = template
    for k, v in fields.items():
        out = out.replace(k, v)
    return out


def chip(label: str) -> str:
    return f"⟦{_api.INTERACTION_PREFIX} {label}⟧"


def _token_rx(token: str) -> re.Pattern:
    parts = re.split(r"(\{name\}|\{name_acc\})", token)
    body = "".join(r".+?" if p in _api.INTERACTION_FIELDS else re.escape(p) for p in parts)
    return re.compile(body, re.IGNORECASE)


def _granted(root: Path, zone: str | None = None):
    from services import addons as _addons
    for a in _addons.enabled_addons(root):
        perms = _addons.granted_permissions(root, a)
        if zone is not None:
            perms = {p for p in perms if p not in _api.SCOPED_PERMS or a.api.in_scope(p, zone)}
        yield a, perms


def interactions(root: Path) -> list[tuple[object, dict]]:
    out = []
    for a, perms in _granted(root):
        if _api.PERM_INTERACTIONS in perms:
            out.extend((a, i) for i in a.api.interactions)
    return out


def ui_payload(root: Path, state: dict | None) -> list[dict]:
    fields = name_fields(state)
    res = []
    for a, i in interactions(root):
        if i.get("menu") is False:
            continue
        label = fill(i["token"], fields)
        res.append({"addon_id": a.id, "addon_name": a.name, "id": i["id"],
                    "title": i["title"], "label": label, "token": chip(label)})
    return res


def expand(text: str, items: list[tuple[object, dict]], fields: dict[str, str]) -> tuple[str, list]:
    if not items or "⟦" not in (text or ""):
        return text, []
    compiled = [(a, i, _token_rx(i["token"])) for a, i in items]
    used: list = []

    def sub(m: re.Match) -> str:
        inner = " ".join(m.group(1).split())
        for a, i, rx in compiled:
            if rx.fullmatch(inner):
                if a not in used:
                    used.append(a)
                return fill(i["model"], fields)
        return m.group(0)

    return ACTION_RX.sub(sub, text), used


def _filter(rules: list[_Rule], text: str, counts: dict) -> str:
    if not rules or not text:
        return text
    st = FilterStream(TextFilter(rules), counts)
    return st.feed(text) + st.flush()


def process(root: Path, state: dict | None, text: str, *, image: bool = False) -> InputResult:
    from services import addon_runtime as _rt
    res = InputResult(text, text, text, text)
    enabled = list(_granted(root, _api.ZONE_SESSION))
    if not enabled:
        return res

    counts: dict = {}
    for layer in _api.INPUT_LAYERS:
        rules = [_Rule(_low(r["from"]), r["to"], r.get("word") or "", a.id)
                 for a, perms in enabled
                 if _api.PERM_INPUT_FILTER in perms and a.api.input_filter
                 and layer in a.api.input_filter["where"]
                 for r in a.api.input_filter["rules"]]
        if rules:
            new = _filter(rules, getattr(res, layer), counts if layer == "model" else {})
            if new != getattr(res, layer):
                setattr(res, layer, new)
    if counts:
        by_addon: dict[str, list[str]] = {}
        for (aid, src), n in counts.items():
            by_addon.setdefault(aid, []).append(f"«{src}» ×{n}")
        for aid, items in by_addon.items():
            _rt.journal(root, aid, "[input_filter] заменено: " + ", ".join(items))

    acts = [(a, i) for a, perms in enabled if _api.PERM_INTERACTIONS in perms
            for i in a.api.interactions]
    if acts:
        res.model, used = expand(res.model, acts, name_fields(state))
        for a in used:
            res.mark("model", a.id)
            _rt.journal(root, a.id, "[interactions] действие развёрнуто для модели")

    if not _rt.available():
        return res
    for a, perms in enabled:
        if not a.api.code or not any(p in perms for p in _api.INPUT_HOOK_PERMS):
            continue
        event = {"type": _api.EVENT_INPUT, "text": res.typed, "screen": res.screen,
                 "model": res.model, "history": res.history, "image": bool(image)}
        r = _rt.call(root, a, _api.KIND_EVENT, _api.EVENT_INPUT, state=state,
                     perms=perms, extra={"event": event})
        if r is None or not r.ok or r.effects is None:
            continue
        eff = r.effects
        try:
            _rt.apply_effects(root, a, eff, state)
        except Exception as e:
            _rt.journal(root, a.id, f"[input] просьбы не исполнены: {e}")
        for layer, what in (("screen", "в чате сообщение выглядит иначе"),
                            ("model", "модель получит другой текст"),
                            ("history", "история сохранит другой текст")):
            new = getattr(eff, f"input_{layer}")
            if new is not None and new != getattr(res, layer):
                _rt.journal(root, a.id, f"[input] {what} "
                                        f"({len(getattr(res, layer))} → {len(new)} знаков)")
                setattr(res, layer, new)
                res.mark(layer, a.id)
        if eff.intercept:
            res.intercepted, res.by, res.reply = True, a, eff.intercept_reply
            _rt.journal(root, a.id, "[input] сообщение забрано: модель его не получит")
            break
    return res


@dataclass
class TranscriptHook:
    root: Path
    zone: str
    rules: list
    acts: list
    fields: dict
    counts: dict = field(default_factory=dict)
    expanded: dict = field(default_factory=dict)

    def __call__(self, text: str) -> str:
        if not text:
            return text
        if self.rules:
            text = _filter(self.rules, text, self.counts)
        if self.acts:
            text, used = expand(text, self.acts, self.fields)
            for a in used:
                self.expanded[a.id] = self.expanded.get(a.id, 0) + 1
        return text

    def report(self) -> None:
        from services import addon_runtime as _rt
        where = _api.ZONE_NAMES.get(self.zone, self.zone)
        by_addon: dict[str, list[str]] = {}
        for (aid, src), n in self.counts.items():
            by_addon.setdefault(aid, []).append(f"«{src}» ×{n}")
        for aid, items in by_addon.items():
            _rt.journal(self.root, aid, f"[input_filter] транскрипт {where}: заменено: "
                                        + ", ".join(items))
        for aid, n in self.expanded.items():
            _rt.journal(self.root, aid, f"[interactions] транскрипт {where}: "
                                        f"развёрнуто реплик с действиями: {n}")
        self.counts.clear()
        self.expanded.clear()


def transcript_hook(root: Path, zone: str, char_name: str = "",
                    gender: str = "female") -> TranscriptHook | None:
    if zone == _api.ZONE_SESSION:
        return None
    rules, acts = [], []
    for a, perms in _granted(root, zone):
        if _api.PERM_INPUT_FILTER in perms and a.api.input_filter \
                and "model" in a.api.input_filter["where"]:
            rules.extend(_Rule(_low(r["from"]), r["to"], r.get("word") or "", a.id)
                         for r in a.api.input_filter["rules"])
        if _api.PERM_INTERACTIONS in perms:
            acts.extend((a, i) for i in a.api.interactions)
    if not rules and not acts:
        return None
    name = (char_name or "").strip()
    if name:
        from services import gestures as _g
        fields = {"{name}": name, "{name_acc}": _g.accusative(name, gender or "female") or name}
    else:
        fields = {"{name}": NO_NAME, "{name_acc}": NO_NAME_ACC}
    return TranscriptHook(root, zone, rules, acts, fields)
