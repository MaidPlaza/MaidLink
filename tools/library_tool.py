from __future__ import annotations

from tools.registry import TIER_CONTEXTUAL, Tool, ToolContext

LIBRARY_TOOL_NAMES = ("read_library",)


def _size(n: int) -> str:
    return f"{max(1, round(n / 1000))} тыс. символов"


def _contents(guide) -> str:
    return "\n".join(("  • " if h.level == 2 else "      – ") + h.title
                     + (f" ({_size(h.end - h.start)})" if h.level == 2 else "")
                     for h in guide.headings)


def handle_read_library(args: dict, ctx: ToolContext) -> str:
    from services import library
    name, section = args.get("name"), args.get("section")
    try:
        start = max(0, int(args.get("start") or 0))
    except (TypeError, ValueError):
        start = 0
    try:
        if not str(name or "").strip():
            have = library.guides()
            if not have:
                return "Библиотека пока пуста."
            return ("В библиотеке:\n"
                    + "\n".join(f"  {g.name} — «{g.title}», {_size(len(g.text))}. {g.about}"
                                for g in have)
                    + "\nОткрыть — read_library(name=…).")
        guide = library.find(name)
        head = f"Библиотека, «{guide.title}» ({guide.name})"
        if str(section or "").strip():
            h = library.find_section(guide, section)
            text, head = guide.text[h.start:h.end], f"{head}, раздел «{h.title}»"
        elif start or len(guide.text) <= library.READ_CHUNK_CHARS:
            text = guide.text
        else:
            first = next((h.start for h in guide.headings), len(guide.text))
            _, end = library.part(guide.text[:first])
            return (f"{head}. Целиком — {_size(len(guide.text))}, поэтому здесь вступление "
                    f"и оглавление.\n\n{guide.text[:end].rstrip()}\n\nОглавление:\n"
                    f"{_contents(guide)}\n\nРаздел — read_library(name=\"{guide.name}\", "
                    "section=\"заголовок\"); несколько разделов можно запросить сразу, "
                    "отдельными вызовами. Делай по тексту раздела, а не по его названию.")
    except library.LibraryError as e:
        return f"Не нашлось: {e}."
    begin, end = library.part(text, start)
    out = f"{head}.\n\n{text[begin:end].strip() or '(дальше пусто)'}"
    if end < len(text):
        out += (f"\n\n(Символы {begin + 1}–{end} из {len(text)}. Продолжение — тот же "
                f"вызов со start={end}.)")
    return out


READ_LIBRARY_TOOL = Tool(
    name="read_library",
    tier=TIER_CONTEXTUAL,
    capability="библиотека",
    triggers=["библиотек", "справочник", "инструкци", "аддон"],
    schema={
        "name": "read_library",
        "description": ("Библиотека приложения: инструкции для тебя к делам, которые по "
                        "памяти правильно не сделать. Просят свой виджет, игру или аддон — "
                        "открой сначала инструкцию addons, потом пиши файлы в комнату. Без "
                        "name — список инструкций, с name — сама инструкция (длинная — "
                        "оглавлением), с section — её раздел."),
        "parameters": {"type": "object",
                       "properties": {
                           "name": {"type": "string",
                                    "description": "имя инструкции из списка"},
                           "section": {"type": "string",
                                       "description": "заголовок раздела из оглавления"},
                           "start": {"type": "integer",
                                     "description": ("с какого символа продолжить (из "
                                                     "подсказки в конце прошлой части)")}},
                       "required": []},
    },
    handler=handle_read_library,
    summary="read_library(name?, section?) — инструкции приложения: как сделать аддон, виджет и другое",
    help=("read_library(name, section, start) — библиотека приложения, только чтение.\n\n"
          "  без аргументов — какие инструкции есть и о чём каждая\n"
          "  name           — короткая инструкция целиком, у длинной — вступление и "
          "оглавление\n"
          "  section        — раздел с этим заголовком, вместе с подразделами\n"
          "  start          — продолжение длинного раздела\n\n"
          "Библиотека — это не комната: в ней лежат инструкции приложения, одни для всех "
          "персонажей, изменить их нельзя. Файлы, которые делаешь ты, — в комнату "
          "(write_file)."),
)


def _counter_schema() -> dict:
    from tools.widget_tools import UPDATE_COUNTER_TOOL
    schema = UPDATE_COUNTER_TOOL.schema
    return {**schema, "description": schema["description"] + (
        " Только число и ±1: ввести сумму, задать цель, увидеть остаток в нём нельзя. "
        "Просят такое — это свой виджет, его пишут по инструкции (read_library).")}


LIBRARY_SCHEMAS = {"update_counter": _counter_schema()}
