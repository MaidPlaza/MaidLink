from __future__ import annotations

import random as _random
import time as _time
from types import SimpleNamespace

KINDS = ("strength", "vulnerability")

INNATE_CAP = 1
ACQUIRED_CAP = 1
SPECIAL_CAP = 1
MARK_FADE_SESSIONS = 6
CHARGE_ORDINARY = 10
CHARGE_SPECIAL = 14
MIN_SESSION_TURNS = 4
STRUCK_ORDINARY = 3
STRUCK_SPECIAL = 5
HEAL_COST = 3
DISPLACED_KEEPS = 0.5

QUIRK_PREFIX = "quirk_"

HOOK_DONE = "⟪собеседник⟫ в этой сессии ⟪сам⟫ ⟪сделал⟫ именно это: "


def _catalog(kind: str) -> dict:
    from persona import vulnerability_catalog as vc
    return vc.load_strength_catalog() if kind == "strength" else vc.load_catalog()


def book(kind: str) -> dict:
    return {tid: t for tid, t in _catalog(kind).items()
            if getattr(t, "manner", "") and not getattr(t, "universal", False)}


def kind_of(tid: str) -> str:
    for kind in KINDS:
        if tid in book(kind):
            return kind
    return ""


def charge_max(t) -> int:
    return CHARGE_SPECIAL if getattr(t, "special", False) else CHARGE_ORDINARY


def is_weak(charge: int, t) -> bool:
    return int(charge) <= charge_max(t) // 2


def struck_span(t) -> int:
    return STRUCK_SPECIAL if getattr(t, "special", False) else STRUCK_ORDINARY


def _axis_values(identity) -> dict:
    from persona.vulnerability_catalog import _current_axis_values
    return _current_axis_values(identity) if identity is not None else {}


def _eligible(t, axes: dict) -> bool:
    from persona.vulnerability_catalog import is_eligible
    return is_eligible(t, axes)


def _life(identity) -> dict:
    life = getattr(identity, "trait_life", None)
    if not isinstance(life, dict):
        life = {}
    life.setdefault("tick", 0)
    for key in ("held", "struck"):
        if not isinstance(life.get(key), dict):
            life[key] = {}
    try:
        identity.trait_life = life
    except Exception:
        pass
    return life


def _progress(identity) -> dict:
    progress = getattr(identity, "trait_progress", None)
    if not isinstance(progress, dict):
        progress = {}
    try:
        identity.trait_progress = progress
    except Exception:
        pass
    return progress


def innate_ids(character, kind: str) -> list[str]:
    box = getattr(character, "conditional_strengths" if kind == "strength"
                  else "conditional_vulnerabilities", None)
    known = book(kind)
    out = []
    for tid in (getattr(box, "innate", None) or []):
        if tid in known and tid not in out:
            out.append(tid)
    return out[:INNATE_CAP]


def _held_of(identity, kind: str) -> dict:
    known = book(kind)
    return {tid: rec for tid, rec in _life(identity)["held"].items()
            if tid in known and isinstance(rec, dict)}


def _asleep(identity, kind: str) -> set:
    return {str(rec.get("from")) for rec in _held_of(identity, kind).values()
            if rec.get("from_innate") and rec.get("from")}


def carried(character, identity, kind: str) -> list:
    known = book(kind)
    if not known or identity is None:
        return []
    asleep = _asleep(identity, kind)
    ids = [tid for tid in innate_ids(character, kind) if tid not in asleep]
    ids += [tid for tid in _held_of(identity, kind) if tid not in ids]
    order = list(known)
    return sorted((known[tid] for tid in ids),
                  key=lambda t: (not t.special, order.index(t.id)))


def carried_ids(character, identity) -> set:
    return {t.id for kind in KINDS for t in carried(character, identity, kind)}


def excess(identity) -> list:
    if identity is None:
        return []
    axes = _axis_values(identity)
    return [t for t in _catalog("vulnerability").values()
            if getattr(t, "universal", False) and getattr(t, "manner", "")
            and _eligible(t, axes)]


def struck_of(character, identity) -> dict:
    have = carried_ids(character, identity)
    return {tid: rec for tid, rec in _life(identity)["struck"].items()
            if tid in have and isinstance(rec, dict) and int(rec.get("left") or 0) > 0}


def _gate_open(t, have: set, owned: set) -> bool:
    if t.evolves and t.evolves not in have:
        return False
    if t.requires_all and not set(t.requires_all).issubset(owned):
        return False
    if t.requires_any and not (set(t.requires_any) & owned):
        return False
    return True


def candidates(character, identity, kind: str) -> list:
    known = book(kind)
    if not known or identity is None:
        return []
    have = {t.id for t in carried(character, identity, kind)}
    grown = {str(rec.get("from")) for rec in _held_of(identity, kind).values()
             if rec.get("from")}
    grown |= set(innate_ids(character, kind)) & _asleep(identity, kind)
    axes = _axis_values(identity)
    owned = carried_ids(character, identity)
    out = []
    for tid, t in known.items():
        if tid in have or tid in grown or not _eligible(t, axes):
            continue
        if t.special and not _gate_open(t, have, owned):
            continue
        out.append(t)
    return out


def judge_events(character, identity, kind: str) -> list:
    seen, out = set(), []
    for t in carried(character, identity, kind) + candidates(character, identity, kind):
        if t.id not in seen and t.gain_signals:
            seen.add(t.id)
            out.append(t)
    return out


def judge_hooks(character, identity) -> list:
    if identity is None:
        return []
    struck = struck_of(character, identity)
    out = []
    for kind in KINDS:
        held = _held_of(identity, kind)
        for t in carried(character, identity, kind):
            if not t.hook:
                continue
            if t.id in held or (kind == "vulnerability" and t.id in struck):
                out.append(SimpleNamespace(id=t.id, text=t.text,
                                           feed_signals=[HOOK_DONE + t.hook]))
    return out


def migrate_legacy(character, identity) -> list:
    traits = list(getattr(identity, "active_traits", None) or [])
    legacy = [at for at in traits
              if not str(getattr(at, "trait_id", "")).startswith(QUIRK_PREFIX)]
    if not legacy:
        return []
    have = carried_ids(character, identity)
    struck = _life(identity)["struck"]
    moved = []
    for at in legacy:
        tid = str(getattr(at, "trait_id", "") or "")
        if tid in have and tid not in struck:
            kind = kind_of(tid)
            struck[tid] = {"left": struck_span(book(kind)[tid]),
                           "source": str(getattr(at, "source_event", "") or "")}
            moved.append(tid)
    identity.active_traits = [at for at in traits if at not in legacy]
    print(f"[traits] прежняя механика: снято {len(legacy)}, "
          f"осталось задетыми {moved}")
    return moved


def session_tick(character, identity, *, events=(), helped=(), now=None,
                 rng=None, count: bool = True) -> dict:
    report = {"tick": 0, "marked": [], "acquired": [], "lost": [], "displaced": [],
              "evolved": [], "devolved": [], "shelved": [], "waiting": [],
              "struck": [], "healed": [], "migrated": []}
    if identity is None or not any(book(k) for k in KINDS):
        return report
    now = _time.time() if now is None else now
    rng = rng or _random
    report["migrated"] = migrate_legacy(character, identity)
    life = _life(identity)
    if not count:
        report["tick"] = int(life.get("tick") or 0)
        return report
    life["tick"] = int(life.get("tick") or 0) + 1
    tick = report["tick"] = life["tick"]
    held, struck = life["held"], life["struck"]
    progress = _progress(identity)
    axes = _axis_values(identity)
    event_of = {}
    for tid, source in (events or ()):
        event_of.setdefault(str(tid), str(source or ""))
    helped = {str(t) for t in (helped or ())}

    for kind in KINDS:
        known = book(kind)
        if not known:
            continue
        innate = innate_ids(character, kind)
        before = [t.id for t in carried(character, identity, kind)]
        cands = {t.id: t for t in candidates(character, identity, kind)}

        def _mine() -> dict:
            return {tid: rec for tid, rec in held.items()
                    if tid in known and isinstance(rec, dict)}

        for tid, rec in _mine().items():
            t = known[tid]
            top = charge_max(t)
            charge = int(rec.get("charge", top))
            fits = _eligible(t, axes)
            if kind == "strength":
                rec["charge"] = top if (tid in helped and fits) else charge - 1
            elif tid in event_of and fits:
                rec["charge"] = top
            elif tid in helped:
                rec["charge"] = charge - HEAL_COST
            else:
                rec["charge"] = charge - 1

        for tid in before:
            t = known[tid]
            if kind == "vulnerability" and tid in helped:
                if struck.pop(tid, None) is not None:
                    report["healed"].append(tid)
                    print(f"[traits] {tid}: помогли — отпустило")
                continue
            if tid in event_of:
                struck[tid] = {"left": struck_span(t), "source": event_of[tid]}
                report["struck"].append(tid)
                print(f"[traits] {tid}: {'в ударе' if kind == 'strength' else 'задета'} "
                      f"на {struck_span(t)} разг. — {event_of[tid]!r}")
            elif tid in struck:
                struck[tid]["left"] = int(struck[tid].get("left") or 0) - 1
                if struck[tid]["left"] <= 0:
                    struck.pop(tid)

        def _count(tid: str) -> int:
            return int((progress.get(tid) or {}).get("count") or 0)

        positive = [tid for tid in event_of if tid in cands]
        for tid in positive:
            if _count(tid) >= cands[tid].need:
                progress[tid]["last_tick"] = tick
        pool = [tid for tid in positive if _count(tid) < cands[tid].need]
        if pool:
            top = max(_count(tid) for tid in pool)
            best = [tid for tid in pool if _count(tid) == top]
            tid = best[int(rng.random() * len(best)) % len(best)] if len(best) > 1 else best[0]
            t = cands[tid]
            roll = rng.random()
            if roll < t.chance:
                progress[tid] = {"count": _count(tid) + 1, "last_tick": tick,
                                 "source": event_of.get(tid, "")}
                report["marked"].append((tid, progress[tid]["count"], t.need))
                print(f"[traits] {tid}: отметка {progress[tid]['count']}/{t.need} "
                      f"(бросок {roll:.2f} < {t.chance:.2f})")
            else:
                print(f"[traits] {tid}: бросок {roll:.2f} ≥ {t.chance:.2f} — мимо")
        for tid in [x for x in progress if x in known]:
            rec = progress[tid]
            if tid in _mine():
                progress.pop(tid)
                continue
            last = rec.get("last_tick")
            if last is None:
                rec["last_tick"] = tick
            elif tick - int(last) >= MARK_FADE_SESSIONS:
                rec["count"] = int(rec.get("count") or 0) - 1
                rec["last_tick"] = tick
                if rec["count"] <= 0:
                    progress.pop(tid)

        returned: set = set()

        def _take_back(base: str) -> None:
            held[base] = {"charge": charge_max(known[base]), "from": "",
                          "from_innate": False, "at": now, "source": "вернулось из особого"}

        def _lose(tid: str, *, by: str = "", shelve: bool = False) -> None:
            t = known[tid]
            rec = held.pop(tid, {}) or {}
            struck.pop(tid, None)
            base = str(rec.get("from") or "")
            devolves = bool(t.special and base and base in known)
            if devolves:
                if not rec.get("from_innate"):
                    _take_back(base)
                    returned.add(base)
                report["devolved"].append((tid, base))
                print(f"[traits] {tid}: особое ушло — снова {base!r}")
            if shelve:
                progress[tid] = {"count": t.need, "last_tick": tick, "source": "ждёт места"}
                report["shelved"].append(tid)
                print(f"[traits] {tid}: места нет — ждёт с полными отметками")
            elif by:
                kept = int(t.need * DISPLACED_KEEPS)
                if kept > 0:
                    progress[tid] = {"count": kept, "last_tick": tick, "source": "вытеснено"}
                report["displaced"].append((tid, by))
                print(f"[traits] {tid}: вытеснено свойством {by}, отметок осталось {kept}")
            elif not devolves:
                report["lost"].append(tid)
                print(f"[traits] {tid}: ушло — {t.text!r}")

        def _acquired() -> list:
            return [tid for tid in _mine() if not known[tid].special]

        def _specials() -> list:
            return [tid for tid in _mine() if known[tid].special]

        def _shelve_overflow() -> None:
            while len(_acquired()) > ACQUIRED_CAP:
                pool_ = [tid for tid in _acquired() if tid not in returned]
                if not pool_:
                    break
                _lose(min(pool_, key=lambda x: int(held[x].get("charge", 0))), shelve=True)

        for tid in [x for x, rec in _mine().items() if int(rec.get("charge", 0)) <= 0]:
            _lose(tid)
        _shelve_overflow()

        def _ready(special: bool) -> list:
            have = set(innate) - _asleep(identity, kind) | set(_mine())
            owned = carried_ids(character, identity)
            out = []
            for tid, rec in progress.items():
                t = known.get(tid)
                if t is None or t.special != special or tid in have:
                    continue
                if int(rec.get("count") or 0) < t.need or not _eligible(t, axes):
                    continue
                if special and not _gate_open(t, have, owned):
                    continue
                out.append(t)
            out.sort(key=lambda t: -int(progress[t.id].get("last_tick") or 0))
            return out

        def _take(t) -> None:
            source = str((progress.pop(t.id, None) or {}).get("source") or "")
            rec = {"charge": charge_max(t), "from": "", "from_innate": False,
                   "at": now, "source": source}
            if t.special and t.evolves:
                base = t.evolves
                rec["from"] = base
                if base in held:
                    held.pop(base, None)
                else:
                    rec["from_innate"] = True
                struck.pop(base, None)
                progress.pop(base, None)
                report["evolved"].append((t.id, base))
            held[t.id] = rec
            report["acquired"].append(t.id)
            print(f"[traits] {t.id}: ПОЛУЧЕНО — {t.text!r}"
                  + (f" (выросло из {t.evolves})" if t.special and t.evolves else ""))

        for t in _ready(special=True)[:1]:
            current = _specials()
            if len(current) < SPECIAL_CAP:
                _take(t)
            elif is_weak(held[current[0]].get("charge", 0), known[current[0]]):
                _lose(current[0], by=t.id)
                _shelve_overflow()
                if t in _ready(special=True):
                    _take(t)
            else:
                report["waiting"].append(t.id)

        for t in _ready(special=False):
            current = _acquired()
            if len(current) < ACQUIRED_CAP:
                _take(t)
            elif is_weak(held[current[0]].get("charge", 0), known[current[0]]):
                _lose(current[0], by=t.id)
                _take(t)
            else:
                report["waiting"].append(t.id)

    have_all = carried_ids(character, identity)
    for tid in [x for x in struck if x not in have_all]:
        struck.pop(tid)
    return report


HEADERS = {
    "strength": (
        "Твои сильные стороны — на что в тебе можно опереться. Они с тобой "
        "всегда: это не поручения, а то, как ты поступаешь, когда выпадает "
        "повод. Отыгрывай их, а не объявляй: названий вслух не произноси и "
        "себя не хвали."),
    "vulnerability": (
        "Твои уязвимости — что тебя задевает и как это в тебе видно. Они с "
        "тобой всегда, но срабатывают по поводу: без повода ты о них не "
        "вспоминаешь и обиды не ищешь. Отыгрывай их, а не объявляй: названий "
        "вслух не произноси и себя не объясняй. Когда ⟪собеседник⟫ делает то, "
        "что тебе помогает, — отпускает по-настоящему."),
}
MANNER_LABEL = "Как это в тебе видно: "
STRUCK_LABELS = {"strength": "в ударе", "vulnerability": "{задета}"}

STRUCK_LEAD = ("С прошлых разговоров в тебе осталось вот что. Это твоё "
               "состояние сейчас, с первой реплики:")
STRUCK_CODA = ("Отыгрывай это в своей манере, вслух не объявляй и не объясняй. "
               "Состояние держится весь разговор — и в делах, и когда тема "
               "сменилась; уходит оно так, как сказано в самом тексте.")


def render_block(character, identity, kind: str) -> str:
    from persona.gender import fill_forms, gender_of
    if identity is None:
        return ""
    migrate_legacy(character, identity)
    gender = gender_of(character)
    items = carried(character, identity, kind)
    extra = excess(identity) if kind == "vulnerability" else []
    if not items and not extra:
        return ""
    lines = [HEADERS[kind]]
    for t in items + extra:
        lines.append(f"  - {fill_forms(t.text, gender)}")
        lines.append("    " + MANNER_LABEL + fill_forms(" ".join(t.manner.split()), gender))
    return "\n".join(lines)


def render_struck(character, identity) -> str:
    from persona.gender import fill_forms, gender_of
    if identity is None:
        return ""
    migrate_legacy(character, identity)
    struck = struck_of(character, identity)
    if not struck:
        return ""
    gender = gender_of(character)
    items = []
    for kind in KINDS:
        for t in carried(character, identity, kind):
            hit = struck.get(t.id)
            body = " ".join((t.state if t.special and t.state else t.struck).split())
            if not hit or not body:
                continue
            label = fill_forms(STRUCK_LABELS[kind], gender)
            source = str(hit.get("source") or "").strip()
            items.append(f"  - {fill_forms(t.text, gender)} — {label}"
                         + (f" ({source})" if source else "")
                         + f": {fill_forms(body, gender)}")
    if not items:
        return ""
    return "\n".join([STRUCK_LEAD, *items, STRUCK_CODA])


def mood_cues(character, identity) -> dict:
    from persona.gender import fill_forms, gender_of
    gender = gender_of(character)
    out: dict = {}
    items = [t for kind in KINDS for t in carried(character, identity, kind)]
    for t in items + excess(identity):
        cues = [fill_forms(str(s).strip(), gender)
                for s in (t.trigger_signals or [])[:2] if str(s).strip()]
        if not t.mood or not cues:
            continue
        cue = "; ".join(cues)
        for state in t.mood:
            bucket = out.setdefault(str(state), [])
            if cue not in bucket:
                bucket.append(cue)
    return out


def card_rows(character, identity) -> list[dict]:
    out = []
    if identity is None:
        return out
    migrate_legacy(character, identity)
    struck = struck_of(character, identity)
    for kind in KINDS:
        known = book(kind)
        held = _held_of(identity, kind)
        innate = set(innate_ids(character, kind))
        for t in carried(character, identity, kind):
            rec = held.get(t.id)
            row = {"trait": t, "kind": kind, "innate": t.id in innate and rec is None,
                   "special": bool(t.special), "struck": struck.get(t.id)}
            if rec is not None:
                charge = int(rec.get("charge", charge_max(t)))
                row.update(charge=max(0, charge), charge_max=charge_max(t),
                           weak=is_weak(charge, t), at=float(rec.get("at") or 0.0),
                           source=str(rec.get("source") or ""))
                base = known.get(str(rec.get("from") or ""))
                if base is not None:
                    row["grew_from"] = base
            out.append(row)
    for t in excess(identity):
        out.append({"trait": t, "kind": "vulnerability", "innate": False,
                    "special": False, "struck": None, "excess": True})
    return out


def emerging(character, identity) -> list[tuple]:
    if identity is None:
        return []
    progress = _progress(identity)
    out = []
    for kind in KINDS:
        have = {t.id for t in carried(character, identity, kind)}
        for tid, t in book(kind).items():
            if tid in have or tid not in progress:
                continue
            count = min(int((progress.get(tid) or {}).get("count") or 0), t.need)
            if count > 0:
                out.append((t, kind, count, count >= t.need))
    return out
