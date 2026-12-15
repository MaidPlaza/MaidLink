from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

import yaml

from services.nsfw_extra import CONTENT_KEY, CODE_ENTRY, SEPARATOR

LIBRARY_FILE = "quirks.yaml"
ID_PREFIX = "quirk_"
SPECIAL_SLOT = "Q"
ORDINARY_CAP = 3
SPECIAL_CAP = 1

RAISED_BY = ("explicit_image", "explicit_talk", "gesture_in_explicit", "scene_deep")
SCENE_DEEP_TURNS = 3


@dataclass(frozen=True)
class Quirk:
    code: str
    text: str = ""
    description: str = ""
    effect: str = ""
    tease: str = ""
    scene: str = ""
    hook: str = ""
    special: bool = False
    retired: bool = False
    axis_range: dict = field(default_factory=dict)
    not_when: tuple = ()
    mood: tuple = ()
    mood_cues: tuple = ()
    gain_signals: tuple = ()
    need: int = 3
    chance: float = 0.5
    evolves: str = ""
    requires_any: tuple = ()
    requires_all: tuple = ()
    aftereffect: dict = field(default_factory=dict)

    @property
    def id(self) -> str:
        return ID_PREFIX + self.code

    @property
    def two_forms(self) -> bool:
        return bool(self.tease or self.scene)

    @property
    def trigger_signals(self) -> list:
        return list(self.mood_cues)


def _parse(raw: dict) -> "Quirk | None":
    code = str(raw.get("code") or "").strip()
    if len(code) != 2 or code[0] not in ("q", SPECIAL_SLOT):
        print(f"[quirks] код {code!r} не по формату — запись пропущена")
        return None
    special = code[0] == SPECIAL_SLOT
    if bool(raw.get("special")) != special:
        print(f"[quirks] {code}: слот и признак special расходятся — пропуск")
        return None
    gain = raw.get("gain") or {}
    req = raw.get("requires") or {}
    from persona.character import AxisRange
    ax = {}
    for axis, b in (raw.get("axis_range") or {}).items():
        if isinstance(b, dict):
            ax[str(axis)] = AxisRange(min=b.get("min"), max=b.get("max"))
    return Quirk(
        code=code,
        text=str(raw.get("text") or "").strip(),
        description=" ".join(str(raw.get("description") or "").split()),
        effect=" ".join(str(raw.get("effect") or "").split()),
        tease=" ".join(str(raw.get("tease") or "").split()),
        scene=" ".join(str(raw.get("scene") or "").split()),
        hook=" ".join(str(raw.get("hook") or "").split()),
        special=special,
        retired=bool(raw.get("retired")),
        axis_range=ax,
        not_when=tuple(str(x) for x in (raw.get("not_when") or [])),
        mood=tuple(str(x) for x in (raw.get("mood") or [])),
        mood_cues=tuple(str(x) for x in (raw.get("mood_cues") or [])),
        gain_signals=tuple(str(x) for x in (gain.get("signals") or [])),
        need=int(gain.get("need", 3) or 3),
        chance=float(gain.get("chance", 0.5) or 0.5),
        evolves=str(raw.get("evolves") or "").strip() if special else "",
        requires_any=tuple(str(x) for x in (req.get("any") or [])),
        requires_all=tuple(str(x) for x in (req.get("all") or [])),
        aftereffect=dict(raw.get("aftereffect") or {}),
    )


def _dirs(project_root: Path, *, enabled_only: bool = True) -> list[Path]:
    from services import addons
    if enabled_only:
        return addons.content_dirs(project_root, CONTENT_KEY)
    out: list[Path] = []
    for a in addons.discover(project_root):
        rel = a.content.get(CONTENT_KEY)
        if rel and a.root is not None and (a.root / rel).exists():
            out.append(a.root / rel)
    return out


_CACHE: dict[tuple, dict] = {}


def library(project_root: Path, *, enabled_only: bool = True) -> dict[str, Quirk]:
    paths = [d / LIBRARY_FILE for d in _dirs(project_root, enabled_only=enabled_only)]
    key = tuple((str(p), p.stat().st_mtime if p.exists() else 0.0) for p in paths)
    if key in _CACHE:
        return _CACHE[key]
    out: dict[str, Quirk] = {}
    for p in paths:
        if not p.exists():
            continue
        try:
            data = yaml.safe_load(p.read_text(encoding="utf-8")) or {}
        except (yaml.YAMLError, OSError) as e:
            print(f"[quirks] {p.name}: {e!r} — пропущен")
            continue
        for raw in data.get("quirks") or []:
            q = _parse(raw) if isinstance(raw, dict) else None
            if q is not None:
                out[q.code] = q
    _CACHE[key] = out
    return out


def clear_cache() -> None:
    _CACHE.clear()


def innate_codes(code_string: str) -> tuple[str, ...]:
    body = (code_string or "").strip()[1:]
    seg = body.split(SEPARATOR)
    if len(seg) < 3:
        return ()
    chunk = seg[2]
    if len(chunk) % 2:
        print(f"[quirks] нечётная длина участка «{chunk}» — пропущен")
        return ()
    return tuple(chunk[i:i + 2] for i in range(0, len(chunk), 2))


def encode_innate(codes) -> str:
    return "".join(str(c) for c in codes)


def carried(project_root: Path, *, code_string: str = "", identity=None,
            enabled_only: bool = True) -> list[Quirk]:
    lib = library(project_root, enabled_only=enabled_only)
    if not lib:
        return []
    acquired: list[str] = []
    for at in (getattr(identity, "active_traits", None) or []):
        tid = str(getattr(at, "trait_id", "") or "")
        if not tid.startswith(ID_PREFIX):
            continue
        code = tid[len(ID_PREFIX):]
        if code in lib and lib[code].retired:
            continue
        acquired.append(code)
    asleep = _asleep_innate(identity, lib, acquired)
    codes: list[str] = [c for c in innate_codes(code_string) if c not in asleep]
    codes.extend(acquired)
    seen, picked = set(), []
    order = list(lib)
    for c in codes:
        q = lib.get(c)
        if q is None or c in seen:
            continue
        seen.add(c)
        picked.append(q)
    picked.sort(key=lambda q: (not q.special, order.index(q.code)))
    return picked


HEADER = ("Твои причуды — что тебя заводит и как это в тебе видно. Они с тобой "
          "всегда, на любой ступени отношений. Пока откровенное между вами "
          "рано, причуда остаётся повадкой и тоном: откровенную просьбу ты "
          "отклоняешь так, как велит ступень, и причуда слышна только в том, "
          "КАК ты это делаешь. Когда откровенное уместно — она в полную силу. "
          "Повода не жди: причуды сами ведут тебя — к чему ты клонишь, чем "
          "дразнишь, на что откликаешься. Отыгрывай их, а не объявляй: "
          "названий вслух не произноси и себя не объясняй. В деле и когда "
          "⟪собеседнику⟫ плохо причуды молчат.")


def render_block(quirks, *, gender: str = "female") -> str:
    from persona.gender import fill_forms
    quirks = [q for q in quirks if q.text or q.effect or q.tease]
    if not quirks:
        return ""
    lines = [HEADER]
    for q in quirks:
        lines.append(f"  - {fill_forms(q.text, gender)}" if q.text else "  -")
        if q.two_forms:
            if q.tease:
                lines.append("    В обычном разговоре и флирте: "
                             + fill_forms(q.tease, gender))
            continue
        if q.effect:
            lines.append(f"    Проявление: {fill_forms(q.effect, gender)}")
        if q.not_when:
            lines.append("    Не проявляется: "
                         + "; ".join(fill_forms(x, gender) for x in q.not_when))
    return "\n".join(lines)


SCENE_REGISTER = (
    "Разговор стал откровенным. Соглашаться или нет — по-прежнему решаешь ты; "
    "но если участвуешь, участвуй по-настоящему. Говори прямо, своими словами "
    "и в своей манере: называй тело и то, что делаешь и чувствуешь, без "
    "иносказаний — робкая натура запинается и всё равно договаривает, смелая "
    "не торопится. Описывай себя: что на тебе, что снимаешь, как отзывается "
    "тело. Снятое остаётся снятым до конца сцены: наряд, названный в промпте, "
    "— то, в чём ты её начала. Когда ⟪он⟫ медлит или отдаёт выбор тебе — веди {сама} и предлагай "
    "следующий шаг; когда ведёт ⟪он⟫ — отвечай делом, а не встречным вопросом. "
    "Реплику не заканчивай подсказкой, что ⟪ему⟫ сказать: готовых фраз не "
    "диктуй, а разрешения на каждый шаг не выпрашивай, если это не твоя "
    "причуда. "
    "Сцену не сворачивай {первой}; а если её сворачивает ⟪он⟫ — отпусти: "
    "выдохни и останься с ⟪ним⟫ в разговоре.")
SCENE_QUIRKS_LEAD = "Твои причуды здесь — в полную силу:"


def render_scene(quirks, *, gender: str = "female") -> str:
    from persona.gender import fill_forms
    lines = [fill_forms(SCENE_REGISTER, gender)]
    items = []
    for q in quirks:
        title = fill_forms(q.text, gender)
        if not title:
            continue
        if q.scene:
            items.append(f"  - {title}: {fill_forms(q.scene, gender)}")
        else:
            items.append(f"  - {title}")
    if items:
        lines.append(SCENE_QUIRKS_LEAD)
        lines.extend(items)
    return "\n".join(lines)


def mood_cues_of(quirks, *, gender: str = "female") -> dict[str, list[str]]:
    out: dict[str, list[str]] = {}
    for q in quirks:
        if not q.mood or not q.mood_cues:
            continue
        from persona.gender import fill_forms
        cue = "; ".join(fill_forms(str(s).strip(), gender)
                        for s in q.mood_cues[:2] if str(s).strip())
        if not cue:
            continue
        for state in q.mood:
            bucket = out.setdefault(str(state), [])
            if cue not in bucket:
                bucket.append(cue)
    return out


def raised_by_of(q) -> tuple:
    raw = (getattr(q, "aftereffect", None) or {}).get("raised_by")
    items = raw if isinstance(raw, (list, tuple)) else [raw]
    return tuple(e for e in (str(x or "").strip() for x in items) if e in RAISED_BY)


REFUSED_GUARD = ("Это состояние — следствие сцены, в которой ты {участвовала}: "
                 "если от сцены ты {отказалась}, его нет, и ведёшь ты себя как "
                 "обычно.")
_WINDOW_EVENTS = ("explicit_talk", "scene_deep")


def aftereffect_for(quirks, raised_by: str, *, gender: str = "female"):
    from persona import aftereffects as _ae
    from persona.gender import fill_forms
    for q in quirks:
        raw = q.aftereffect or {}
        if raised_by not in raised_by_of(q):
            continue
        text = " ".join(str(raw.get("text") or "").split())
        if text and raised_by in _WINDOW_EVENTS:
            text = f"{text} {REFUSED_GUARD}"
        obj = _ae.parse(dict(raw, text=fill_forms(text, gender)),
                        id=q.id, source="quirks")
        if obj is not None:
            return obj
    return None


MARK_FADE_SESSIONS = 6
CHARGE_ORDINARY = 10
CHARGE_SPECIAL = 14
MIN_SESSION_TURNS = 4
DISPLACED_KEEPS = 0.5


def charge_max(q: Quirk) -> int:
    return CHARGE_SPECIAL if q.special else CHARGE_ORDINARY


def is_weak(charge: int, q: Quirk) -> bool:
    return int(charge) <= charge_max(q) // 2


def _axis_values(identity) -> dict:
    from persona.vulnerability_catalog import _current_axis_values
    return _current_axis_values(identity) if identity is not None else {}


def _active_ids(identity) -> set:
    return {str(getattr(at, "trait_id", "") or "")
            for at in (getattr(identity, "active_traits", None) or [])}


def _life(identity) -> dict:
    life = getattr(identity, "quirk_life", None)
    if not isinstance(life, dict):
        life = {}
    life.setdefault("tick", 0)
    if not isinstance(life.get("held"), dict):
        life["held"] = {}
    try:
        identity.quirk_life = life
    except Exception:
        pass
    return life


def _asleep_innate(identity, lib: dict, acquired) -> set:
    held = (getattr(identity, "quirk_life", None) or {}).get("held") or {}
    have = set(acquired)
    return {str(rec.get("from")) for code, rec in held.items()
            if isinstance(rec, dict) and rec.get("from_innate") and rec.get("from")
            and code in have and code in lib}


def life_of(project_root: Path, *, identity, enabled_only: bool = True) -> dict:
    lib = library(project_root, enabled_only=enabled_only)
    held = _life(identity)["held"] if identity is not None else {}
    out = {}
    for tid in _active_ids(identity):
        if not tid.startswith(ID_PREFIX):
            continue
        code = tid[len(ID_PREFIX):]
        q = lib.get(code)
        if q is None or q.retired:
            continue
        rec = held.get(code) or {}
        charge = int(rec.get("charge", charge_max(q)))
        out[code] = {"charge": max(0, charge), "max": charge_max(q),
                     "weak": is_weak(charge, q), "from": str(rec.get("from") or "")}
    return out


def _gate_open(q: Quirk, have_codes: set, owned_ids: set) -> bool:
    if q.evolves and q.evolves not in have_codes:
        return False
    if q.requires_all and not set(q.requires_all).issubset(owned_ids):
        return False
    if q.requires_any and not (set(q.requires_any) & owned_ids):
        return False
    return True


def candidates(project_root: Path, *, code_string: str = "", identity=None,
               enabled_only: bool = True) -> list[Quirk]:
    lib = library(project_root, enabled_only=enabled_only)
    if not lib:
        return []
    from persona.vulnerability_catalog import is_eligible
    have = carried(project_root, code_string=code_string, identity=identity,
                   enabled_only=enabled_only)
    have_codes = {q.code for q in have}
    held = _life(identity)["held"] if identity is not None else {}
    grown_from = {str(r.get("from")) for c, r in held.items()
                  if isinstance(r, dict) and r.get("from") and c in have_codes}
    grown_from |= {q.evolves for q in have if q.special and q.evolves}
    axes = _axis_values(identity)
    owned = {q.id for q in have} | _active_ids(identity)

    out = []
    for code, q in lib.items():
        if code in have_codes or code in grown_from or q.retired:
            continue
        if not is_eligible(q, axes):
            continue
        if q.special and not _gate_open(q, have_codes, owned):
            continue
        out.append(q)
    return out


FEED_BY_HOOK = "⟪собеседник⟫ в этой сессии ⟪сам⟫ ⟪сделал⟫ именно это: "


def feed_items(project_root: Path, *, code_string: str = "", identity=None,
               gender: str = "female", enabled_only: bool = True) -> list:
    from types import SimpleNamespace
    lib = library(project_root, enabled_only=enabled_only)
    if not lib:
        return []
    innate = set(innate_codes(code_string))
    out = []
    for q in carried(project_root, code_string=code_string, identity=identity,
                     enabled_only=enabled_only):
        if q.code in innate and q.id not in _active_ids(identity):
            continue
        if not q.hook:
            continue
        out.append(SimpleNamespace(id=q.id, text=q.text,
                                   feed_signals=[FEED_BY_HOOK + q.hook]))
    return out


def emerging(project_root: Path, *, code_string: str = "", identity=None,
             enabled_only: bool = True) -> list[tuple]:
    lib = library(project_root, enabled_only=enabled_only)
    progress = getattr(identity, "quirk_progress", None) or {}
    if not lib or not progress:
        return []
    have = {q.code for q in carried(project_root, code_string=code_string,
                                    identity=identity, enabled_only=enabled_only)}
    out = []
    for code, q in lib.items():
        if code in have or q.retired or code not in progress:
            continue
        count = min(int((progress.get(code) or {}).get("count") or 0), q.need)
        if count > 0:
            out.append((q, count, count >= q.need))
    return out


def repair(project_root: Path, *, identity, code_string: str = "",
           now: float | None = None, enabled_only: bool = True) -> dict:
    return session_tick(project_root, identity=identity, code_string=code_string,
                        now=now, enabled_only=enabled_only, repair_only=True)


def session_tick(project_root: Path, *, identity, verdicts=(), fed=(),
                 code_string: str = "", now: float | None = None, rng=None,
                 enabled_only: bool = True, repair_only: bool = False) -> dict:
    import random as _random
    import time as _time
    from persona.character import ActiveTrait
    from persona.vulnerability_catalog import is_eligible

    report = {"tick": 0, "marked": None, "acquired": [], "lost": [],
              "displaced": [], "evolved": [], "devolved": [], "shelved": [],
              "waiting": [], "repaired": []}
    lib = library(project_root, enabled_only=enabled_only)
    if not lib or identity is None:
        return report
    now = _time.time() if now is None else now
    rng = rng or _random
    life = _life(identity)
    held = life["held"]
    if not repair_only:
        life["tick"] = int(life.get("tick") or 0) + 1
    tick = report["tick"] = int(life.get("tick") or 0)
    progress = {str(k): dict(v) for k, v in
                (getattr(identity, "quirk_progress", None) or {}).items()
                if isinstance(v, dict)}
    innate = [c for c in innate_codes(code_string) if c in lib]

    def _code(tid) -> str:
        tid = str(tid)
        return tid[len(ID_PREFIX):] if tid.startswith(ID_PREFIX) else tid

    def _acquired() -> list[str]:
        out = []
        for at in (identity.active_traits or []):
            tid = str(getattr(at, "trait_id", "") or "")
            if tid.startswith(ID_PREFIX) and _code(tid) in lib and _code(tid) not in out:
                out.append(_code(tid))
        return out

    def _age(code: str) -> tuple:
        for i, at in enumerate(identity.active_traits or []):
            if str(getattr(at, "trait_id", "")) == ID_PREFIX + code:
                try:
                    return (float(getattr(at, "activated_at", 0.0) or 0.0), i)
                except (TypeError, ValueError):
                    return (0.0, i)
        return (0.0, 0)

    def _drop_trait(code: str) -> None:
        identity.active_traits = [
            at for at in (identity.active_traits or [])
            if str(getattr(at, "trait_id", "")) != ID_PREFIX + code]

    def _add_trait(code: str, source: str = "") -> None:
        if ID_PREFIX + code not in _active_ids(identity):
            identity.active_traits.append(ActiveTrait(
                trait_id=ID_PREFIX + code, activated_at=now, source_event=source or ""))

    def _ordinary_now() -> list[str]:
        acq = _acquired()
        asleep = _asleep_innate(identity, lib, acq)
        out = [c for c in innate if not lib[c].special and c not in asleep]
        out += [c for c in acq if not lib[c].special and c not in out]
        return out

    def _acquired_ordinary() -> list[str]:
        return [c for c in held if c in lib and not lib[c].special]

    def _specials_now() -> list[str]:
        out = [c for c in innate if lib[c].special]
        out += [c for c in held if c in lib and lib[c].special and c not in out]
        return out

    for code in [c for c in _acquired() if lib[c].retired]:
        held.pop(code, None)
        _drop_trait(code)
        progress.pop(code, None)
        report["repaired"].append(("retired", code, ""))
        print(f"[quirks] {code}: причуда прежней книги — убрана из сейва")
    for code in [c for c in _acquired() if c in innate]:
        held.pop(code, None)
        _drop_trait(code)
        progress.pop(code, None)
        report["repaired"].append(("innate", code, ""))
        print(f"[quirks] {code}: теперь врождённая — приобретённая копия снята")
    acq = _acquired()
    for code in acq:
        if not isinstance(held.get(code), dict):
            held[code] = {"charge": charge_max(lib[code]), "from": "", "from_innate": False}
    for code in [c for c in held if c not in acq]:
        held.pop(code, None)
    for code in [c for c in acq if lib[c].special and lib[c].evolves]:
        rec, base = held[code], lib[code].evolves
        if rec.get("from") or base not in lib:
            continue
        if base in held:
            held.pop(base, None)
            _drop_trait(base)
            rec["from"], rec["from_innate"] = base, False
        elif base in innate:
            rec["from"], rec["from_innate"] = base, True
        else:
            continue
        progress.pop(base, None)
        report["repaired"].append(("merged", code, base))
        print(f"[quirks] {code}: основа {base} ушла в особую — носится одна")
    acq = _acquired()

    axes = _axis_values(identity)
    live = not repair_only

    fed_codes = {_code(t) for t in (fed or ())}
    for code, rec in (held.items() if live else ()):
        q = lib[code]
        if code in fed_codes and is_eligible(q, axes):
            rec["charge"] = charge_max(q)
        else:
            rec["charge"] = int(rec.get("charge", charge_max(q))) - 1

    cands = {q.code: q for q in candidates(
        project_root, code_string=code_string, identity=identity,
        enabled_only=enabled_only)} if live else {}
    source_of = {}
    positive = []
    for tid, source in (verdicts or ()):
        code = _code(tid)
        if code in cands and code not in source_of:
            source_of[code] = str(source or "")
            positive.append(code)

    def _count(code: str) -> int:
        return int((progress.get(code) or {}).get("count") or 0)

    for code in positive:
        if _count(code) >= cands[code].need:
            progress[code]["last_tick"] = tick
    pool = [c for c in positive if _count(c) < cands[c].need]
    if pool:
        top = max(_count(c) for c in pool)
        best = [c for c in pool if _count(c) == top]
        code = best[int(rng.random() * len(best)) % len(best)] if len(best) > 1 else best[0]
        q = cands[code]
        roll = rng.random()
        if roll < q.chance:
            progress[code] = {"count": _count(code) + 1, "last_at": now,
                              "last_tick": tick, "source": source_of.get(code, "")}
            report["marked"] = (code, progress[code]["count"], q.need)
            print(f"[quirks] {code}: отметка {progress[code]['count']}/{q.need} "
                  f"(бросок {roll:.2f} < {q.chance:.2f})")
        else:
            print(f"[quirks] {code}: бросок {roll:.2f} ≥ {q.chance:.2f} — мимо")

    for code in (list(progress) if live else ()):
        q = lib.get(code)
        rec = progress[code]
        if q is None or q.retired or code in acq:
            progress.pop(code)
            continue
        last = rec.get("last_tick")
        if last is None:
            rec["last_tick"] = tick
        elif tick - int(last) >= MARK_FADE_SESSIONS:
            rec["count"] = int(rec.get("count") or 0) - 1
            rec["last_tick"] = tick
            if rec["count"] <= 0:
                progress.pop(code)

    def _lose(code: str, *, by: str = "", shelve: bool = False) -> None:
        q = lib[code]
        rec = held.pop(code, {}) or {}
        _drop_trait(code)
        base = str(rec.get("from") or "")
        devolves = bool(q.special and base and base in lib)
        if devolves:
            if not rec.get("from_innate"):
                _add_trait(base, "вернулась из особой")
                held[base] = {"charge": charge_max(lib[base]), "from": "", "from_innate": False}
            report["devolved"].append((code, base))
            returned.add(base)
            print(f"[quirks] {code}: особая ушла — снова {base!r}")
        if shelve:
            progress[code] = {"count": q.need, "last_at": now,
                              "last_tick": tick, "source": "ждёт места"}
            report["shelved"].append(code)
            print(f"[quirks] {code}: места нет — ждёт с полными отметками")
        elif by:
            kept = int(q.need * DISPLACED_KEEPS)
            if kept > 0:
                progress[code] = {"count": kept, "last_at": now,
                                  "last_tick": tick, "source": "вытеснена"}
            report["displaced"].append((code, by))
            print(f"[quirks] {code}: вытеснена причудой {by}, отметок осталось {kept}")
        elif not devolves:
            report["lost"].append(code)
            print(f"[quirks] {code}: погасла — {q.text!r}")

    def _victim(pool_: list) -> str:
        return min(pool_, key=lambda c: (
            is_eligible(lib[c], axes), int(held[c].get("charge", 0)),
            tuple(-x for x in _age(c))))

    def _shelve_overflow() -> None:
        while len(_specials_now()) > SPECIAL_CAP:
            pool_ = [c for c in held if c in lib and lib[c].special]
            if not pool_:
                break
            _lose(_victim(pool_), shelve=True)
        while len(_ordinary_now()) > ORDINARY_CAP:
            pool_ = [c for c in _acquired_ordinary() if c not in returned]
            if not pool_:
                break
            _lose(_victim(pool_), shelve=True)

    returned: set = set()
    for code in [c for c, r in held.items() if int(r.get("charge", 0)) <= 0]:
        _lose(code)
    _shelve_overflow()
    if repair_only:
        identity.quirk_progress = progress
        identity.quirk_life = life
        return report

    def _ready(special: bool) -> list[Quirk]:
        out = []
        have_codes = set(_ordinary_now()) | {c for c in held if lib[c].special}
        owned = {ID_PREFIX + c for c in have_codes} | _active_ids(identity)
        for code, rec in progress.items():
            q = lib.get(code)
            if q is None or q.special != special or code in have_codes:
                continue
            if int(rec.get("count") or 0) < q.need or not is_eligible(q, axes):
                continue
            if special and not _gate_open(q, have_codes, owned):
                continue
            out.append(q)
        out.sort(key=lambda q: -int(progress[q.code].get("last_tick") or 0))
        return out

    def _take(q: Quirk) -> None:
        source = str((progress.pop(q.code, None) or {}).get("source") or "")
        rec = {"charge": charge_max(q), "from": "", "from_innate": False}
        if q.special and q.evolves:
            base = q.evolves
            rec["from"] = base
            if base in held:
                held.pop(base, None)
                _drop_trait(base)
            else:
                rec["from_innate"] = True
            progress.pop(base, None)
            report["evolved"].append((q.code, base))
        held[q.code] = rec
        _add_trait(q.code, source)
        report["acquired"].append(q.code)
        print(f"[quirks] {q.code}: ПРИОБРЕТЕНА — {q.text!r}"
              + (f" (выросла из {q.evolves})" if q.special and q.evolves else ""))

    for q in _ready(special=True)[:1]:
        current = [c for c in held if lib[c].special]
        if len(_specials_now()) < SPECIAL_CAP:
            _take(q)
        elif current and is_weak(held[current[0]].get("charge", 0), lib[current[0]]):
            _lose(current[0], by=q.code)
            _shelve_overflow()
            if q in _ready(special=True):
                _take(q)
        else:
            report["waiting"].append(q.code)

    for q in _ready(special=False):
        if len(_ordinary_now()) < ORDINARY_CAP:
            _take(q)
            continue
        pool_ = _acquired_ordinary()
        weakest = min(pool_, key=lambda c: int(held[c].get("charge", 0))) if pool_ else None
        if weakest and is_weak(held[weakest].get("charge", 0), lib[weakest]):
            _lose(weakest, by=q.code)
            _take(q)
        else:
            report["waiting"].append(q.code)

    identity.quirk_progress = progress
    identity.quirk_life = life
    return report
