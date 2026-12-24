from __future__ import annotations

import json

from services.widget_field import WIDGET_ID
from tools.registry import TIER_CONTEXTUAL, Tool, ToolContext
from tools.widget_tools import _character_id, _given, _number

MAX_MOVES = 24
VIDEO_ID = "video:player"


def _find(known, name) -> tuple[str, str]:
    text = str(name or "").strip()
    if not text:
        return "", "не сказано, какой виджет"
    m = WIDGET_ID.match(text.lower())
    if m and m.group() in known:
        return m.group(), ""
    return "", f"виджета с именем «{text[:60]}» на поле нет"


def _moves(args: dict) -> list:
    raw = args.get("moves")
    if isinstance(raw, str) and raw.strip():
        try:
            raw = json.loads(raw)
        except ValueError:
            return [raw]
    if isinstance(raw, dict):
        return [raw]
    if isinstance(raw, list):
        return raw
    return [args] if any(_given(args, k) for k in ("widget", "x", "y", "width")) else []


def _read(move, known: set[str], fixed: set[str]) -> tuple[dict | None, str]:
    if not isinstance(move, dict):
        return None, "перестановка — это widget и x, y или width"
    wid, why = _find(known, move.get("widget"))
    if not wid:
        return None, why
    out: dict = {"id": wid}
    for key, name in (("x", "x"), ("y", "y"), ("width", "w")):
        if not _given(move, key):
            continue
        value = _number(move.get(key))
        if value is None:
            return None, f"{wid}: {key} — целое число клеток"
        out[name] = max(1 if name == "w" else 0, min(1000, value))
    note = ""
    if "w" in out and wid in fixed:
        del out["w"]
        note = f"{wid}: размер у него не меняется"
    if len(out) == 1:
        return None, note or f"{wid}: не сказано, куда поставить (x, y) или какой сделать ширину (width)"
    return out, note


def _outcome(move: dict, before, after) -> str:
    wid = move["id"]
    if after is None:
        return f"{wid}: пока переставлялся, с поля пропал"
    a = after.rect
    parts = []
    if before is None or not before.placed or (before.rect.x, before.rect.y) != (a.x, a.y):
        parts.append(f"теперь на x {a.x}, y {a.y}")
    if before is not None and (before.rect.w, before.rect.h) != (a.w, a.h):
        parts.append(f"размер {before.rect.w} × {before.rect.h} → {a.w} × {a.h}")
    text = f"{wid}: " + (", ".join(parts) if parts else "остался как был")
    missed = [f"{name} {move[key]}" for key, name, got in
              (("x", "x", a.x), ("y", "y", a.y), ("w", "ширина", a.w))
              if key in move and move[key] != got]
    if missed:
        text += (f" (просьба была {', '.join(missed)} — не вышло: край поля, занятое "
                 "приложением место или предел ширины)")
    return text


def _not_moved(layout) -> str:
    first = next(iter(layout.widgets), None)
    if first is None:
        return ""
    return ("\n\nЭто только раскладка: ни один виджет ещё не сдвинут. Просили переставить "
            "— переставь прямо сейчас, следующим вызовом: "
            f'arrange_widgets(moves=[{{"widget": "{first.id}", "x": …, "y": …}}]).')


def handle_arrange_widgets(args: dict, ctx: ToolContext) -> str:
    from services import widget_layout as wl
    cid = _character_id(ctx)
    try:
        before = wl.ask(cid)
    except wl.LayoutError as e:
        return f"Раскладку поля виджетов узнать не получилось: {e}."
    titles = wl.titles()
    known = {w.id for w in before.widgets}
    later = VIDEO_ID not in known and any(
        a.get("kind") == "video_embed" for a in ctx.pending_actions)
    if later:
        known.add(VIDEO_ID)

    def view(layout) -> str:
        return wl.describe(layout, titles) + (
            f"\n{VIDEO_ID} — проигрыватель YouTube: встанет на поле после твоего "
            "ответа, место и ширину можно назначить уже сейчас." if later else "")

    wanted = _moves(args)
    if not wanted:
        return view(before) + _not_moved(before)

    fixed = {w.id for w in before.widgets if w.max_w is None}
    moves: dict[str, dict] = {}
    notes: list[str] = []
    for raw in wanted[:MAX_MOVES]:
        move, note = _read(raw, known, fixed)
        if note:
            notes.append(note)
        if move:
            moves[move["id"]] = {**moves.get(move["id"], {}), **move}
    if len(wanted) > MAX_MOVES:
        notes.append(f"за раз — не больше {MAX_MOVES} виджетов, остальные не тронуты")

    after = before
    done: list[str] = []
    if moves:
        try:
            after = wl.ask(cid, list(moves.values()))
        except wl.LayoutError as e:
            return (f"Переставить виджеты не получилось: {e}. Не говори, что переставлено: "
                    "проверь раскладку ещё раз.")
        for wid, move in moves.items():
            if later and wid == VIDEO_ID:
                done.append(f"{wid}: проигрыватель встанет на это место, когда "
                            "появится на поле, — после твоего ответа")
            else:
                done.append(_outcome(move, before.get(wid), after.get(wid)))
    if ctx.debug:
        print(f"[widgets] раскладка: {list(moves.values())} — замечаний {len(notes)}")
    lines = []
    if done:
        lines.append("Переставлено. " + "; ".join(done) + ".")
    covered = [f"{top.id} закрывает {low.id}" for top, low in wl.overlaps(after)
               if top.id in moves or low.id in moves]
    if covered:
        lines.append("Внимание: " + "; ".join(covered) + ". Разведи их ещё одним вызовом, "
                     "по размерам ниже; оставить так можно, только если об этом просили.")
    if notes:
        lines.append(("Не сделано: " if done else "Ничего не переставлено: ")
                     + "; ".join(notes) + ". Имена, места и размеры — в раскладке ниже.")
    return "\n".join([*lines, "", view(after)]) + ("" if done else _not_moved(after))


ARRANGE_WIDGETS_TOOL = Tool(
    name="arrange_widgets",
    tier=TIER_CONTEXTUAL,
    capability="поле_виджетов",
    triggers=["передвинь", "подвинь", "переставь", "расставь", "виджет"],
    schema={
        "name": "arrange_widgets",
        "description": (
            "Раскладка поля виджетов. Без аргументов — посмотреть: какого размера "
            "поле, где какой виджет стоит, какого он размера и где свободно. С moves "
            "— передвинуть виджеты или сделать их больше и меньше: просьба увеличить "
            "картинку, которая стоит на поле, — сюда, а не в draw. Имена, места и "
            "размеры ты узнаёшь только из раскладки, поэтому первый вызов — всегда "
            "без аргументов. Счёт в клетках сетки, место — левый верхний угол "
            "виджета. Расставленное ⟪Господином⟫ без повода не трогай."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "moves": {
                    "type": "array",
                    "description": "что куда поставить; нет — только посмотреть",
                    "items": {
                        "type": "object",
                        "properties": {
                            "widget": {"type": "string",
                                       "description": ("имя точно как в раскладке "
                                                       "(«counter:3»), не название")},
                            "x": {"type": "integer",
                                  "description": "клеток от левого края поля"},
                            "y": {"type": "integer",
                                  "description": "клеток от верхнего края"},
                            "width": {"type": "integer",
                                      "description": ("новая ширина, если её можно менять; "
                                                      "высота подстроится сама")},
                        },
                        "required": ["widget"],
                    },
                },
            },
        },
    },
    handler=handle_arrange_widgets,
    summary=("arrange_widgets(moves?) — где стоят виджеты и сколько места на поле; "
             "передвинуть их, изменить ширину"),
    help=(
        "arrange_widgets(moves?) — раскладка поля виджетов.\n\n"
        "Без аргументов — посмотреть: размер поля, место и размер каждого виджета, "
        "что что перекрывает, где свободно.\n"
        "  moves — список перестановок, в каждой:\n"
        "    widget — имя из раскладки («counter:3», «image:2»), не название\n"
        "    x, y   — куда поставить левый верхний угол, в клетках; одно из двух "
        "можно не называть\n"
        "    width  — новая ширина в клетках: у картинки, заметок и проигрывателя; "
        "пределы — в раскладке, высота подстроится сама\n\n"
        "Чтобы виджеты не легли друг на друга, сравни их места и размеры: справа от "
        "виджета — это его x плюс его ширина. В ответе — раскладка, которая вышла на "
        "самом деле. ⟪Господин⟫ двигает виджеты и ⟪сам⟫, мышью, поэтому перед новой "
        "перестановкой посмотри раскладку заново."
    ),
)
