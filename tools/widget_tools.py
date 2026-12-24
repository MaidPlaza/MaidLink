from __future__ import annotations

from tools.registry import TIER_CONTEXTUAL, Tool, ToolContext

ROOM_WIDGET_TOOL_NAMES = ("show_room_image",)


def _character_id(ctx: ToolContext) -> str:
    state = getattr(ctx.memory, "_session_state_ref", None) if ctx.memory is not None else None
    return str((state or {}).get("character_id") or "")


def _seen_text(character_id: str, what: str) -> str:
    from services import widget_field
    field = widget_field.state_for(character_id)
    if field is None:
        return ""
    if field["expanded"]:
        return f" ⟪Господин⟫ видит {what} на поле виджетов."
    return (f" Поле виджетов у ⟪Господина|Госпожи⟫ сейчас свёрнуто: {what} ⟪он⟫ "
            "увидит, когда развернёт поле.")


def _number(value) -> int | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value
    if isinstance(value, float):
        return int(value) if value == int(value) else None
    if isinstance(value, str):
        text = value.strip().replace("−", "-").replace(" ", "")
        if text.startswith("+"):
            text = text[1:]
        try:
            return int(text)
        except ValueError:
            return None
    return None


def _flag(value) -> bool:
    if isinstance(value, str):
        return value.strip().lower() in ("true", "1", "yes", "да")
    return bool(value)


def _given(args: dict, key: str) -> bool:
    return args.get(key) is not None and str(args.get(key)).strip() != ""


def handle_update_counter(args: dict, ctx: ToolContext) -> str:
    from services import base_widgets as bw
    cid = _character_id(ctx)
    if not cid:
        return "Поле виджетов сейчас недоступно."
    title = bw.clean_title(args.get("title"))
    if not title:
        return ("Назови счётчик: update_counter(title=\"потраченные билеты\", add=1). "
                "Какие счётчики уже стоят — в заметке о поле виджетов.")
    has_add, has_set = _given(args, "add"), _given(args, "set")
    if has_add and has_set:
        return "Укажи что-то одно: add (прибавить) или set (задать значение)."
    add = _number(args.get("add")) if has_add else None
    new = _number(args.get("set")) if has_set else None
    if (has_add and add is None) or (has_set and new is None):
        return "add и set — целые числа: add=1, add=-2, set=10."

    try:
        where, counter = bw.counter_find(cid, title)
        if counter is None:
            start = new if has_set else (add or 0)
            counter = bw.counter_add(cid, title, start)
            text = (f"Счётчик «{counter['title']}» заведён на поле виджетов, "
                    f"значение {counter['value']}.")
        else:
            back = where == "closed"
            if back:
                counter = bw.counter_restore(cid, counter["id"])
            before = counter["value"]
            if has_set:
                counter = bw.counter_set(cid, counter["id"], new)
            elif has_add:
                counter = bw.counter_step(cid, counter["id"], add)
            name = f"Счётчик «{counter['title']}»"
            if back:
                name += " возвращён на поле:"
            else:
                name += ":"
            if counter["value"] != before:
                text = f"{name} было {before}, стало {counter['value']}."
            else:
                text = f"{name} значение {counter['value']}."
                if has_add and add:
                    text += " Дальше значение не идёт — это предел счётчика."
    except bw.WidgetError as e:
        return f"Не получилось: {e}."

    wid = bw.widget_id(bw.COUNTER, counter["id"])
    ctx.pending_actions.append({"kind": "base_widgets", "open": wid})
    if ctx.debug:
        print(f"[widgets] {wid} = {counter['value']}")
    return text + _seen_text(cid, "счётчик")


UPDATE_COUNTER_TOOL = Tool(
    name="update_counter",
    tier=TIER_CONTEXTUAL,
    capability="поле_виджетов",
    triggers=["счётчик", "счетчик", "посчитай", "прибавь", "убавь", "веди счёт"],
    schema={
        "name": "update_counter",
        "description": (
            "Счётчик на поле виджетов — мини-окно рядом с чатом со значением и "
            "кнопками +1 и −1 для ⟪Господина|Госпожи⟫. Завести счётчик, прибавить, "
            "убавить или задать значение. Счётчика с таким заголовком нет — "
            "заведётся новый."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "title": {"type": "string",
                          "description": ("заголовок счётчика — что он считает "
                                          "(«потраченные билеты»); у уже стоящего — "
                                          "как в заметке о поле виджетов")},
                "add": {"type": "integer",
                        "description": "прибавить столько (отрицательное — убавить)"},
                "set": {"type": "integer",
                        "description": "задать значение целиком — вместо add"},
            },
            "required": ["title"],
        },
    },
    handler=handle_update_counter,
    summary=("update_counter(title, add | set) — счётчик на поле виджетов: "
             "завести, прибавить, убавить, задать значение"),
    help=(
        "update_counter(title, add | set) — счётчик на поле виджетов.\n\n"
        "  title — что считает счётчик; по заголовку он и находится\n"
        "  add   — прибавить (add=1) или убавить (add=-1)\n"
        "  set   — задать значение целиком (set=0 — обнулить)\n\n"
        "Счётчика с таким заголовком нет — заводится новый (без add и set — с "
        "нуля). ⟪Господин⟫ меняет значение ⟪сам⟫ кнопками в виджете, так что "
        "текущее значение бери из заметки о поле виджетов, а не из памяти "
        "разговора. Закрытый крестиком счётчик этим же вызовом возвращается на "
        "поле с прежним значением."
    ),
)


def handle_show_room_image(args: dict, ctx: ToolContext) -> str:
    from services import base_widgets as bw
    cid = _character_id(ctx)
    if not cid:
        return "Поле виджетов сейчас недоступно."
    path = str(args.get("path") or "").strip()
    if not path:
        return ("Укажи путь к картинке в комнате: show_room_image(path=\"схема.png\"). "
                "Что лежит в комнате — list_files.")
    if _flag(args.get("hide")):
        gone = bw.image_hide(cid, path)
        if gone is None:
            return (f"Картинки «{path}» на поле виджетов нет. Какие там стоят — в "
                    "заметке о поле виджетов.")
        ctx.pending_actions.append({"kind": "base_widgets"})
        if ctx.debug:
            print(f"[widgets] image:{gone['id']} убрана")
        return (f"Картинка «{gone['path']}» убрана с поля виджетов. Файл остался в "
                "комнате.")
    try:
        image = bw.image_show(cid, path)
    except bw.WidgetError as e:
        return f"Не получилось: {e}."
    wid = bw.widget_id(bw.IMAGE, image["id"])
    ctx.pending_actions.append({"kind": "base_widgets", "open": wid})
    if ctx.debug:
        print(f"[widgets] {wid} ← {image['path']}")
    return (f"Картинка «{image['path']}» стоит на поле виджетов."
            + _seen_text(cid, "её")
            + " Это окно — только эта картинка: выбрать в нём другую ⟪Господин⟫ "
              "⟪сам⟫ не может, другую показываешь ты.")


SHOW_ROOM_IMAGE_TOOL = Tool(
    name="show_room_image",
    tier=TIER_CONTEXTUAL,
    capability="комната",
    triggers=["покажи картинку", "покажи файл", "покажи схему", "покажи рисунок",
              "другую картинку", "убери картинку"],
    schema={
        "name": "show_room_image",
        "description": (
            "Показать ⟪Господину|Госпоже⟫ картинку из твоей комнаты: она встаёт "
            "мини-окном на поле виджетов рядом с чатом и остаётся там, пока её не "
            "закроют. Поставить картинку на поле можешь только ты: ⟪сам⟫ "
            "⟪Господин⟫ файл не выбирает. Одно окно — одна картинка; просят "
            "другую — покажи другую, она встанет рядом своим окном. Годятся png, "
            "jpg, webp, gif, bmp и рисунки svg."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "path": {"type": "string",
                         "description": "путь к картинке внутри комнаты («схемы/план.svg»)"},
                "hide": {"type": "boolean",
                         "description": ("true — убрать эту картинку с поля "
                                         "(файл остаётся в комнате)")},
            },
            "required": ["path"],
        },
    },
    handler=handle_show_room_image,
    summary=("show_room_image(path, hide?) — поставить картинку из комнаты на поле "
             "виджетов или убрать её оттуда"),
    help=(
        "show_room_image(path, hide?) — показать картинку из комнаты на поле "
        "виджетов.\n\n"
        "  path — путь к файлу внутри комнаты (что есть — list_files)\n"
        "  hide — true: убрать эту картинку с поля\n\n"
        "Картинку на поле ставишь только ты: у ⟪Господина|Госпожи⟫ выбора файла "
        "нет, ⟪он⟫ может лишь закрыть окно крестиком. Одно окно — одна картинка: "
        "другая встаёт рядом своим окном, прежняя остаётся, пока её не закроют "
        "или не уберёшь ты (hide=true). В чат картинка не уходит. Свой рисунок "
        ".svg сначала запиши в комнату (write_file), потом покажи. Какие "
        "картинки уже на поле — в заметке о поле виджетов."
    ),
)


WIDGET_TOOLS = (UPDATE_COUNTER_TOOL, SHOW_ROOM_IMAGE_TOOL)
