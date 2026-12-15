from __future__ import annotations

import json
import re
import shutil
import tempfile
import zipfile
from dataclasses import dataclass, field
from pathlib import Path

import yaml

ADDONS_DIRNAME = "addons"
STATE_FILE = "addons.json"

MANIFEST_REQUIRES = "requires_features"
FEATURE_USER_FORMS = "user_forms"
FEATURE_PROMPT_PLACES = "prompt_places"
SUPPORTED_FEATURES = frozenset({FEATURE_USER_FORMS, FEATURE_PROMPT_PLACES})
NEWER_ADDON_ERROR = "Аддон сделан для более новой версии MaidLink — обновите приложение"

MANIFEST_FRAGMENTS = "prompt_fragments"
PLACE_DEFAULT = "default"
PLACE_START, PLACE_END = "start", "end"
PLACE_TAIL_START, PLACE_TAIL_END = "tail_start", "tail_end"
PLACE_BEFORE, PLACE_AFTER = "before", "after"
_FIXED_PLACES = (PLACE_START, PLACE_END, PLACE_TAIL_START, PLACE_TAIL_END)
_ANCHORED_PLACE = re.compile(r"(before|after)\s*:\s*<?\s*([^\s<>/:]+?)\s*>?", re.IGNORECASE)
_BLOCK_NAME = re.compile(r"\s*<([^\s<>/!?]+)[\s>]")


def normalize_place(raw) -> str:
    s = str(raw or "").strip()
    if not s or s.lower() == PLACE_DEFAULT:
        return PLACE_DEFAULT
    if s.lower() in _FIXED_PLACES:
        return s.lower()
    m = _ANCHORED_PLACE.fullmatch(s)
    if m:
        return f"{m.group(1).lower()}:{m.group(2).casefold()}"
    return ""


def manifest_fragments(manifest: dict) -> tuple[list[tuple[str, str]], list[str]]:
    raw = (manifest or {}).get(MANIFEST_FRAGMENTS)
    if raw is None:
        return [], []
    if not isinstance(raw, (list, tuple)):
        return [], [f"{MANIFEST_FRAGMENTS} — не список"]
    out: list[tuple[str, str]] = []
    bad: list[str] = []
    for item in raw:
        if isinstance(item, str):
            item = {"file": item}
        if not isinstance(item, dict):
            bad.append(f"запись {item!r} — не словарь")
            continue
        rel = str(item.get("file") or "").strip()
        place = normalize_place(item.get("place"))
        if not rel:
            bad.append("запись без file")
        elif not place:
            bad.append(f"{rel}: непонятное место {item.get('place')!r}")
        else:
            out.append((rel, place))
    return out, bad


_warned: set[str] = set()


def _warn_once(text: str) -> None:
    if text not in _warned:
        _warned.add(text)
        print(f"[addons] {text}")


def required_features(manifest: dict) -> list[str]:
    raw = (manifest or {}).get(MANIFEST_REQUIRES) or []
    if isinstance(raw, str):
        return [raw]
    if not isinstance(raw, (list, tuple)):
        return [MANIFEST_REQUIRES]
    return [str(f) for f in raw]


def missing_features(manifest: dict) -> list[str]:
    return [f for f in required_features(manifest) if f not in SUPPORTED_FEATURES]


@dataclass
class Addon:
    id: str
    name: str = ""
    description: str = ""
    default_enabled: bool = False
    capabilities: list[str] = field(default_factory=list)
    max_rating_ceiling: str = "sfw"
    content: dict = field(default_factory=dict)
    prompt_fragment: str = ""
    prompt_fragments: list[tuple[str, str]] = field(default_factory=list)
    reflection_prompt_fragment: str = ""
    requires: list[str] = field(default_factory=list)
    root: Path | None = None


def _addons_dir(project_root: Path) -> Path:
    return project_root / ADDONS_DIRNAME


def _state_path(project_root: Path) -> Path:
    return project_root / "data" / STATE_FILE


def discover(project_root: Path) -> list[Addon]:
    out: list[Addon] = []
    d = _addons_dir(project_root)
    if not d.is_dir():
        return out
    for sub in sorted(d.iterdir()):
        manifest = sub / "addon.yaml"
        if not manifest.is_file():
            continue
        try:
            data = yaml.safe_load(manifest.read_text(encoding="utf-8")) or {}
        except Exception as e:
            print(f"[addons] не прочитан манифест {manifest}: {e}")
            continue
        if not isinstance(data, dict):
            print(f"[addons] манифест {manifest} — не словарь, пропущен")
            continue
        missing = missing_features(data)
        if missing:
            print(f"[addons] {sub.name}: нужен более новый MaidLink "
                  f"({', '.join(missing)}) — аддон пропущен")
            continue
        fragments, bad = manifest_fragments(data)
        for note in bad:
            _warn_once(f"{sub.name}: {note} — фрагмент пропущен")
        out.append(Addon(
            id=str(data.get("id") or sub.name),
            name=str(data.get("name") or sub.name),
            description=str(data.get("description") or ""),
            default_enabled=bool(data.get("default_enabled", False)),
            capabilities=list(data.get("capabilities") or []),
            max_rating_ceiling=str(data.get("max_rating_ceiling") or "sfw"),
            content=dict(data.get("content") or {}),
            prompt_fragment=str(data.get("prompt_fragment") or ""),
            prompt_fragments=fragments,
            reflection_prompt_fragment=str(
                data.get("reflection_prompt_fragment") or ""),
            requires=required_features(data),
            root=sub,
        ))
    return out


def _state(project_root: Path) -> dict:
    p = _state_path(project_root)
    if p.exists():
        try:
            return json.loads(p.read_text(encoding="utf-8")) or {}
        except Exception:
            pass
    return {}


def _is_enabled(addon: Addon, state: dict) -> bool:
    return bool(state.get(addon.id, addon.default_enabled))


def enabled_addons(project_root: Path) -> list[Addon]:
    state = _state(project_root)
    return [a for a in discover(project_root) if _is_enabled(a, state)]


def capabilities(project_root: Path) -> set[str]:
    caps: set[str] = set()
    for a in enabled_addons(project_root):
        caps.update(a.capabilities)
    return caps


def content_dirs(project_root: Path, catalog_key: str) -> list[Path]:
    out: list[Path] = []
    for a in enabled_addons(project_root):
        rel = a.content.get(catalog_key)
        if rel and a.root is not None:
            p = a.root / rel
            if p.exists():
                out.append(p)
    return out


def max_rating_ceiling(project_root: Path) -> str:
    from drawing.assets import RATING_ORDER
    best = "sfw"
    for a in enabled_addons(project_root):
        if RATING_ORDER.get(a.max_rating_ceiling, 0) > RATING_ORDER.get(best, 0):
            best = a.max_rating_ceiling
    return best


def apply_rating_ceiling(config, project_root: Path) -> None:
    from drawing.assets import RATING_ORDER
    ceiling = max_rating_ceiling(project_root)
    cur = getattr(config.drawing, "max_rating", "sfw")
    if RATING_ORDER.get(cur, 0) > RATING_ORDER.get(ceiling, 0):
        config.drawing.max_rating = ceiling


def _fragment_text(addon: Addon, rel: str) -> str:
    if not rel or addon.root is None:
        return ""
    try:
        root = addon.root.resolve()
        f = (root / rel).resolve()
        if root not in f.parents or not f.is_file():
            return ""
        return f.read_text(encoding="utf-8-sig").strip()
    except Exception:
        return ""


def prompt_fragments(project_root: Path) -> list[str]:
    out: list[str] = []
    for a in enabled_addons(project_root):
        rels = [a.prompt_fragment] + [rel for rel, place in a.prompt_fragments
                                      if place == PLACE_DEFAULT]
        for rel in rels:
            text = _fragment_text(a, rel)
            if text:
                out.append(text)
    return out


@dataclass
class PlacedFragment:
    place: str
    text: str
    addon_id: str = ""


def placed_prompt_fragments(project_root: Path) -> list[PlacedFragment]:
    out: list[PlacedFragment] = []
    for a in enabled_addons(project_root):
        for rel, place in a.prompt_fragments:
            if place == PLACE_DEFAULT:
                continue
            text = _fragment_text(a, rel)
            if text:
                out.append(PlacedFragment(place=place, text=text, addon_id=a.id))
    return out


def block_name(block: str) -> str:
    m = _BLOCK_NAME.match(block or "")
    return m.group(1).casefold() if m else ""


def place_fragments(static: list[str], tail: list[str],
                    placed: list[PlacedFragment]) -> list[PlacedFragment]:
    lists = {"static": static, "tail": tail}
    plan = {key: {"head": [], "foot": [], PLACE_BEFORE: {}, PLACE_AFTER: {}} for key in lists}
    missed: list[PlacedFragment] = []
    for fr in placed:
        text = (fr.text or "").strip()
        if not text:
            continue
        kind, _, name = fr.place.partition(":")
        if kind == PLACE_START:
            plan["static"]["head"].append(text)
        elif kind == PLACE_END:
            plan["static"]["foot"].append(text)
        elif kind == PLACE_TAIL_START:
            plan["tail"]["head"].append(text)
        elif kind == PLACE_TAIL_END:
            plan["tail"]["foot"].append(text)
        elif kind in (PLACE_BEFORE, PLACE_AFTER) and name:
            for key, blocks in lists.items():
                hits = [i for i, b in enumerate(blocks) if block_name(b) == name]
                if hits:
                    at = hits[0] if kind == PLACE_BEFORE else hits[-1]
                    plan[key][kind].setdefault(at, []).append(text)
                    break
            else:
                missed.append(fr)
        else:
            missed.append(fr)
    for key, blocks in lists.items():
        p = plan[key]
        if not (p["head"] or p["foot"] or p[PLACE_BEFORE] or p[PLACE_AFTER]):
            continue
        out = list(p["head"])
        for i, b in enumerate(blocks):
            out += p[PLACE_BEFORE].get(i, [])
            out.append(b)
            out += p[PLACE_AFTER].get(i, [])
        out += p["foot"]
        blocks[:] = out
    return missed


def report_unplaced(missed: list[PlacedFragment]) -> None:
    for fr in missed:
        _warn_once(f"{fr.addon_id or 'аддон'}: в промпте нет блока для места "
                   f"«{fr.place}» — текст не вставлен")


def reflection_fragments(project_root: Path) -> list[str]:
    out: list[str] = []
    for a in enabled_addons(project_root):
        if a.reflection_prompt_fragment and a.root is not None:
            f = a.root / a.reflection_prompt_fragment
            if f.is_file():
                try:
                    out.append(f.read_text(encoding="utf-8").strip())
                except Exception:
                    pass
    return out


def set_enabled(project_root: Path, addon_id: str, enabled: bool) -> dict:
    state = _state(project_root)
    state[addon_id] = bool(enabled)
    p = _state_path(project_root)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")
    return state


def install_from_zip(project_root: Path, zip_path: str) -> dict:
    p = Path(zip_path)
    if not p.is_file() or p.suffix.lower() not in (".zip", ".maidaddon"):
        return {"ok": False, "error": "Нужен .zip-пакет аддона"}
    try:
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            with zipfile.ZipFile(p) as z:
                for name in z.namelist():
                    if name.startswith("/") or ".." in Path(name).parts:
                        return {"ok": False, "error": "Небезопасный архив (path traversal)"}
                z.extractall(tmp)
            manifest = tmp / "addon.yaml"
            if not manifest.is_file():
                manifest = None
                for sub in sorted(tmp.iterdir()):
                    if sub.is_dir() and (sub / "addon.yaml").is_file():
                        manifest = sub / "addon.yaml"
                        break
            if manifest is None:
                return {"ok": False, "error": "В пакете нет addon.yaml"}
            data = yaml.safe_load(manifest.read_text(encoding="utf-8")) or {}
            if not isinstance(data, dict):
                return {"ok": False, "error": "Некорректный манифест аддона"}
            addon_id = str(data.get("id") or "").strip()
            if not re.fullmatch(r"[a-z0-9][a-z0-9_-]*", addon_id):
                return {"ok": False, "error": "Некорректный id аддона в манифесте"}
            if missing_features(data):
                return {"ok": False, "error": NEWER_ADDON_ERROR}
            dst = _addons_dir(project_root) / addon_id
            dst.parent.mkdir(parents=True, exist_ok=True)
            if dst.exists():
                shutil.rmtree(dst)
            shutil.copytree(manifest.parent, dst)
        return {"ok": True, "addon": {
            "id": addon_id,
            "name": str(data.get("name") or addon_id),
            "description": str(data.get("description") or ""),
        }}
    except Exception as e:
        return {"ok": False, "error": f"Не удалось установить аддон: {e}"}


def list_for_api(project_root: Path) -> list[dict]:
    state = _state(project_root)
    return [{
        "id": a.id, "name": a.name, "description": a.description,
        "enabled": _is_enabled(a, state), "capabilities": a.capabilities,
    } for a in discover(project_root)]
