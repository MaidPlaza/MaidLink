from __future__ import annotations

import json
import re
import threading
from pathlib import Path

STATE_DIR = "widget_state"

COUNTER = "counter"
IMAGE = "image"
NOTE = "note"
VIDEO_ID = "video:player"

MAX_COUNTERS = 12
MAX_CLOSED = 5
MAX_IMAGES = 6
MAX_NOTES = 6
TITLE_MAX = 80
VALUE_MIN = -999_999
VALUE_MAX = 999_999

IMAGE_TYPES = {
    ".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg",
    ".webp": "image/webp", ".gif": "image/gif", ".bmp": "image/bmp",
    ".svg": "image/svg+xml",
}

_lock = threading.Lock()


class WidgetError(ValueError):
    pass


def widget_id(kind: str, num: int) -> str:
    return f"{kind}:{int(num)}"


_NOTE_ID = re.compile(r"[a-z0-9_]{1,48}")


def note_widget_id(record_id) -> str:
    return f"{NOTE}:{record_id}"


def _safe(name: str) -> str:
    return re.sub(r"[^A-Za-z0-9_~.-]", "_", str(name or ""))[:120].strip(".") or "_"


def _root(project_root: Path | None) -> Path:
    if project_root is None:
        import app_paths
        project_root = Path(app_paths.PROJECT_ROOT)
    return Path(project_root)


def state_path(character_id: str, project_root: Path | None = None) -> Path:
    return _root(project_root) / "data" / STATE_DIR / f"{_safe(character_id)}.json"


def _whole(value, default: int = 0) -> int:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return default
    if value != value or value in (float("inf"), float("-inf")):
        return default
    return int(value)


def _clamp(value: int) -> int:
    return max(VALUE_MIN, min(VALUE_MAX, int(value)))


def clean_title(title) -> str:
    text = re.sub(r"[\x00-\x1f\x7f]", " ", str(title or ""))
    text = re.sub(r"\s+", " ", text).strip()
    return text[:TITLE_MAX].rstrip()


def _counters(raw, limit: int) -> list[dict]:
    out, seen = [], set()
    for c in raw if isinstance(raw, list) else []:
        if not isinstance(c, dict):
            continue
        num = _whole(c.get("id"))
        if num <= 0 or num in seen:
            continue
        seen.add(num)
        out.append({"id": num, "title": clean_title(c.get("title")),
                    "value": _clamp(_whole(c.get("value")))})
    return out[:limit]


def _load(character_id: str, project_root: Path | None) -> dict:
    try:
        raw = json.loads(state_path(character_id, project_root).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        raw = {}
    if not isinstance(raw, dict):
        raw = {}
    counters = _counters(raw.get("counters"), MAX_COUNTERS)
    taken = {c["id"] for c in counters}
    closed = [c for c in _counters(raw.get("closed"), MAX_CLOSED) if c["id"] not in taken]
    taken |= {c["id"] for c in closed}
    images = []
    for im in raw.get("images") if isinstance(raw.get("images"), list) else []:
        if not isinstance(im, dict):
            continue
        num = _whole(im.get("id"))
        path = str(im.get("path") or "")[:400]
        if num <= 0 or num in taken or not path:
            continue
        taken.add(num)
        images.append({"id": num, "path": path})
    images = images[:MAX_IMAGES]
    notes = []
    for rid in raw.get("notes") if isinstance(raw.get("notes"), list) else []:
        if isinstance(rid, str) and _NOTE_ID.fullmatch(rid) and rid not in notes:
            notes.append(rid)
    notes = notes[:MAX_NOTES]
    nxt = max([_whole(raw.get("next"), 1), 1] + [n + 1 for n in taken])
    return {"next": nxt, "counters": counters, "closed": closed, "images": images,
            "notes": notes}


def _save(character_id: str, project_root: Path | None, data: dict) -> None:
    p = state_path(character_id, project_root)
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(p.suffix + ".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")),
                   encoding="utf-8")
    tmp.replace(p)


def _need_character(character_id: str) -> str:
    cid = str(character_id or "")
    if not cid:
        raise WidgetError("персонаж не выбран")
    return cid


def _take(items: list[dict], num) -> dict | None:
    num = _whole(num)
    return next((x for x in items if x["id"] == num), None)


def _image_view(character_id: str, project_root: Path | None, im: dict) -> dict:
    out = {"id": im["id"], "path": im["path"]}
    try:
        fp, _rel = image_file(character_id, im["path"], project_root)
        st = fp.stat()
        out["v"] = f"{int(st.st_mtime)}-{st.st_size}"
    except WidgetError:
        out["missing"] = True
    return out


def state(character_id: str, project_root: Path | None = None) -> dict:
    if not character_id:
        return {"counters": [], "closed": [], "images": [], "notes": []}
    with _lock:
        data = _load(character_id, project_root)
    return {"counters": data["counters"], "closed": data["closed"],
            "images": [_image_view(character_id, project_root, im) for im in data["images"]],
            "notes": list(data["notes"])}


def limits() -> dict:
    return {"counters": MAX_COUNTERS, "images": MAX_IMAGES, "notes": MAX_NOTES,
            "title": TITLE_MAX, "min": VALUE_MIN, "max": VALUE_MAX}


def counter_add(character_id: str, title="", value=0, *,
                project_root: Path | None = None) -> dict:
    cid = _need_character(character_id)
    with _lock:
        data = _load(cid, project_root)
        if len(data["counters"]) >= MAX_COUNTERS:
            raise WidgetError(f"на поле уже {MAX_COUNTERS} счётчиков — больше не поместится; "
                              "лишний можно закрыть крестиком")
        counter = {"id": data["next"], "title": clean_title(title),
                   "value": _clamp(_whole(value))}
        data["next"] += 1
        data["counters"].append(counter)
        _save(cid, project_root, data)
        return dict(counter)


def _open_counter(data: dict, num) -> dict:
    counter = _take(data["counters"], num)
    if counter is None:
        raise WidgetError("такого счётчика на поле нет")
    return counter


def counter_step(character_id: str, num, delta, *,
                 project_root: Path | None = None) -> dict:
    cid = _need_character(character_id)
    with _lock:
        data = _load(cid, project_root)
        counter = _open_counter(data, num)
        counter["value"] = _clamp(counter["value"] + _whole(delta))
        _save(cid, project_root, data)
        return dict(counter)


def counter_set(character_id: str, num, value, *,
                project_root: Path | None = None) -> dict:
    cid = _need_character(character_id)
    with _lock:
        data = _load(cid, project_root)
        counter = _open_counter(data, num)
        counter["value"] = _clamp(_whole(value))
        _save(cid, project_root, data)
        return dict(counter)


def counter_title(character_id: str, num, title, *,
                  project_root: Path | None = None) -> dict:
    cid = _need_character(character_id)
    with _lock:
        data = _load(cid, project_root)
        counter = _open_counter(data, num)
        counter["title"] = clean_title(title)
        _save(cid, project_root, data)
        return dict(counter)


def counter_close(character_id: str, num, *, project_root: Path | None = None) -> bool:
    cid = _need_character(character_id)
    with _lock:
        data = _load(cid, project_root)
        counter = _take(data["counters"], num)
        if counter is None:
            return False
        data["counters"].remove(counter)
        if counter["value"] != 0:
            data["closed"] = ([counter] + data["closed"])[:MAX_CLOSED]
        _save(cid, project_root, data)
        return True


def counter_restore(character_id: str, num, *, project_root: Path | None = None) -> dict:
    cid = _need_character(character_id)
    with _lock:
        data = _load(cid, project_root)
        counter = _take(data["closed"], num)
        if counter is None:
            raise WidgetError("этот счётчик уже не вернуть")
        if len(data["counters"]) >= MAX_COUNTERS:
            raise WidgetError(f"на поле уже {MAX_COUNTERS} счётчиков — больше не поместится")
        data["closed"].remove(counter)
        data["counters"].append(counter)
        _save(cid, project_root, data)
        return dict(counter)


def _key(title: str) -> str:
    return clean_title(title).casefold().replace("ё", "е")


def counter_find(character_id: str, title, *,
                 project_root: Path | None = None) -> tuple[str, dict | None]:
    want = _key(title)
    if not want or not character_id:
        return "", None
    with _lock:
        data = _load(character_id, project_root)
    for where, items in (("open", data["counters"]), ("closed", data["closed"])):
        exact = [c for c in items if _key(c["title"]) == want]
        if exact:
            return where, dict(exact[0])
        near = [c for c in items if _key(c["title"])
                and (want in _key(c["title"]) or _key(c["title"]) in want)]
        if len(near) == 1:
            return where, dict(near[0])
    return "", None


def image_file(character_id: str, rel, project_root: Path | None = None) -> tuple[Path, str]:
    from services import rooms
    cid = _need_character(character_id)
    room = rooms.room_dir(cid, project_root)
    try:
        target, rel_n = rooms.resolve(room, rel)
    except rooms.RoomError as e:
        raise WidgetError(str(e)) from None
    if not rel_n:
        raise WidgetError("укажи путь к картинке в комнате")
    if target.suffix.lower() not in IMAGE_TYPES:
        raise WidgetError(f"«{rel_n}» — не картинка: показать можно "
                          + ", ".join(sorted(IMAGE_TYPES)))
    if not target.is_file():
        raise WidgetError(f"файла «{rel_n}» в комнате нет")
    if target.stat().st_size > rooms.MAX_IMAGE_BYTES:
        raise WidgetError(f"картинка «{rel_n}» слишком большая")
    return target, rel_n


def image_show(character_id: str, path, *, project_root: Path | None = None) -> dict:
    cid = _need_character(character_id)
    rel_n = image_file(cid, path, project_root)[1]
    with _lock:
        data = _load(cid, project_root)
        same = next((im for im in data["images"] if im["path"] == rel_n), None)
        if same is not None:
            return dict(same)
        if len(data["images"]) >= MAX_IMAGES:
            raise WidgetError(f"на поле уже {MAX_IMAGES} картинок — больше не поместится; "
                              "лишнюю убери: show_room_image(path, hide=true)")
        image = {"id": data["next"], "path": rel_n}
        data["next"] += 1
        data["images"].append(image)
        _save(cid, project_root, data)
        return dict(image)


def image_hide(character_id: str, path, *, project_root: Path | None = None) -> dict | None:
    from services import rooms
    cid = _need_character(character_id)
    raw = str(path or "").strip()
    try:
        want = rooms.resolve(rooms.room_dir(cid, project_root), raw)[1] or raw
    except rooms.RoomError:
        want = raw
    want = want.casefold()
    if not want:
        return None
    with _lock:
        data = _load(cid, project_root)
        found = [im for im in data["images"] if im["path"].casefold() == want]
        if not found:
            found = [im for im in data["images"]
                     if im["path"].casefold().rsplit("/", 1)[-1] == want]
        if len(found) != 1:
            return None
        data["images"].remove(found[0])
        _save(cid, project_root, data)
        return dict(found[0])


def image_close(character_id: str, num, *, project_root: Path | None = None) -> bool:
    cid = _need_character(character_id)
    with _lock:
        data = _load(cid, project_root)
        image = _take(data["images"], num)
        if image is None:
            return False
        data["images"].remove(image)
        _save(cid, project_root, data)
        return True


def note_ids(character_id: str, project_root: Path | None = None) -> list[str]:
    if not character_id:
        return []
    with _lock:
        return list(_load(character_id, project_root)["notes"])


def note_show(character_id: str, record_id, *, alive=None,
              project_root: Path | None = None) -> bool:
    cid = _need_character(character_id)
    rid = str(record_id or "")
    if not _NOTE_ID.fullmatch(rid):
        raise WidgetError("эту заметку показать нельзя — у неё нет номера записи")
    with _lock:
        data = _load(cid, project_root)
        before = list(data["notes"])
        if alive is not None:
            data["notes"] = [n for n in data["notes"] if n in alive]
        fresh = rid not in data["notes"]
        if fresh:
            if len(data["notes"]) >= MAX_NOTES:
                raise WidgetError(f"на поле уже {MAX_NOTES} заметок — больше не поместится; "
                                  "лишнюю убери: show_note(title, hide=true)")
            data["notes"].append(rid)
        if data["notes"] != before:
            _save(cid, project_root, data)
        return fresh


def note_close(character_id: str, record_id, *, project_root: Path | None = None) -> bool:
    cid = _need_character(character_id)
    rid = str(record_id or "")
    with _lock:
        data = _load(cid, project_root)
        if rid not in data["notes"]:
            return False
        data["notes"].remove(rid)
        _save(cid, project_root, data)
        return True


def field_titles(character_id: str, project_root: Path | None = None, *,
                 notes: dict[str, str] | None = None, shared=()) -> dict[str, str]:
    from services import widget_field as _wf
    out = {VIDEO_ID: "проигрыватель YouTube"}
    if not character_id:
        return out
    with _lock:
        data = _load(character_id, project_root)
    for c in data["counters"]:
        title = _wf.clean_name(c["title"], TITLE_MAX)
        out[widget_id(COUNTER, c["id"])] = (f"счётчик «{title}»" if title
                                            else "счётчик без названия")
    for im in data["images"]:
        path = _wf.clean_name(im["path"], 120)
        if path:
            out[widget_id(IMAGE, im["id"])] = f"картинка «{path}»"
    for rid in data["notes"]:
        title = _wf.clean_name((notes or {}).get(rid), TITLE_MAX)
        if title:
            out[note_widget_id(rid)] = (f"{'общая' if rid in shared else 'твоя'} "
                                        f"заметка «{title}»")
    return out


def field_phrases(character_id: str, project_root: Path | None = None, *,
                  notes: dict[str, str] | None = None,
                  shared: dict[str, bool] | None = None) -> dict[str, str]:
    out = field_titles(character_id, project_root, notes=notes, shared=shared or ())
    if not character_id:
        return out
    with _lock:
        data = _load(character_id, project_root)
    for c in data["counters"]:
        wid = widget_id(COUNTER, c["id"])
        if wid in out:
            out[wid] += f" — {c['value']}"
    for rid in data["notes"]:
        wid = note_widget_id(rid)
        if wid not in out:
            continue
        if rid not in (shared or {}):
            out[wid] += " (показана целиком)"
        elif shared[rid]:
            out[wid] += (" (собеседник изменил её, нового текста ты ещё не знаешь — "
                         "он в get_details)")
        else:
            out[wid] += " (её правите вы оба)"
    return out
