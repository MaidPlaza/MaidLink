from __future__ import annotations

import re
import threading
import time

WIDGET_ID = re.compile(r"[a-z]{2,12}:[a-z0-9_]{1,48}")
MAX_OPEN = 32
MAX_NAME = 40
EMPTY_NOTE_S = 600.0

_lock = threading.Lock()
_field: dict | None = None


def addon_widget_id(addon_id: str) -> str:
    return f"addon:{addon_id}"


def reset() -> None:
    global _field
    with _lock:
        _field = None


def report(character: str, open_ids, expanded, *, now: float | None = None) -> dict:
    global _field
    character = str(character or "")
    if not character or len(character) > 120:
        raise ValueError("character — id персонажа")
    if not isinstance(open_ids, list) or len(open_ids) > MAX_OPEN:
        raise ValueError(f"open — список имён виджетов, до {MAX_OPEN}")
    if not isinstance(expanded, bool):
        raise ValueError("expanded — true или false")
    seen: list[str] = []
    for wid in open_ids:
        if not isinstance(wid, str) or not WIDGET_ID.fullmatch(wid):
            raise ValueError("open — имена виджетов вида addon:<id> или counter:<номер>")
        if wid not in seen:
            seen.append(wid)
    now = time.time() if now is None else now
    with _lock:
        prev = _field if _field and _field["character"] == character else None
        emptied = None
        if not seen and prev is not None:
            emptied = now if prev["open"] else prev["emptied_at"]
        _field = {"character": character, "open": tuple(seen), "expanded": expanded,
                  "emptied_at": emptied}
    return {"open": seen, "expanded": expanded}


def state_for(character: str) -> dict | None:
    with _lock:
        if _field is None or _field["character"] != str(character or ""):
            return None
        return dict(_field)


def panel_flags(character: str, addon_id: str) -> dict:
    field = state_for(character)
    if field is None:
        return {"open": None, "visible": None}
    is_open = addon_widget_id(addon_id) in field["open"]
    return {"open": is_open, "visible": is_open and field["expanded"]}


def clean_name(name, limit: int = MAX_NAME) -> str:
    text = re.sub(r"[«»<>⟦⟧{}`\[\]]", "", str(name or ""))
    text = re.sub(r"\s+", " ", text).strip()
    return text[:limit].rstrip()


_INTRO = ("Поле виджетов — часть окна приложения рядом с чатом: там у собеседника "
          "стоят мини-окна — игры, счётчики, таймеры, картинки, заметки, проигрыватель.")
_OUTRO = ("Это справка о том, что на экране у собеседника: без повода о поле не говори.")


def note(character: str, names: dict[str, str], *, now: float | None = None,
         phrases: dict[str, str] | None = None) -> str:
    field = state_for(character)
    if field is None:
        return ""
    phrases = phrases or {}
    titles = []
    for w in field["open"]:
        if w in phrases:
            if phrases[w]:
                titles.append(phrases[w])
        elif w in names:
            title = clean_name(names[w])
            if title:
                titles.append(f"«{title}»")
    if titles:
        listed = ", ".join(titles)
        if field["expanded"]:
            body = f"Сейчас на поле открыто: {listed}."
        else:
            body = (f"Сейчас поле свёрнуто, собеседнику его не видно. На нём стоит: {listed}.")
    else:
        now = time.time() if now is None else now
        emptied = field["emptied_at"]
        if field["open"] or emptied is None or not (0 <= now - emptied <= EMPTY_NOTE_S):
            return ""
        body = "Сейчас на поле ничего не открыто."
    return f"{_INTRO} {body} {_OUTRO}"
