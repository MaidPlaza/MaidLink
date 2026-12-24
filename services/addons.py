from __future__ import annotations

import json
import re
import shutil
import tempfile
import zipfile
from dataclasses import dataclass, field
from pathlib import Path, PurePath

import yaml

from services import addon_api as _api

ADDONS_DIRNAME = "addons"
STATE_FILE = "addons.json"
GRANTS_FILE = "addon_grants.json"
STATUS_FILE = "addon_status.json"
RISKS_FILE = "addon_risks.json"
POLICY_FILE = "addon_policy.json"


class DangerousOff(Exception):
    def __init__(self, addon_id: str):
        super().__init__(f"аддон {addon_id}: опасные разрешения выключены")
        self.addon_id = addon_id


class ConsentRequired(Exception):
    def __init__(self, addon_id: str, permissions: list):
        super().__init__(f"аддон {addon_id}: нужно согласие на разрешения")
        self.addon_id = addon_id
        self.permissions = permissions

MANIFEST_REQUIRES = "requires_features"
FEATURE_USER_FORMS = "user_forms"
FEATURE_PROMPT_PLACES = "prompt_places"
FEATURE_WIDGETS = "widgets"


def _engine_available() -> bool:
    import importlib.util
    try:
        return importlib.util.find_spec("py_mini_racer") is not None
    except Exception:
        return False


SUPPORTED_FEATURES = frozenset({FEATURE_USER_FORMS, FEATURE_PROMPT_PLACES, FEATURE_WIDGETS}
                               | ({_api.FEATURE_ADDON_API} if _engine_available() else set()))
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
    api: _api.ManifestApi = field(default_factory=_api.ManifestApi)
    raw_capabilities: list[str] = field(default_factory=list)
    raw_ceiling: str = "sfw"

    @property
    def errors(self) -> list[str]:
        return self.api.errors

    def permission_ids(self) -> list[str]:
        return [p.id for p in _api.requested(self)]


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
        addon_id = str(data.get("id") or sub.name)
        caps = [str(c) for c in (data.get("capabilities") or [])
                if isinstance(c, (str, int))]
        ceiling = str(data.get("max_rating_ceiling") or "sfw")
        if addon_id != _api.NSFW_ADDON_ID and ("nsfw" in caps or ceiling != "sfw"):
            _warn_once(f"{sub.name}: 18+ открывает только пакет nsfw — "
                       f"capabilities/max_rating_ceiling не действуют")
            caps = [c for c in caps if c != "nsfw"]
            ceiling = "sfw"
        addon = _build_addon(data, sub, fragments, caps, ceiling)
        for note in addon.errors:
            _warn_once(f"{sub.name}: {note}")
        out.append(addon)
    return out


def _build_addon(data: dict, root: Path, fragments=None, caps=None, ceiling=None) -> Addon:
    addon_id = str(data.get("id") or root.name)
    raw_caps = [str(c) for c in (data.get("capabilities") or [])
                if isinstance(c, (str, int))]
    raw_ceiling = str(data.get("max_rating_ceiling") or "sfw")
    if fragments is None:
        fragments, _bad = manifest_fragments(data)
    if caps is None:
        caps, ceiling = raw_caps, raw_ceiling
        if addon_id != _api.NSFW_ADDON_ID:
            caps = [c for c in caps if c != "nsfw"]
            ceiling = "sfw"
    api = _api.parse_manifest_api(data)
    if api.code and addon_path(Addon(id=addon_id, root=root), api.code) is None:
        api.errors.append(f"нет файла кода {api.code}")
    return Addon(
        id=addon_id,
        name=str(data.get("name") or root.name),
        description=str(data.get("description") or ""),
        default_enabled=bool(data.get("default_enabled", False)),
        capabilities=caps,
        max_rating_ceiling=ceiling,
        content=dict(data.get("content") or {}),
        prompt_fragment=str(data.get("prompt_fragment") or ""),
        prompt_fragments=fragments,
        reflection_prompt_fragment=str(data.get("reflection_prompt_fragment") or ""),
        requires=required_features(data),
        root=root,
        api=api,
        raw_capabilities=raw_caps,
        raw_ceiling=raw_ceiling,
    )


def _read_json(p: Path) -> dict:
    if p.exists():
        try:
            data = json.loads(p.read_text(encoding="utf-8")) or {}
            return data if isinstance(data, dict) else {}
        except Exception:
            pass
    return {}


def _write_json(p: Path, data: dict) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(p.suffix + ".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(p)


def _state(project_root: Path) -> dict:
    return _read_json(_state_path(project_root))


def _grants_path(project_root: Path) -> Path:
    return project_root / "data" / GRANTS_FILE


def _status_path(project_root: Path) -> Path:
    return project_root / "data" / STATUS_FILE


def _grants(project_root: Path) -> dict:
    return _read_json(_grants_path(project_root))


def granted_ids(addon: Addon, grants: dict) -> set[str]:
    rec = grants.get(addon.id)
    if not isinstance(rec, dict) or rec.get("source") == "auto":
        return set(addon.permission_ids())
    got = {str(p) for p in (rec.get("granted") or [])}
    have = rec.get("scope") if isinstance(rec.get("scope"), dict) else {}
    for p, zones in (addon.api.scope or {}).items():
        agreed = set(have.get(p) or _api.DEFAULT_SCOPE)
        if p in got and not set(zones) <= agreed:
            got.discard(p)
    return got


def scope_record(addon: Addon) -> dict:
    return {p: sorted(z) for p, z in (addon.api.scope or {}).items()}


def needs_consent(addon: Addon, grants: dict, risks: dict | None = None) -> bool:
    if not set(addon.permission_ids()) <= granted_ids(addon, grants):
        return True
    return risks is not None and not risks_acknowledged(addon, risks)


def _is_enabled(addon: Addon, state: dict, grants: dict | None = None, *,
                risks: dict | None = None, allow_dangerous: bool = False) -> bool:
    if not state.get(addon.id, addon.default_enabled):
        return False
    if addon.errors:
        return False
    if grants is None:
        return True
    if needs_consent(addon, grants):
        return False
    if dangerous_ids(addon):
        return allow_dangerous and risks is not None and risks_acknowledged(addon, risks)
    return True


def enabled_addons(project_root: Path) -> list[Addon]:
    state = _state(project_root)
    found = discover(project_root)
    grants = _grants(project_root)
    risks = _risks(project_root)
    allow = dangerous_allowed(project_root)
    return [a for a in found
            if _is_enabled(a, state, grants, risks=risks, allow_dangerous=allow)]


def dangerous_ids(addon: Addon) -> set[str]:
    return set(addon.permission_ids()) & _api.DANGEROUS


def _policy_path(project_root: Path) -> Path:
    return project_root / "data" / POLICY_FILE


def _risks_path(project_root: Path) -> Path:
    return project_root / "data" / RISKS_FILE


def dangerous_allowed(project_root: Path) -> bool:
    return bool(_read_json(_policy_path(project_root)).get("allow_dangerous"))


def set_dangerous_allowed(project_root: Path, allow: bool) -> None:
    policy = _read_json(_policy_path(project_root))
    policy["allow_dangerous"] = bool(allow)
    _write_json(_policy_path(project_root), policy)


def _risks(project_root: Path) -> dict:
    return _read_json(_risks_path(project_root))


_hash_cache: dict[str, tuple[tuple, str]] = {}


def code_hash(addon: Addon) -> str:
    import hashlib
    files: list[Path] = []
    if addon.root is not None:
        files.append(addon.root / "addon.yaml")
    if addon.api.code:
        fp = addon_path(addon, addon.api.code)
        if fp is not None:
            files.append(fp)
    key = []
    for f in files:
        try:
            st = f.stat()
            key.append((str(f), st.st_mtime_ns, st.st_size))
        except OSError:
            key.append((str(f), 0, 0))
    key_t = tuple(key)
    hit = _hash_cache.get(addon.id)
    if hit and hit[0] == key_t:
        return hit[1]
    h = hashlib.sha256()
    for f in files:
        h.update(f.name.encode("utf-8") + b"\0")
        try:
            h.update(f.read_bytes())
        except OSError:
            pass
        h.update(b"\0")
    digest = h.hexdigest()
    _hash_cache[addon.id] = (key_t, digest)
    return digest


def risks_acknowledged(addon: Addon, risks: dict) -> bool:
    need = dangerous_ids(addon)
    if not need:
        return True
    rec = risks.get(addon.id)
    return (isinstance(rec, dict) and need <= {str(p) for p in rec.get("perms") or []}
            and rec.get("hash") == code_hash(addon))


def danger_reason(project_root: Path, addon: Addon, risks: dict | None = None) -> str | None:
    if not dangerous_ids(addon):
        return None
    if not dangerous_allowed(project_root):
        return "Опасные разрешения выключены — аддон не работает."
    risks = _risks(project_root) if risks is None else risks
    rec = risks.get(addon.id)
    if isinstance(rec, dict) and rec.get("hash") and rec.get("hash") != code_hash(addon):
        return "Код аддона изменился — подтвердите риски снова."
    return None


def find(project_root: Path, addon_id: str) -> Addon | None:
    return next((a for a in discover(project_root) if a.id == addon_id), None)


def enabled_addon(project_root: Path, addon_id: str) -> Addon | None:
    return next((a for a in enabled_addons(project_root) if a.id == addon_id), None)


def granted_permissions(project_root: Path, addon: Addon) -> set[str]:
    grants = _grants(project_root)
    perms = set(addon.permission_ids()) & granted_ids(addon, grants)
    danger = perms & _api.DANGEROUS
    if danger and not (dangerous_allowed(project_root)
                       and risks_acknowledged(addon, _risks(project_root))):
        perms -= danger
    return perms


def addon_path(addon: Addon, rel) -> Path | None:
    if not rel or addon.root is None:
        return None
    try:
        pure = PurePath(str(rel))
        if pure.is_absolute() or pure.drive or pure.root or ".." in pure.parts:
            return None
        p = addon.root / pure
        root = addon.root.resolve()
        real = p.resolve()
        if real != root and root not in real.parents:
            return None
        return p if p.exists() else None
    except Exception:
        return None


def capabilities(project_root: Path) -> set[str]:
    caps: set[str] = set()
    for a in enabled_addons(project_root):
        caps.update(a.capabilities)
    return caps


def content_dirs(project_root: Path, catalog_key: str, *,
                 enabled_only: bool = True) -> list[Path]:
    addons = enabled_addons(project_root) if enabled_only else discover(project_root)
    out: list[Path] = []
    for a in addons:
        p = addon_path(a, a.content.get(catalog_key))
        if p is not None:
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
    f = addon_path(addon, rel)
    if f is None or not f.is_file():
        return ""
    try:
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
        text = _fragment_text(a, a.reflection_prompt_fragment)
        if text:
            out.append(text)
    return out


class AddonBroken(Exception):
    def __init__(self, addon_id: str, errors: list[str]):
        super().__init__(f"аддон {addon_id}: " + "; ".join(errors))
        self.addon_id = addon_id
        self.errors = errors


def set_enabled(project_root: Path, addon_id: str, enabled: bool, *,
                accept: list[str] | None = None, risks_ack: bool = False) -> dict:
    if enabled:
        addon = find(project_root, addon_id)
        if addon is not None:
            if addon.errors:
                raise AddonBroken(addon_id, list(addon.errors))
            danger = dangerous_ids(addon)
            if danger and not dangerous_allowed(project_root):
                raise DangerousOff(addon_id)
            grants = _grants(project_root)
            risks = _risks(project_root)
            base_need = needs_consent(addon, grants)
            risk_need = bool(danger) and not risks_acknowledged(addon, risks)
            if base_need or risk_need:
                wanted = set(addon.permission_ids())
                if (accept is None or not wanted <= {str(p) for p in accept}
                        or (risk_need and not risks_ack)):
                    raise ConsentRequired(addon_id, _api.requested(addon))
            if base_need:
                prev = grants.get(addon_id) if isinstance(grants.get(addon_id), dict) else {}
                grants[addon_id] = {"granted": sorted(set(addon.permission_ids())),
                                    "scope": scope_record(addon),
                                    "source": prev.get("source", "install")}
                _write_json(_grants_path(project_root), grants)
            if risk_need:
                from datetime import datetime
                risks[addon_id] = {"perms": sorted(danger), "hash": code_hash(addon),
                                   "at": datetime.now().isoformat(timespec="seconds")}
                _write_json(_risks_path(project_root), risks)
        clear_status(project_root, addon_id)
    state = _state(project_root)
    state[addon_id] = bool(enabled)
    _write_json(_state_path(project_root), state)
    return state


def mark_failed(project_root: Path, addon_id: str, reason: str) -> None:
    from datetime import datetime
    state = _state(project_root)
    state[addon_id] = False
    _write_json(_state_path(project_root), state)
    status = _read_json(_status_path(project_root))
    status[addon_id] = {"reason": str(reason)[:300],
                        "at": datetime.now().isoformat(timespec="seconds")}
    _write_json(_status_path(project_root), status)


def clear_status(project_root: Path, addon_id: str) -> None:
    status = _read_json(_status_path(project_root))
    if addon_id in status:
        status.pop(addon_id)
        _write_json(_status_path(project_root), status)


def content_overrides(addon: Addon) -> list[str]:
    try:
        from app_paths import ASSETS_ROOT, content_base
        from drawing import catalog as dc
    except Exception:
        return []
    loaders = (("wardrobe", dc._load_outfits), ("scenes", dc._load_scenes),
               ("poses", dc._load_poses))
    out: list[str] = []
    base = content_base(ASSETS_ROOT)
    for key, loader in loaders:
        d = addon_path(addon, (addon.content or {}).get(key))
        if d is None or not d.is_dir() or not (base / key).is_dir():
            continue
        errs: list[str] = []
        try:
            mine, core = loader(d, errs), loader(base / key, errs)
        except Exception:
            continue
        out += [i for i in mine if i in core]
    return out


MAX_PACKAGE_BYTES = 64 * 1024 * 1024
MAX_PACKAGE_FILES = 2000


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
                infos = z.infolist()
                if (len(infos) > MAX_PACKAGE_FILES
                        or sum(i.file_size for i in infos) > MAX_PACKAGE_BYTES):
                    return {"ok": False, "error": (
                        f"Пакет слишком большой: больше {MAX_PACKAGE_BYTES // (1024 * 1024)} МБ "
                        f"или {MAX_PACKAGE_FILES} файлов")}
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
            incoming = _build_addon(data, manifest.parent)
            old = find(project_root, addon_id)
            consent = _record_install_consent(project_root, incoming, old)
            dst = _addons_dir(project_root) / addon_id
            dst.parent.mkdir(parents=True, exist_ok=True)
            if dst.exists():
                shutil.rmtree(dst)
            shutil.copytree(manifest.parent, dst)
        return {"ok": True, "addon": {
            "id": addon_id,
            "name": str(data.get("name") or addon_id),
            "description": str(data.get("description") or ""),
        }, "replaced": old.name if old is not None else None,
            "needs_consent": consent,
            "permissions": [p.as_dict() for p in _api.requested(incoming)]}
    except Exception as e:
        return {"ok": False, "error": f"Не удалось установить аддон: {e}"}


def _record_install_consent(project_root: Path, incoming: Addon, old: Addon | None) -> bool:
    grants = _grants(project_root)
    wanted = set(incoming.permission_ids())
    if old is None:
        grants[incoming.id] = {"granted": [], "source": "install"}
        state = _state(project_root)
        state[incoming.id] = False
        _write_json(_state_path(project_root), state)
        _write_json(_grants_path(project_root), grants)
        return bool(wanted)
    prev = granted_ids(old, grants)
    agreed = {p: z for p, z in scope_record(old).items() if p in prev}
    grants[incoming.id] = {"granted": sorted(prev & wanted), "scope": agreed,
                           "source": "install"}
    _write_json(_grants_path(project_root), grants)
    return not wanted <= granted_ids(incoming, grants)


def list_for_api(project_root: Path) -> list[dict]:
    state = _state(project_root)
    found = discover(project_root)
    grants = _grants(project_root)
    risks = _risks(project_root)
    allow = dangerous_allowed(project_root)
    status = _read_json(_status_path(project_root))
    out = []
    for a in found:
        perms = _api.requested(a, overrides=content_overrides(a) if a.content else None)
        reason = status.get(a.id, {}).get("reason") if isinstance(status.get(a.id), dict) else None
        out.append({
            "id": a.id, "name": a.name, "description": a.description,
            "enabled": _is_enabled(a, state, grants, risks=risks, allow_dangerous=allow),
            "switched_on": bool(state.get(a.id, a.default_enabled)),
            "capabilities": a.capabilities,
            "permissions": [p.as_dict() for p in perms],
            "needs_consent": needs_consent(a, grants, risks),
            "danger": bool(dangerous_ids(a)),
            "danger_reason": danger_reason(project_root, a, risks),
            "errors": list(a.errors),
            "disabled_reason": reason,
            "has_code": bool(a.api.code),
            "tools": [t["name"] for t in a.api.tools],
            "commands": [c["name"] for c in a.api.commands],
            "settings": a.api.settings,
            "setting_values": _setting_values(project_root, a),
        })
    return out


def _setting_values(project_root: Path, addon: Addon) -> dict:
    if not addon.api.settings:
        return {}
    from services import addon_state
    return addon_state.settings_values(project_root, addon)
