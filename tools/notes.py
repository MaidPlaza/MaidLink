from __future__ import annotations

import re
import time

from services import line_merge
from services.log_privacy import priv
from tools.registry import TIER_CONTEXTUAL, Tool, ToolContext

MAX_NOTE_CHARS = 4000
MAX_NOTES = 30

SHARED_TEXT_MAX = MAX_NOTE_CHARS + 2000
SHARED_TITLE = "Общая заметка"
SHARED_TITLE_MAX = 80
MAX_SHARED_CLOSED = 5


class NoteError(ValueError):
    pass


def _find_note(mem, title: str):
    tl = (title or "").strip().lower()
    if not tl:
        return None
    for r in getattr(mem, "records", []):
        if r.type == "заметка" and r.title.strip().lower() == tl:
            return r
    return None


def _notes(mem) -> list:
    return [r for r in getattr(mem, "records", []) if r.type == "заметка"]


def is_shared(rec) -> bool:
    return bool((rec.details or {}).get("_shared"))


def is_unseen(rec) -> bool:
    return is_shared(rec) and bool(rec.details.get("_unseen"))


def note_rev(rec) -> int:
    value = (rec.details or {}).get("_rev")
    return value if isinstance(value, int) and not isinstance(value, bool) else 0


def mark_seen(rec) -> None:
    if rec.type == "заметка" and isinstance(rec.details, dict):
        rec.details.pop("_unseen", None)


def _set_text(rec, text: str) -> None:
    rec.details["text"] = text
    rec.details["updated_at"] = time.time()
    if is_shared(rec):
        rec.details["_rev"] = note_rev(rec) + 1


def note_name(rec) -> str:
    return f"«{rec.title}»" + (" (общая)" if is_shared(rec) else "")


def _clean_text(text) -> str:
    out = str(text or "").replace("\r\n", "\n").replace("\r", "\n")
    return re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]", "", out)


def clean_title(title) -> str:
    text = re.sub(r"[\x00-\x1f\x7f]", " ", str(title or ""))
    text = re.sub(r"\s+", " ", text).strip().strip("«»\"' ")
    return text[:SHARED_TITLE_MAX].rstrip()


def find_shared(mem, record_id):
    rec = next((r for r in _notes(mem) if r.record_id == str(record_id or "")), None)
    if rec is None:
        raise NoteError("этой заметки уже нет")
    if not is_shared(rec):
        raise NoteError("это личная заметка персонажа: её правит только он")
    return rec


def user_new(mem):
    if len(_notes(mem)) >= MAX_NOTES:
        raise NoteError(f"заметок уже {MAX_NOTES} — больше не поместится; "
                        "попросите персонажа удалить ненужную")
    title, n = SHARED_TITLE, 1
    while _find_note(mem, title) is not None:
        n += 1
        title = f"{SHARED_TITLE} {n}"
    return mem.add_record(
        type="заметка", title=title,
        details={"text": "", "updated_at": time.time(), "_shared": True, "_rev": 0},
        importance=0.6, embed_text=title)


def user_edit(mem, record_id, text, base) -> bool:
    rec = find_shared(mem, record_id)
    new = _clean_text(text)
    if len(new) > SHARED_TEXT_MAX:
        raise NoteError(f"не поместится: в заметке не больше {MAX_NOTE_CHARS} знаков")
    current = str(rec.details.get("text") or "")
    new = line_merge.merge(_clean_text(base), new, current)
    if new == current:
        return False
    _set_text(rec, new)
    rec.details["_unseen"] = True
    return True


def user_rename(mem, record_id, title) -> None:
    rec = find_shared(mem, record_id)
    new = clean_title(title)
    if not new:
        raise NoteError("у заметки должно быть название: по нему её находит персонаж")
    other = _find_note(mem, new)
    if other is not None and other is not rec:
        raise NoteError(f"заметка «{other.title}» уже есть — назовите иначе")
    rec.title = new


_EMPTY_LINE = re.compile(r"\s*(?:>\s*)*(?:[-*+]|\d{1,9}[.)]|#{1,6})?\s*(?:\[[ xXхХ]\])?\s*|[\s|:\-]*")


def _is_blank(text) -> bool:
    return all(_EMPTY_LINE.fullmatch(line) for line in str(text or "").split("\n"))


def user_closed(mem, record_id) -> bool:
    rec = next((r for r in _notes(mem) if r.record_id == str(record_id or "")), None)
    if rec is None or not is_shared(rec) or not _is_blank(rec.details.get("text")):
        return False
    mem.records.remove(rec)
    return True


def closed_shared(mem, on_field) -> list:
    out = [r for r in _notes(mem) if is_shared(r) and r.record_id not in on_field]
    out.sort(key=lambda r: float(r.details.get("updated_at") or r.created_at or 0), reverse=True)
    return out[:MAX_SHARED_CLOSED]


def _existing(mem) -> str:
    return ", ".join(f"«{r.title}»" for r in _notes(mem)[:10]) or "(нет)"


def _field_refresh(ctx: ToolContext, rec) -> str:
    from services import base_widgets as bw
    from tools.widget_tools import _character_id
    cid = _character_id(ctx)
    if not cid or rec.record_id not in bw.note_ids(cid):
        return ""
    actions = getattr(ctx, "pending_actions", None)
    if actions is not None:
        actions.append({"kind": "base_widgets", "open": bw.note_widget_id(rec.record_id)})
    return " Заметка стоит на поле виджетов — там уже новый текст."


def _field_drop(ctx: ToolContext, rec) -> bool:
    from services import base_widgets as bw
    from tools.widget_tools import _character_id
    cid = _character_id(ctx)
    if not cid or not bw.note_close(cid, rec.record_id):
        return False
    actions = getattr(ctx, "pending_actions", None)
    if actions is not None:
        actions.append({"kind": "base_widgets"})
    return True


def _put_on_field(ctx: ToolContext, rec) -> tuple[str, bool]:
    from services import base_widgets as bw
    from tools.widget_tools import _character_id
    cid = _character_id(ctx)
    if not cid:
        return "поле виджетов сейчас недоступно", False
    try:
        fresh = bw.note_show(cid, rec.record_id,
                             alive={r.record_id for r in _notes(ctx.memory)})
    except bw.WidgetError as e:
        return str(e), False
    actions = getattr(ctx, "pending_actions", None)
    if actions is not None:
        actions.append({"kind": "base_widgets", "open": bw.note_widget_id(rec.record_id)})
    return "", fresh


def _share(ctx: ToolContext, rec) -> str:
    from tools.widget_tools import _character_id, _seen_text
    rec.details["_shared"] = True
    failed, _fresh = _put_on_field(ctx, rec)
    if failed:
        return f" Заметка общая, но на поле виджетов не встала: {failed}."
    return (" Это общая заметка: она стоит на поле виджетов, и ⟪Господин⟫ может "
            "править её ⟪сам⟫ — ставить отметки, дописывать."
            + _seen_text(_character_id(ctx), "её"))


def handle_write_note(args: dict, ctx: ToolContext) -> str:
    from tools.widget_tools import _flag
    mem = ctx.memory
    if mem is None:
        return "Память недоступна."
    title = str(args.get("title") or "").strip().strip("«»\"'")
    text = str(args.get("text") or "").rstrip()
    if not title or not text:
        return "Нужны и title (короткое название), и text (содержимое заметки)."
    if len(text) > MAX_NOTE_CHARS:
        return (f"Слишком длинно ({len(text)} символов, максимум {MAX_NOTE_CHARS}) — "
                f"сократи или разбей на две заметки.")
    share = _flag(args.get("shared"))
    rec = _find_note(mem, title)
    if rec is None:
        if len(_notes(mem)) >= MAX_NOTES:
            return (f"Заметок уже {MAX_NOTES} — предел. Удали ненужную "
                    f"(delete_note) или веди учёт в существующей.")
        rec = mem.add_record(
            type="заметка", title=title,
            details={"text": text, "updated_at": time.time()},
            importance=0.6, embed_text=f"{title}\n{text}")
        if ctx.debug:
            print(f"[notes] created «{priv(title)}» ({len(text)} chars)")
        return f"Заметка «{title}» создана." + (_share(ctx, rec) if share else "")
    if is_unseen(rec):
        mark_seen(rec)
        now = str(rec.details.get("text") or "").strip() or "(пусто)"
        return (f"Заметка «{rec.title}» НЕ переписана: она общая, и собеседник изменил "
                f"её после тебя. Сейчас в ней:\n{now}\n\n"
                "Если переписать всё ещё нужно — вызови write_note снова, сохранив "
                "его правки. Добавить строку — append_note.")
    _set_text(rec, text)
    rec.last_accessed = time.time()
    if ctx.debug:
        print(f"[notes] rewritten «{priv(rec.title)}» ({len(text)} chars)")
    return (f"Заметка «{rec.title}» переписана."
            + (_share(ctx, rec) if share else _field_refresh(ctx, rec)))


def handle_append_note(args: dict, ctx: ToolContext) -> str:
    mem = ctx.memory
    if mem is None:
        return "Память недоступна."
    title = str(args.get("title") or "").strip().strip("«»\"'")
    text = str(args.get("text") or "").strip()
    if not title or not text:
        return "Нужны и title (какой заметке), и text (что дописать)."
    rec = _find_note(mem, title)
    if rec is None:
        return handle_write_note({"title": title, "text": text}, ctx)
    cur = str(rec.details.get("text") or "")
    new = (cur + "\n" + text).strip()
    if len(new) > MAX_NOTE_CHARS:
        return (f"Заметка «{rec.title}» переполнится ({len(new)} символов, "
                f"максимум {MAX_NOTE_CHARS}). Сверни старое (write_note с "
                f"кратким итогом) и дописывай дальше.")
    _set_text(rec, new)
    rec.last_accessed = time.time()
    if ctx.debug:
        print(f"[notes] append → «{priv(rec.title)}»: {priv(text, 60)}")
    return f"Дописано в «{rec.title}»." + _field_refresh(ctx, rec)


def handle_delete_note(args: dict, ctx: ToolContext) -> str:
    mem = ctx.memory
    if mem is None:
        return "Память недоступна."
    title = str(args.get("title") or "").strip().strip("«»\"'")
    rec = _find_note(mem, title)
    if rec is None:
        return f"Заметки «{title}» нет. Есть: {_existing(mem)}."
    mem.records.remove(rec)
    gone = _field_drop(ctx, rec)
    if ctx.debug:
        print(f"[notes] deleted «{priv(rec.title)}»")
    return (f"Заметка «{rec.title}» удалена."
            + (" С поля виджетов она тоже убрана." if gone else ""))


def handle_list_notes(args: dict, ctx: ToolContext) -> str:
    mem = ctx.memory
    if mem is None:
        return "Память недоступна."
    notes = _notes(mem)
    if not notes:
        return ("Заметок пока нет. Заведи первую: write_note(title, text) — "
                "например, для учёта, списка или черновика.")
    notes.sort(key=lambda r: float(r.details.get("updated_at") or r.created_at),
               reverse=True)
    lines = [f"Твои заметки ({len(notes)}):"]
    for r in notes:
        first = (str(r.details.get("text") or "").strip().splitlines() or [""])[0]
        lines.append(f"  - {note_name(r)} — {first[:80]}")
    lines.append("\nПолный текст: get_details(title=\"…\"); дописать: append_note; "
                 "показать на поле виджетов: show_note.")
    return "\n".join(lines)


def handle_show_note(args: dict, ctx: ToolContext) -> str:
    from services import base_widgets as bw
    from tools.widget_tools import _character_id, _flag, _seen_text
    mem = ctx.memory
    if mem is None:
        return "Память недоступна."
    title = str(args.get("title") or "").strip().strip("«»\"'")
    if not title:
        return ("Назови заметку: show_note(title=\"…\"). Какие у тебя есть — "
                f"{_existing(mem)}.")
    rec = _find_note(mem, title)
    if rec is None:
        return (f"Заметки «{title}» нет. Есть: {_existing(mem)}. Новую сначала "
                "заведи (write_note), потом показывай.")
    cid = _character_id(ctx)
    if not cid:
        return "Поле виджетов сейчас недоступно."
    if _flag(args.get("hide")):
        if not bw.note_close(cid, rec.record_id):
            return f"Заметки «{rec.title}» на поле виджетов и не было."
        ctx.pending_actions.append({"kind": "base_widgets"})
        if ctx.debug:
            print(f"[notes] hidden «{priv(rec.title)}»")
        return (f"Заметка «{rec.title}» убрана с поля виджетов. Сама она осталась "
                "у тебя.")
    failed, fresh = _put_on_field(ctx, rec)
    if failed:
        return f"Не получилось: {failed}."
    if _flag(args.get("shared")):
        rec.details["_shared"] = True
    if ctx.debug:
        print(f"[notes] shown «{priv(rec.title)}»" + (" (shared)" if is_shared(rec) else ""))
    head = (f"Заметка «{rec.title}» стоит на поле виджетов." if fresh
            else f"Заметка «{rec.title}» уже стоит на поле виджетов.")
    if is_shared(rec):
        return (head + _seen_text(cid, "её")
                + " Она общая: ⟪Господин⟫ может править её ⟪сам⟫ — ставить отметки, "
                  "дописывать. О ⟪его⟫ правках скажет заметка о поле виджетов.")
    return (head + _seen_text(cid, "её")
            + " Там она только для чтения: твои правки появляются сразу, "
              "⟪сам⟫ ⟪Господин⟫ её не меняет.")


NOTES_WHEN_TO_USE = """Когда пользоваться заметками (это твоя свободная тетрадь — правил минимум;
используй, когда другие инструменты не подходят):
  - УЧЁТ/СЧЁТЧИК: «считай дни, когда я встаю раньше 9» → заведи заметку и
    ДОПИСЫВАЙ строку-отметку (append_note) каждый раз, когда это случилось;
    попросят итог — открой (get_details) и посчитай строки.
  - СПИСОК: покупки, «фильмы посмотреть», идеи подарка — по пункту на строку;
    вычеркнуть = переписать без пункта (write_note).
  - «ЗАПИШИ ЭТО»: пользователь просит сохранить мысль/рецепт/ссылку — запиши
    своими словами, точно передав суть.
  - ЧЕРНОВИК/НАБЛЮДЕНИЯ: всё, что хочешь накапливать между сессиями.
Пиши заметку в разметке Markdown: пункт списка и строка учёта — «- текст»,
дело с отметкой — «- [ ] текст» (сделанное — «- [x] текст»), раздел —
«## Название», важное — **так**, сводка по столбцам — таблица. Строку «# …»
в начале не ставь: название у заметки своё.
ПОКАЗАТЬ заметку: show_note(title) ставит её мини-окном на поле виджетов рядом
с чатом. ⟪Господин⟫ видит её оформленной и читает, но не правит; твои правки
появляются там сразу. Убрать с поля — show_note(title, hide=true).
ОБЩАЯ заметка — та, которую правите вы оба: список покупок, план, таблица, дела с
отметками. Заводи её так: write_note(title, text, shared=true) — она сразу встаёт
на поле виджетов, и ⟪Господин⟫ ⟪сам⟫ ставит в ней отметки и дописывает. Сделать
общей готовую заметку — show_note(title, shared=true). Личное общим не делай.
Перед тем как говорить о том, что в общей заметке, или переписать её, открой
нынешний текст (get_details): ⟪Господин⟫ мог её изменить. Строку в неё добавляй
через append_note. Удаляй общую заметку только по просьбе.
Заголовки своих заметок ты всегда видишь в <твои_заметки>. НЕ заводи заметку
под то, для чего есть спец-инструмент: время-напоминания — set_reminder,
планы с датой — plan_event, факты о людях — сами лягут в память."""


WRITE_NOTE_TOOL = Tool(
    name="write_note",
    tier=TIER_CONTEXTUAL,
    capability="заметки",
    triggers=["запиши", "заметк", "запомни списком", "веди учёт", "отмечай",
              "общий список", "общую заметк"],
    schema={
        "name": "write_note",
        "description": ("Создать или ПОЛНОСТЬЮ переписать свою заметку (учёт, "
                        "список, черновик, «запиши это»). Текст — в разметке "
                        "Markdown: «- пункт», «- [ ] дело», «## Раздел», **важное**. "
                        "Дописать строку к существующей — append_note; показать "
                        "заметку ⟪Господину|Госпоже⟫ — show_note. Список, который "
                        "ведёте вдвоём, — shared=true: ⟪Господин⟫ сможет править "
                        "его ⟪сам⟫."),
        "parameters": {
            "type": "object",
            "properties": {
                "title": {"type": "string",
                          "description": "короткое устойчивое название («Ранние подъёмы», «Покупки»)"},
                "text": {"type": "string",
                         "description": "полное содержимое заметки в разметке Markdown"},
                "shared": {"type": "boolean",
                           "description": ("true — общая заметка: встаёт на поле виджетов, "
                                           "⟪Господин⟫ правит её вместе с тобой")},
            },
            "required": ["title", "text"],
        },
    },
    handler=handle_write_note,
    summary=("write_note(title, text, shared?) — создать/переписать свою заметку (текст в "
             "Markdown); shared=true — общая, её правит и собеседник"),
    help="write_note(title, text, shared?) — создать или переписать заметку целиком; "
         "shared=true — общая заметка.\n\n"
         + NOTES_WHEN_TO_USE,
)


APPEND_NOTE_TOOL = Tool(
    name="append_note",
    tier=TIER_CONTEXTUAL,
    capability="заметки",
    triggers=["запиши", "заметк", "добавь в список", "отметь", "плюс один"],
    schema={
        "name": "append_note",
        "description": ("Дописать строку в свою заметку (не переписывая её): "
                        "отметка учёта, новый пункт списка — в той же разметке "
                        "Markdown («- пункт»). Нет такой заметки — создастся."),
        "parameters": {
            "type": "object",
            "properties": {
                "title": {"type": "string", "description": "название заметки"},
                "text": {"type": "string",
                         "description": ("что дописать (обычно одна строка: "
                                         "«- дата — факт» / «- пункт»)")},
            },
            "required": ["title", "text"],
        },
    },
    handler=handle_append_note,
    summary="append_note(title, text) — дописать строку в заметку (учёт/список)",
    help="append_note(title, text) — дописать строку в конец заметки.\n\n"
         + NOTES_WHEN_TO_USE,
)


DELETE_NOTE_TOOL = Tool(
    name="delete_note",
    tier=TIER_CONTEXTUAL,
    capability="заметки",
    triggers=["удали заметк", "убери заметк", "выброси заметк"],
    schema={
        "name": "delete_note",
        "description": ("Удалить свою заметку по названию (по просьбе или когда изжила "
                        "себя). Общую заметку — только по просьбе."),
        "parameters": {
            "type": "object",
            "properties": {
                "title": {"type": "string", "description": "название заметки"},
            },
            "required": ["title"],
        },
    },
    handler=handle_delete_note,
    summary="delete_note(title) — удалить заметку",
    help="delete_note(title) — удалить заметку навсегда (не восстановить).",
)


LIST_NOTES_TOOL = Tool(
    name="list_notes",
    tier=TIER_CONTEXTUAL,
    capability="заметки",
    triggers=["заметк", "список", "что я просил записать"],
    schema={
        "name": "list_notes",
        "description": "Показать все свои заметки (название + первая строка).",
        "parameters": {"type": "object", "properties": {}},
    },
    handler=handle_list_notes,
    summary="list_notes() — список своих заметок",
    help="list_notes() — все заметки: название + первая строка. Полный текст "
         "конкретной — get_details(title).",
)


SHOW_NOTE_TOOL = Tool(
    name="show_note",
    tier=TIER_CONTEXTUAL,
    capability="заметки",
    triggers=["покажи заметк", "выведи заметк", "открой заметк", "покажи список",
              "покажи запис", "убери заметк"],
    schema={
        "name": "show_note",
        "description": (
            "Показать ⟪Господину|Госпоже⟫ свою заметку: она встаёт мини-окном на "
            "поле виджетов рядом с чатом, разметка Markdown в ней оформляется. "
            "⟪Господин⟫ заметку читает, но не правит; твои правки (write_note, "
            "append_note) видны там сразу. С shared=true заметка становится общей: "
            "⟪Господин⟫ правит её ⟪сам⟫ прямо там."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "title": {"type": "string",
                          "description": "название заметки — как в <твои_заметки>"},
                "hide": {"type": "boolean",
                         "description": "true — убрать заметку с поля (сама она остаётся)"},
                "shared": {"type": "boolean",
                           "description": "true — сделать заметку общей: ⟪Господин⟫ сможет её править"},
            },
            "required": ["title"],
        },
    },
    handler=handle_show_note,
    summary="show_note(title) — показать свою заметку на поле виджетов",
    help=(
        "show_note(title, hide?, shared?) — показать свою заметку на поле виджетов.\n\n"
        "  title  — название заметки (какие есть — в <твои_заметки>)\n"
        "  hide   — true: убрать заметку с поля; сама заметка остаётся\n"
        "  shared — true: сделать заметку общей, чтобы ⟪Господин⟫ правил её ⟪сам⟫\n\n"
        "Заметка стоит на поле, пока её не закроют: ты (hide=true) или "
        "⟪Господин⟫ крестиком. Личная заметка там только для чтения — ⟪он⟫ видит "
        "текст целиком и каждую твою правку, но ⟪сам⟫ его не меняет. Показывай то, "
        "что писалось для ⟪него⟫: список, план, учёт. Какие заметки уже на поле — "
        "в заметке о поле виджетов.\n\n"
        + NOTES_WHEN_TO_USE
    ),
)
