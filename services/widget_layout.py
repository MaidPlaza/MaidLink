from __future__ import annotations

import threading
import uuid
from dataclasses import dataclass
from typing import Callable

from services.widget_field import WIDGET_ID

REPLY_TIMEOUT_S = 6.0
MAX_WIDGETS = 48
MAX_CELLS = 1000
FREE_SPOTS = 3
FREE_MIN_W, FREE_MIN_H = 8, 5


class LayoutError(Exception):
    pass


@dataclass(frozen=True)
class Rect:
    x: int
    y: int
    w: int
    h: int

    def overlaps(self, other: "Rect") -> bool:
        return (self.x < other.x + other.w and other.x < self.x + self.w
                and self.y < other.y + other.h and other.y < self.y + self.h)


@dataclass(frozen=True)
class Widget:
    id: str
    rect: Rect
    z: int = 0
    placed: bool = True
    min_w: int | None = None
    max_w: int | None = None


@dataclass(frozen=True)
class Layout:
    w: int
    h: int
    expanded: bool
    widgets: tuple[Widget, ...]
    blocked: tuple[Rect, ...] = ()
    portrait: Rect | None = None

    def get(self, widget_id: str) -> Widget | None:
        return next((w for w in self.widgets if w.id == widget_id), None)


def _cell(value, low: int = 0) -> int:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or value != int(value):
        raise ValueError("клетки — целые числа")
    value = int(value)
    if not low <= value <= MAX_CELLS:
        raise ValueError(f"клетка вне пределов: {value}")
    return value


def _rect(raw, low: int = 1) -> Rect:
    if not isinstance(raw, dict):
        raise ValueError("место — {x, y, w, h}")
    return Rect(_cell(raw.get("x")), _cell(raw.get("y")),
                _cell(raw.get("w"), low), _cell(raw.get("h"), low))


def parse(raw: dict) -> Layout:
    field = raw.get("field")
    if not isinstance(field, dict) or not isinstance(field.get("open"), bool):
        raise ValueError("field — {w, h, open}")
    items = raw.get("widgets")
    if not isinstance(items, list) or len(items) > MAX_WIDGETS:
        raise ValueError(f"widgets — список, до {MAX_WIDGETS}")
    widgets: list[Widget] = []
    for item in items:
        wid = item.get("id") if isinstance(item, dict) else None
        if not isinstance(wid, str) or not WIDGET_ID.fullmatch(wid):
            raise ValueError("widgets — имена вида counter:<номер>")
        low, high = item.get("min"), item.get("max")
        sized = low is not None and high is not None
        widgets.append(Widget(
            id=wid, rect=_rect(item, 0), z=_cell(item.get("z") or 0),
            placed=item.get("placed") is not False,
            min_w=_cell(low) if sized else None,
            max_w=_cell(high) if sized else None))
    blocked = raw.get("blocked") or []
    if not isinstance(blocked, list) or len(blocked) > 8:
        raise ValueError("blocked — список мест")
    portrait = raw.get("portrait")
    return Layout(w=_cell(field.get("w")), h=_cell(field.get("h")), expanded=field["open"],
                  widgets=tuple(widgets), blocked=tuple(_rect(b) for b in blocked),
                  portrait=_rect(portrait) if portrait else None)


class _Waiting:
    def __init__(self, character: str) -> None:
        self.character = character
        self.event = threading.Event()
        self.layout: Layout | None = None
        self.error = ""


_lock = threading.Lock()
_waiting: dict[str, _Waiting] = {}
_send: Callable[[dict], bool] | None = None
_titles: Callable[[], dict[str, str]] | None = None


def connect(send: Callable[[dict], bool] | None,
            titles: Callable[[], dict[str, str]] | None = None) -> None:
    global _send, _titles
    _send, _titles = send, titles


def titles() -> dict[str, str]:
    return dict(_titles()) if _titles is not None else {}


def ask(character: str, moves: list[dict] | None = None, *,
        timeout: float = REPLY_TIMEOUT_S) -> Layout:
    if not character or _send is None:
        raise LayoutError("поле виджетов сейчас недоступно")
    wait = _Waiting(character)
    req = uuid.uuid4().hex[:16]
    with _lock:
        _waiting[req] = wait
    try:
        if not _send({"type": "widget_layout", "req": req, "character": character,
                      "moves": list(moves or [])}):
            raise LayoutError("окно приложения сейчас не на связи")
        if not wait.event.wait(timeout):
            raise LayoutError("окно приложения не ответило")
        if wait.layout is None:
            raise LayoutError(wait.error or "окно приложения не ответило")
        return wait.layout
    finally:
        with _lock:
            _waiting.pop(req, None)


def answer(payload: dict) -> None:
    with _lock:
        wait = _waiting.get(str(payload.get("req") or ""))
    if wait is None or wait.event.is_set():
        raise ValueError("этого ответа уже не ждут")
    if str(payload.get("character") or "") != wait.character:
        wait.error = "в окне сейчас другой персонаж"
        wait.event.set()
        raise ValueError("персонаж сменился")
    if "field" not in payload:
        wait.error = "поля виджетов в окне сейчас нет"
        wait.event.set()
        return
    try:
        wait.layout = parse(payload)
    except ValueError:
        wait.error = "окно ответило непонятно"
        raise
    finally:
        wait.event.set()


def _largest_empty(busy: list[list[bool]]) -> Rect | None:
    best: Rect | None = None
    heights = [0] * (len(busy[0]) if busy else 0)
    for y, row in enumerate(busy):
        for x, taken in enumerate(row):
            heights[x] = 0 if taken else heights[x] + 1
        stack: list[tuple[int, int]] = []
        for x, height in enumerate(heights + [0]):
            left = x
            while stack and stack[-1][1] >= height:
                left, h = stack.pop()
                w = x - left
                if (w >= FREE_MIN_W and h >= FREE_MIN_H
                        and (best is None or w * h > best.w * best.h)):
                    best = Rect(left, y - h + 1, w, h)
            stack.append((left, height))
    return best


def free_spots(layout: Layout) -> list[Rect]:
    busy = [[False] * layout.w for _ in range(layout.h)]

    def fill(r: Rect) -> None:
        for y in range(r.y, min(layout.h, r.y + r.h)):
            for x in range(r.x, min(layout.w, r.x + r.w)):
                busy[y][x] = True

    for r in [w.rect for w in layout.widgets if w.placed] + list(layout.blocked):
        fill(r)
    if layout.portrait is not None:
        fill(layout.portrait)
    out: list[Rect] = []
    while len(out) < FREE_SPOTS:
        spot = _largest_empty(busy)
        if spot is None:
            break
        out.append(spot)
        fill(spot)
    return out


def overlaps(layout: Layout) -> list[tuple[Widget, Widget]]:
    placed = [w for w in layout.widgets if w.placed]
    return [(a, b) if a.z > b.z else (b, a)
            for i, a in enumerate(placed) for b in placed[i + 1:] if a.rect.overlaps(b.rect)]


def _spot(r: Rect) -> str:
    return f"x {r.x}, y {r.y}, {r.w} × {r.h}"


def describe(layout: Layout, names: dict[str, str]) -> str:
    lines = [f"Поле виджетов: {layout.w} клеток в ширину, {layout.h} в высоту."
             + ("" if layout.expanded else " Сейчас оно свёрнуто; это размер, с которым "
                                           "оно откроется.")]
    lines.append("Место — левый верхний угол: x от левого края, y от верхнего; "
                 "размер — ширина × высота.")
    if not layout.widgets:
        lines.append("Виджетов на поле нет.")
    for w in layout.widgets:
        text = f"- {w.id} — {names.get(w.id) or 'виджет'}: "
        text += (f"x {w.rect.x}, y {w.rect.y}" if w.placed
                 else "места ещё нет, встанет сам, когда поле развернут")
        if w.rect.w and w.rect.h:
            text += f", размер {w.rect.w} × {w.rect.h}"
        if w.min_w is None or w.max_w is None:
            text += " (не меняется)"
        elif w.min_w >= w.max_w:
            text += f", ширина сейчас только {w.max_w}"
        else:
            text += f", ширина от {w.min_w} до {w.max_w}"
        lines.append(text)
    lines += [f"{top.id} лежит поверх {low.id}." for top, low in overlaps(layout)]
    for zone in layout.blocked:
        lines.append(f"Занято приложением: {_spot(zone)} — виджет оттуда отодвинется сам.")
    if layout.portrait is not None:
        lines.append(f"Твой портрет закрывает {_spot(layout.portrait)}: виджетов под ним не видно.")
    if layout.w and layout.h:
        spots = free_spots(layout)
        lines.append("Свободно: " + "; ".join(_spot(r) for r in spots) + "."
                     if spots else "Свободного места на поле почти нет.")
    return "\n".join(lines)
