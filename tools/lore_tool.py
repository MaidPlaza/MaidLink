from __future__ import annotations

import re

from tools.registry import ToolContext

MAX_ENTRIES_PER_CALL = 6
_TOPIC_SPLIT_RX = re.compile(r"[;,\n]+")


def _split_topics(raw) -> list[str]:
    if isinstance(raw, (list, tuple)):
        parts = [str(x) for x in raw]
    else:
        parts = _TOPIC_SPLIT_RX.split(str(raw or ""))
    return [p.strip() for p in parts if p and p.strip()]


def handle_get_lore(args: dict, ctx: ToolContext) -> str:
    raw = args.get("topic") or args.get("topics") or ""
    topics = _split_topics(raw)
    if not topics:
        return ("Укажи topic — тему из твоего лор-индекса (например тему из "
                "строки «канон по темам: …» в твоём промпте).")
    sess = getattr(getattr(ctx, "memory", None), "_session_state_ref", None)
    if sess is None:
        return "Лор недоступен (нет активной сессии)."
    from persona.lore import find_by_topic
    whole = raw.strip() if isinstance(raw, str) else ""
    entries = find_by_topic(sess, whole) if whole and len(topics) > 1 else []
    missing: list[str] = []
    if not entries:
        seen: set[str] = set()
        for topic in topics:
            found = [e for e in find_by_topic(sess, topic) if e.id not in seen]
            if not found:
                missing.append(topic)
            for e in found:
                seen.add(e.id)
                entries.append(e)
        entries = entries[:MAX_ENTRIES_PER_CALL]
    if not entries:
        asked = topics[0] if len(topics) == 1 else ", ".join(topics)
        return (f"По теме {asked!r} канона нет. Не выдумывай факты вместо "
                f"него: скажи честно, что точно не знаешь/не помнишь.")
    parts = [f"[{e.topic}]\n{e.text}" for e in entries]
    out = ("Твой канон по запрошенной теме (перескажи своими словами, в "
           "своём тоне; не противоречь):\n\n" + "\n\n".join(parts))
    if missing:
        out += (f"\n\nПо теме {', '.join(missing)!r} канона нет — не выдумывай "
                f"факты вместо него.")
    return out


GET_LORE_SCHEMA = {
    "name": "get_lore",
    "description": (
        "Достать твой личный канон (лор), канон мира (Бюро, Устав) или "
        "справку приложения по теме. Темы перечислены в твоём промпте "
        "(«канон по темам», «канон мира по темам», «справка»). "
        "Зови, когда просят рассказать подробнее о тебе/о приложении, а "
        "нужных фактов в контексте нет. Нужно несколько тем — перечисли их "
        "в одном вызове через точку с запятой."
    ),
    "parameters": {
        "type": "object",
        "properties": {
            "topic": {"type": "string",
                      "description": "тема из индекса (или её часть); "
                                     "несколько тем — через точку с запятой"},
        },
        "required": ["topic"],
    },
}
