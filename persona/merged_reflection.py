from __future__ import annotations

import time
from dataclasses import dataclass

from services.log_privacy import priv

EXTRACT_SECTIONS = ("сущности", "события", "связи", "петли_закрыть", "петли_открыть",
                    "темы", "предпочтения", "правила", "привычки")
INSIGHT_SECTIONS = ("дневник", "изменения")
SUMMARY_SECTION = "сводка"

SHARED_THINKING = False

ASK_ATTEMPTS = 2

EXTRACT_MAX_TOKENS = 32000
INSIGHT_MAX_TOKENS = 8192
SUMMARY_MAX_TOKENS = 2048
OPINIONS_MAX_TOKENS = 16000
OPINIONS_PER_REQUEST = 40

TRENDS_SECTION = "тренды"
AXES_SECTION = "оси_характера"
INNER_SECTION = "внутренний_мир"
REL_SECTION_PREFIX = "отношения_"
REGARD_SECTION = "оценка"
DIARY_THINKING = True
DIARY_MAX_TOKENS = 8192

_INNER_KEY = {"сущности": "records", "события": "records", "связи": "relations",
              "петли_закрыть": "loops", "петли_открыть": "loops", "темы": "topics",
              "предпочтения": "preferences", "правила": "rules", "привычки": "habits"}


def enabled(client) -> bool:
    return bool(getattr(getattr(client, "backend", None), "merged_reflection", False))


def session_budget(client) -> int:
    from memory.unified import EXTRACT_TOKEN_BUDGET
    own = int(getattr(getattr(client, "backend", None), "reflection_session_budget", 0) or 0)
    if not own:
        return EXTRACT_TOKEN_BUDGET
    window = getattr(getattr(client, "config", None), "remote_window", 0)
    if not isinstance(window, int) or window <= 0:
        return own
    from services.addon_mask import RATIO_WORST, RESERVE
    return min(own, max(EXTRACT_TOKEN_BUDGET, int((window - RESERVE) / RATIO_WORST)))


def _mask_room(client, messages):
    if not callable(getattr(type(client), "mask_room", None)):
        return None
    from memory.conversation import estimate_tokens
    total = sum(estimate_tokens(m.get("content") or "") for m in messages or [])
    return client.mask_room(min(total, session_budget(client)), zone="reflection", worst=True)


@dataclass
class SessionPrefix:
    system: str
    transcript: str
    sections: tuple
    replies: int
    total: int

    def user(self, tail: str) -> list[dict]:
        return [{"role": "user",
                 "content": f"<разговор>\n{self.transcript}\n</разговор>\n\n{tail}"}]


def build_prefix(persona, memory, messages: list[dict], *, client) -> SessionPrefix:
    from memory.conversation import tail_by_tokens
    from memory.entity_schema import ENTITY_TYPE_TOPIC, is_entity_card
    from memory.habit_extraction import HABIT_EXTRACT_PROMPT, _existing_list
    from memory.loop_extraction import _build_close_system
    from memory.loop_extraction import _build_extraction_system as _loops_system
    from memory.relation_extraction import _build_extraction_system as _relations_system
    from memory.topic_extraction import _build_extraction_system as _topics_system
    from memory.unified import format_dialogue
    from persona.character_context import resolve_honorific
    from persona.evolution import _gender_hint
    from persona.sleep import persona_parts
    from prompts.reflection import (DIARY_PROMPT, EVOLUTION_PROMPT,
                                    MERGED_REFLECTION_HEADER, MERGED_SECTION_TITLE,
                                    RULES_EXTRACT_PROMPT, SESSION_SUMMARY_PROMPT,
                                    _ENTITIES_TASK, _EVENTS_TASK, _EXTRACT_PREAMBLE)
    from services.recurring_schedule import MAX_ACTIVE_RECURRING, active_recurring

    character = persona.character
    name = character.name
    honorific = resolve_honorific(character)
    gender_hint = _gender_hint(character)

    recent = tail_by_tokens(messages, session_budget(client),
                            room=_mask_room(client, messages))
    transcript = format_dialogue(recent, honorific, name)

    fmt = dict(char_name=name, honorific=honorific, gender_hint=gender_hint,
               known=memory._build_known_list())
    cards = [r for r in memory.records
             if is_entity_card(r) and not getattr(r, "is_forgotten", False)
             and (r.details or {}).get("entity_type") != ENTITY_TYPE_TOPIC]
    open_loops = memory.get_open_loops()

    sections: list[tuple[str, str]] = [
        ("сущности", _ENTITIES_TASK.format(**fmt)),
        ("события", _EVENTS_TASK.format(**fmt)),
        ("связи", _relations_system(cards, name, honorific)),
    ]
    if open_loops:
        sections.append(("петли_закрыть", _build_close_system(open_loops, name, honorific)))
    sections += [
        ("петли_открыть", _loops_system(open_loops, name, honorific)),
        ("темы", _topics_system(name, honorific)),
        ("предпочтения", memory.preferences_prompt(name, honorific)),
        ("правила", RULES_EXTRACT_PROMPT.format(char_name=name, honorific=honorific)),
    ]
    if len(active_recurring(memory)) < MAX_ACTIVE_RECURRING:
        sections.append(("привычки", HABIT_EXTRACT_PROMPT.format(
            char_name=name, honorific=honorific, existing_list=_existing_list(memory))))
    sections += [
        ("дневник", DIARY_PROMPT.format(honorific=honorific, name=name,
                                        gender_hint=gender_hint)),
        ("изменения", EVOLUTION_PROMPT.format()),
        (SUMMARY_SECTION, SESSION_SUMMARY_PROMPT.format(
            name=name, honorific=honorific, gender_hint=gender_hint)),
    ]

    parts = [MERGED_REFLECTION_HEADER.format(char_name=name, honorific=honorific),
             gender_hint,
             "\n\n".join(persona_parts(character)),
             "===== ИЗВЛЕЧЕНИЕ: общее для разделов «сущности» … «привычки» =====\n"
             + _EXTRACT_PREAMBLE.format(**fmt).strip()]
    parts += [MERGED_SECTION_TITLE.format(key=key) + "\n" + text.strip()
              for key, text in sections]
    return SessionPrefix(system="\n\n".join(parts), transcript=transcript,
                         sections=tuple(k for k, _ in sections),
                         replies=len(recent), total=len(messages or []))


def _ask(prefix, client, keys, *, label: str, max_tokens: int,
         thinking: bool | None = None, before: str = "") -> dict | None:
    from memory.unified import _parse_llm_json
    from prompts.reflection import MERGED_SELECTOR

    keys = [k for k in keys if k in prefix.sections]
    if not keys:
        return None
    tail = MERGED_SELECTOR.format(keys=", ".join(keys))
    if before:
        tail = f"{before}\n\n{tail}"
    for attempt in range(1, ASK_ATTEMPTS + 1):
        again = " — повтор" if attempt < ASK_ATTEMPTS else ""
        try:
            response = client.chat(
                messages=prefix.user(tail),
                system=prefix.system,
                thinking=SHARED_THINKING if thinking is None else thinking, label=label,
                max_tokens=max_tokens)
        except Exception as e:
            print(f"[refl-merged] «{label}»: запрос не удался ({type(e).__name__}: {e})")
            return None
        data = _parse_llm_json(response or "")
        if not isinstance(data, dict):
            print(f"[refl-merged] «{label}»: ответ не разобран как JSON "
                  f"({len(response or '')} симв.){again}")
            continue
        norm = {str(k).strip().strip("«»\"'").lower(): v for k, v in data.items()}
        if not any(k in norm for k in keys):
            if len(keys) == 1:
                return {keys[0]: data}
            print(f"[refl-merged] «{label}»: в ответе нет ни одного раздела из "
                  f"{keys}{again}")
            continue
        missing = [k for k in keys if k not in norm]
        if missing:
            print(f"[refl-merged] «{label}»: в ответе нет разделов {missing}")
        return norm
    return None


def _items(data: dict, key: str) -> list:
    value = data.get(key)
    if isinstance(value, dict):
        value = value.get(_INNER_KEY[key])
    return value if isinstance(value, list) else []


def extract(prefix: SessionPrefix, client, memory) -> dict | None:
    from memory.habit_extraction import apply_habits
    from memory.loop_extraction import apply_loop_directives
    from memory.relation_extraction import apply_relation_directives
    from memory.topic_extraction import apply_topic_opinions

    data = _ask(prefix, client, EXTRACT_SECTIONS, label="Рефлексия: извлечение",
                max_tokens=EXTRACT_MAX_TOKENS)
    if data is None:
        return None

    for r in memory.records:
        if r.details.get("_fresh"):
            del r.details["_fresh"]

    def _directives(key: str, action: str) -> list:
        out = []
        for item in _items(data, key):
            if isinstance(item, dict):
                out.append({**item, "action": action})
        return out

    res: dict = {}
    steps = (
        ("records", lambda: memory._apply_extracted_records(
            _items(data, "сущности") + _items(data, "события"))),
        ("relations", lambda: apply_relation_directives(_items(data, "связи"), memory)),
        ("loops_closed", lambda: apply_loop_directives(
            _directives("петли_закрыть", "close"), memory)),
        ("loops_opened", lambda: apply_loop_directives(
            _directives("петли_открыть", "open"), memory)),
        ("topics", lambda: apply_topic_opinions(_items(data, "темы"), memory)),
        ("preferences", lambda: memory._apply_preference_items(_items(data, "предпочтения"))),
        ("rules", lambda: memory.apply_user_rules(_items(data, "правила"))),
        ("habits", lambda: apply_habits(_items(data, "привычки"), memory)),
    )
    for name, fn in steps:
        try:
            res[name] = fn()
        except Exception as e:
            print(f"[refl-merged] извлечение: раздел {name} не применён "
                  f"({type(e).__name__}: {e})")
    memory.save()
    return res


def insight(prefix: SessionPrefix, client):
    from persona.sleep import SleepResult, apply_evolution

    data = _ask(prefix, client, INSIGHT_SECTIONS, label="Рефлексия: дневник и изменения",
                max_tokens=INSIGHT_MAX_TOKENS)
    if data is None:
        return None
    diary = data.get("дневник")
    if isinstance(diary, dict):
        diary = next((v for v in diary.values() if isinstance(v, str) and v.strip()), "")
    if not isinstance(diary, str) or not diary.strip():
        print("[refl-merged] дневник: в ответе нет текста записи")
        return None
    result = SleepResult(timestamp=time.time())
    result.diary_entry = diary.strip()
    evo = data.get("изменения")
    if isinstance(evo, dict):
        try:
            apply_evolution(result, evo)
        except Exception as e:
            print(f"[refl-merged] изменения не разобраны ({type(e).__name__}: {e})")
    return result


def session_summary(prefix: SessionPrefix, client) -> str | None:
    data = _ask(prefix, client, (SUMMARY_SECTION,), label="Сводка сессии",
                max_tokens=SUMMARY_MAX_TOKENS)
    if data is None:
        return None
    value = data.get(SUMMARY_SECTION)
    if isinstance(value, dict):
        value = value.get("summary")
    return value.strip() if isinstance(value, str) and value.strip() else None


def close_session_summary(client, persona, memory, messages: list[dict], *,
                          identity=None) -> str | None:
    from persona.evolution import mark_last_session_mood

    if len(messages or []) < 4:
        return None
    summary = session_summary(build_prefix(persona, memory, messages, client=client), client)
    if summary is None:
        return None
    identity = identity if identity is not None else persona.identity
    mark_last_session_mood(identity)
    identity.last_session_summary = summary
    identity.save()
    print(f"[EVO] Сводка сессии: {priv(summary)}")
    print(f"[EVO] Настроение (last live): {identity.last_session_mood!r}")
    return summary


def trait_check(prefix: SessionPrefix, client, persona, quirks=(), fed=()):
    from persona import vulnerability_catalog as vc
    from persona.character_context import resolve_honorific
    from prompts.reflection import MERGED_TRAIT_TASK, MULTI_TRIGGER_CHECK_PROMPT

    blocks, keys, allowed = vc.trigger_sections(persona, quirks, fed)
    if not allowed:
        return [], [], [], [], []
    task = MULTI_TRIGGER_CHECK_PROMPT.format(
        honorific=resolve_honorific(persona.character),
        msg_text="(разговор — выше, в этом же сообщении)",
        sections="".join(blocks), keys=",\n".join(keys))
    try:
        response = client.chat(
            messages=prefix.user(MERGED_TRAIT_TASK.format(task=task)),
            system=prefix.system, thinking=SHARED_THINKING, label="Trait trigger check")
    except Exception as e:
        print(f"[refl-merged] проверка черт: запрос не удался ({type(e).__name__}: {e})")
        return None
    parsed = vc._parse_multi_trigger_response(response or "", allowed)
    return (parsed.get("triggered_vulnerabilities", []),
            parsed.get("triggered_strengths", []),
            parsed.get("triggered_quirks", []),
            parsed.get("fed_quirks", []),
            parsed.get("helped_traits", []))


def opinions(client, persona, memory, session_start_count: int = 0) -> dict | None:
    from memory.unified import _parse_llm_json
    from persona.character_context import resolve_honorific
    from persona.evolution import (apply_entity_opinion, apply_loop_opinion,
                                   entity_opinion_targets, loop_opinion_targets)
    from persona.prompt_builder import build_system_prompt
    from persona.prompt_context import ContextSpec
    from prompts.reflection import (MERGED_OPINION_ENTITY, MERGED_OPINION_LOOP,
                                    MERGED_OPINIONS_TASK)

    res = {"entities": 0, "loops": 0}
    items = ([("E", t) for t in entity_opinion_targets(memory, session_start_count)]
             + [("L", loop) for loop in loop_opinion_targets(memory)])
    if not items:
        return res
    honorific = resolve_honorific(persona.character)
    try:
        system = build_system_prompt(persona, spec=ContextSpec.opinion(), memory=memory)
    except Exception as e:
        print(f"[refl-merged] не собрать персона-линзу для мнений: {e}")
        return None

    answered = False
    for start in range(0, len(items), OPINIONS_PER_REQUEST):
        chunk = items[start:start + OPINIONS_PER_REQUEST]
        ents, loops, by_key = [], [], {}
        for kind, obj in chunk:
            if kind == "E":
                n = len(ents) + 1
                by_key[f"E{n}"] = (kind, obj["card"])
                ents.append(MERGED_OPINION_ENTITY.format(
                    n=n, title=obj["card"].title, etype=obj["etype"], facts=obj["facts"],
                    current=obj["current"], impressions=obj["impressions"]))
            else:
                n = len(loops) + 1
                d = obj.details or {}
                desc = (d.get("description") or "").strip()
                by_key[f"L{n}"] = (kind, obj)
                loops.append(MERGED_OPINION_LOOP.format(
                    n=n, kind=d.get("kind", "цель"), title=obj.title,
                    extra=(f" Детали: {desc}." if desc else "")))
        task = MERGED_OPINIONS_TASK.format(honorific=honorific, entities="".join(ents),
                                           loops="".join(loops))
        try:
            response = client.chat(messages=[{"role": "user", "content": task}],
                                   system=system, thinking=True,
                                   label="Мнения и стойки", max_tokens=OPINIONS_MAX_TOKENS)
        except Exception as e:
            print(f"[refl-merged] мнения: запрос не удался ({type(e).__name__}: {e})")
            continue
        data = _parse_llm_json(response or "")
        if not isinstance(data, dict):
            print("[refl-merged] мнения: ответ не разобран как JSON")
            continue
        answered = True
        norm = {str(k).strip().upper(): v for k, v in data.items()}
        for key, (kind, obj) in by_key.items():
            value = norm.get(key)
            if isinstance(value, dict):
                value = value.get("opinion") or value.get("мнение") or ""
            if not isinstance(value, str):
                continue
            try:
                if kind == "E":
                    res["entities"] += int(apply_entity_opinion(obj, value))
                else:
                    res["loops"] += int(apply_loop_opinion(obj, value))
            except Exception as e:
                print(f"[refl-merged] мнение {key} не применено ({type(e).__name__}: {e})")
    return res if answered else None


@dataclass
class DiaryPrefix:
    system: str
    body: str
    sections: tuple
    evolve: bool

    def user(self, tail: str) -> list[dict]:
        return [{"role": "user", "content": f"{self.body}\n\n{tail}"}]


def build_diary_prefix(persona, memory, *, new_reflections=(), fleeting: bool = False,
                       session_note: str = "") -> DiaryPrefix:
    from persona.character_context import resolve_honorific
    from persona.evolution import (_render_reaction_style, axes_prompt, diary_line,
                                   inner_world_prompt, regard_statement, regard_task,
                                   rel_axis_prompt, relationship_axis_statements,
                                   relationship_reflection_texts,
                                   relationship_reflections, trend_reflections,
                                   trends_prompt)
    from persona.prompt_builder import build_system_prompt
    from persona.prompt_context import ContextSpec
    from persona.relationship_axes import RELATIONSHIP_AXES, REL_AXIS_PREFIX
    from prompts.reflection import (MERGED_DESCRIPTION_REF, MERGED_DIARY_ALL_REF,
                                    MERGED_DIARY_COMMON,
                                    MERGED_DIARY_HEADER, MERGED_DIARY_NEW_REF,
                                    MERGED_SECTION_TITLE, MERGED_STYLE_REF,
                                    MERGED_TRENDS_PLACEHOLDER)

    character, identity = persona.character, persona.identity
    system = build_system_prompt(persona, spec=ContextSpec.opinion())

    new_reflections = list(new_reflections or [])
    wide = relationship_reflections(memory, identity)[1]
    fresh_text = relationship_reflection_texts(memory, identity)[0]
    trend_refs = trend_reflections(memory)
    new_ids = {id(r) for r in new_reflections}
    seen: dict[int, object] = {}
    for r in list(wide) + list(trend_refs) + new_reflections:
        seen.setdefault(id(r), r)
    diary = [diary_line(r) + (" [новая]" if id(r) in new_ids else "")
             for r in sorted(seen.values(), key=lambda r: r.created_at or 0.0)]

    sections: list[tuple[str, str]] = []
    background = MERGED_TRENDS_PLACEHOLDER if trend_refs else ""
    if trend_refs:
        sections.append((TRENDS_SECTION, trends_prompt(
            persona, memory, reaction_style=MERGED_STYLE_REF,
            diary_text=MERGED_DIARY_ALL_REF)))

    if new_reflections:
        axes = axes_prompt(character, identity, MERGED_DIARY_NEW_REF, background,
                           reaction_style=MERGED_STYLE_REF)
        if axes:
            sections.append((AXES_SECTION, axes))
        inner = inner_world_prompt(character, identity, MERGED_DIARY_NEW_REF,
                                   MERGED_DESCRIPTION_REF, background)
        if inner:
            sections.append((INNER_SECTION, inner))

    if not fleeting:
        rel_stmts = relationship_axis_statements(persona)
        for axis in RELATIONSHIP_AXES:
            st = rel_stmts.get(f"{REL_AXIS_PREFIX}{axis}")
            if st is not None:
                sections.append((f"{REL_SECTION_PREFIX}{axis}", rel_axis_prompt(
                    character, axis, st, fresh_text, background, session_note,
                    reaction_style=MERGED_STYLE_REF)))
    stmt = regard_statement(identity)
    if stmt is not None:
        sections.append((REGARD_SECTION, regard_task(
            character, stmt, MERGED_DIARY_ALL_REF if diary else "", background)))

    parts = [MERGED_DIARY_HEADER.format(honorific=resolve_honorific(character)),
             MERGED_DIARY_COMMON.format(
                 reaction_style=_render_reaction_style(character),
                 diary="\n".join(diary) or "(записей пока нет)")]
    parts += [MERGED_SECTION_TITLE.format(key=key) + "\n" + text.strip()
              for key, text in sections]
    keys = tuple(k for k, _ in sections)
    return DiaryPrefix(system=system, body="\n\n".join(parts), sections=keys,
                       evolve=AXES_SECTION in keys or INNER_SECTION in keys)


def _trends_tail(trends: dict) -> str:
    from prompts.reflection import MERGED_TRENDS_DONE
    text = (trends.get("v") or "").strip()
    return MERGED_TRENDS_DONE.format(trends=text) if text else ""


def evolve(prefix: DiaryPrefix, client, persona, trends: dict) -> int | None:
    from persona.evolution import (apply_axes_response, apply_inner_world,
                                   finish_evolution, parse_trends)

    own = [k for k in (AXES_SECTION, INNER_SECTION) if k in prefix.sections]
    if not own:
        return None
    need_trends = TRENDS_SECTION in prefix.sections and "v" not in trends
    data = _ask(prefix, client, ([TRENDS_SECTION] if need_trends else []) + own,
                label="Рефлексия: эволюция характера", max_tokens=DIARY_MAX_TOKENS,
                thinking=DIARY_THINKING, before=_trends_tail(trends))
    if data is None:
        return None
    if need_trends:
        trends["v"] = parse_trends(data.get(TRENDS_SECTION))

    character, identity = persona.character, persona.identity
    changes = 0
    try:
        changes += apply_axes_response(character, identity, data.get(AXES_SECTION))
    except Exception as e:
        print(f"[refl-merged] оси характера не применены ({type(e).__name__}: {e})")
    inner = data.get(INNER_SECTION)
    if isinstance(inner, dict):
        try:
            changes += apply_inner_world(identity, inner)
        except Exception as e:
            print(f"[refl-merged] внутренний мир не применён ({type(e).__name__}: {e})")
    finish_evolution(identity, changes)
    return changes


def relationship(prefix: DiaryPrefix, client, persona, trends: dict, *,
                 session_weight: float = 1.0) -> dict | None:
    from persona.evolution import (apply_regard, apply_rel_axis_response, parse_trends,
                                   regard_statement, relationship_axis_statements,
                                   sync_relationship_level)
    from persona.relationship_axes import (RELATIONSHIP_AXES, REL_AXIS_PREFIX,
                                           resolve_progression_speed)

    rel_keys = [k for k in prefix.sections if k.startswith(REL_SECTION_PREFIX)]
    own = rel_keys + ([REGARD_SECTION] if REGARD_SECTION in prefix.sections else [])
    if not own:
        return None
    need_trends = TRENDS_SECTION in prefix.sections and "v" not in trends
    data = _ask(prefix, client, ([TRENDS_SECTION] if need_trends else []) + own,
                label="Рефлексия: отношения", max_tokens=DIARY_MAX_TOKENS,
                thinking=DIARY_THINKING, before=_trends_tail(trends))
    if data is None:
        return None
    if need_trends:
        trends["v"] = parse_trends(data.get(TRENDS_SECTION))

    character, identity = persona.character, persona.identity
    res = {"axes": 0, "regard": False}
    if rel_keys:
        rel_stmts = relationship_axis_statements(persona)
        speed = resolve_progression_speed(character)
        for axis in RELATIONSHIP_AXES:
            key = f"{REL_SECTION_PREFIX}{axis}"
            st = rel_stmts.get(f"{REL_AXIS_PREFIX}{axis}")
            if key not in rel_keys or st is None:
                continue
            try:
                if apply_rel_axis_response(character, axis, st, data.get(key),
                                           session_weight, speed):
                    res["axes"] += 1
            except Exception as e:
                print(f"[refl-merged] ось отношений {axis} не применена "
                      f"({type(e).__name__}: {e})")
        sync_relationship_level(identity, rel_stmts)
    if REGARD_SECTION in own:
        stmt = regard_statement(identity)
        if stmt is not None:
            try:
                res["regard"] = apply_regard(identity, stmt, data.get(REGARD_SECTION))
            except Exception as e:
                print(f"[refl-merged] оценка не применена ({type(e).__name__}: {e})")
    return res
