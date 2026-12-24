from __future__ import annotations

import json
import threading
import time

from persona import crypto
from persona.maid_archive import SHOWN_MEDIA_ENTRY, MaidArchive

SHOWN_MAX = 500
TAGS_KEPT = 40
ASKED_CAP = 120
IMAGE, VIDEO = "image", "video"

_ROW_FIELDS = ("title", "id", "source", "page", "character", "copyright", "artist",
               "rating", "media", "original")

_lock = threading.Lock()


def key_of(row: dict) -> str:
    if row.get("video_id"):
        return f"yt:{row['video_id']}"
    source = str(row.get("source") or "").lower()
    if row.get("id") and row.get("tags") is not None:
        if source.endswith("donmai.us"):
            source = "danbooru"
        return f"{source}:{row['id']}"
    url = str(row.get("image") or row.get("url") or "")
    return url.split("://", 1)[-1].split("#", 1)[0]


def image_entry(url: str, row: dict | None = None, *, query: str = "",
                direct: bool = False) -> dict:
    row = row or {}
    out = {k: row[k] for k in _ROW_FIELDS if row.get(k)}
    if row.get("tags"):
        out["tags"] = [str(t) for t in row["tags"][:TAGS_KEPT]]
    if query:
        out["query"] = query
    if direct:
        out["direct"] = True
    return {"key": key_of({**row, "image": url}), "kind": IMAGE, "url": url, **out}


def video_entry(video_id: str, url: str, title: str = "", query: str = "") -> dict:
    out = {"key": f"yt:{video_id}", "kind": VIDEO, "url": url, "video_id": video_id,
           "source": "youtube.com"}
    if title:
        out["title"] = title
    if query:
        out["query"] = query
    return out


def is_video(item: dict) -> bool:
    return item.get("kind") == VIDEO or item.get("media") == "video"


def row_of(item: dict) -> dict:
    row = {k: item[k] for k in (*_ROW_FIELDS, "direct", "video_id") if k in item}
    if "tags" in item:
        row["tags"] = list(item["tags"])
    return {**row, "image": item.get("url") or ""}


def add(items: list[dict], entry: dict, now: float | None = None) -> list[dict]:
    now = time.time() if now is None else float(now)
    old = next((it for it in items if it.get("key") == entry["key"]), None)
    kept = {}
    if old is not None:
        kept = {k: v for k, v in old.items() if v not in (None, "", [])}
    fresh = {**kept, **{k: v for k, v in entry.items() if v not in (None, "", [])},
             "first_at": kept.get("first_at", now), "last_at": now,
             "count": int(kept.get("count") or 0) + 1}
    return [*(it for it in items if it is not old), fresh][-SHOWN_MAX:]


_MONTHS = ("января", "февраля", "марта", "апреля", "мая", "июня", "июля",
           "августа", "сентября", "октября", "ноября", "декабря")


def _days_word(n: int) -> str:
    return "дня" if n % 10 in (2, 3, 4) and n % 100 not in (12, 13, 14) else "дней"


def when_words(ts: float, now: float | None = None) -> str:
    now = time.time() if now is None else float(now)
    then, today = time.localtime(ts), time.localtime(now)

    def noon(t) -> float:
        return time.mktime((t.tm_year, t.tm_mon, t.tm_mday, 12, 0, 0, 0, 0, -1))

    days = round((noon(today) - noon(then)) / 86400)
    if days <= 0:
        return f"сегодня в {then.tm_hour}:{then.tm_min:02d}"
    if days <= 2:
        return ("вчера", "позавчера")[days - 1]
    if days < 7:
        return f"{days} {_days_word(days)} назад"
    year = f" {then.tm_year}" if then.tm_year != today.tm_year else ""
    return f"{then.tm_mday} {_MONTHS[then.tm_mon - 1]}{year}"


def times_words(count: int) -> str:
    few = count % 10 in (2, 3, 4) and count % 100 not in (12, 13, 14)
    return f"{count} {'раза' if few else 'раз'}"


def mark(item: dict, now: float | None = None) -> str:
    verb = "⟨включала⟩" if item.get("kind") == VIDEO else "⟨показывала⟩"
    when = when_words(float(item.get("last_at") or 0), now)
    count = int(item.get("count") or 1)
    if count > 1:
        return f"уже {verb} {times_words(count)}, последний — {when}"
    return f"уже {verb} {when}"


def _words(item: dict) -> list[str]:
    from memory.lexical import tokenize
    text = " ".join(str(item.get(k) or "") for k in
                    ("title", "character", "copyright", "artist", "query", "asked"))
    return tokenize((text + " " + " ".join(item.get("tags") or [])).replace("_", " "))


def find(items: list[dict], query: str = "", *, period: tuple | None = None,
         kind: str = "", limit: int = 8) -> tuple[list[dict], bool]:
    pool = [it for it in items if not kind or (kind in ("видео", VIDEO)) == is_video(it)]
    if period:
        pool = [it for it in pool if _shown_within(it, period)]
    pool.sort(key=lambda it: float(it.get("last_at") or 0), reverse=True)
    query = str(query or "").replace("_", " ").strip()
    if not query:
        return pool[:limit], True
    from memory.lexical import bm25_scores, tokenize
    scores = bm25_scores(tokenize(query), [_words(it) for it in pool])
    hits = sorted((i for i, s in enumerate(scores) if s > 0),
                  key=lambda i: scores[i], reverse=True)
    if hits:
        return [pool[i] for i in hits[:limit]], True
    return pool[:limit], False


def _shown_within(item: dict, period: tuple) -> bool:
    start, end = period
    return any(start <= float(item.get(k) or 0) < end for k in ("last_at", "first_at"))


def load(archive: MaidArchive | None, dek: bytes | None = None) -> list[dict]:
    if archive is None or not archive.has_entry(SHOWN_MEDIA_ENTRY):
        return []
    try:
        data = archive.read_json(SHOWN_MEDIA_ENTRY)
    except ValueError:
        return []
    return [dict(it) for it in crypto.open_shown_media(data, dek)
            if isinstance(it, dict) and it.get("key")]


def save(archive: MaidArchive, items: list[dict], dek: bytes | None = None) -> None:
    data = crypto.seal_shown_media(items, dek) if dek else items
    archive.write_text(SHOWN_MEDIA_ENTRY,
                       json.dumps(data, ensure_ascii=False, separators=(",", ":")))


def reseal(archive: MaidArchive, *, dek_in: bytes | None, dek_out: bytes | None) -> None:
    with _lock:
        if archive.has_entry(SHOWN_MEDIA_ENTRY):
            save(archive, load(archive, dek_in), dek_out)


def settle(archive: MaidArchive, dek: bytes | None) -> bool:
    if not archive.has_entry(SHOWN_MEDIA_ENTRY):
        return False
    try:
        items = load(archive, dek)
    except crypto.SealedDataError:
        archive.delete_entry(SHOWN_MEDIA_ENTRY)
        return True
    if dek is None or not isinstance(archive.read_json(SHOWN_MEDIA_ENTRY), list):
        return False
    save(archive, items, dek)
    return True


def _place(state: dict | None) -> tuple[MaidArchive | None, bytes | None]:
    store, cid = (state or {}).get("store"), (state or {}).get("character_id")
    if store is None or not cid:
        return None, None
    return store.get_archive(cid), store.session_key(cid)


def items_of(state: dict | None) -> list[dict]:
    archive, dek = _place(state)
    if archive is None:
        return list((state or {}).get("shown_media") or [])
    try:
        return load(archive, dek)
    except crypto.SealedDataError as e:
        print(f"[shown] журнал не прочитан: {e}")
        return []


def _change(state: dict | None, fix) -> None:
    if state is None:
        return
    archive, dek = _place(state)
    with _lock:
        if archive is None:
            items = fix(list(state.get("shown_media") or []))
            if items is not None:
                state["shown_media"] = items
            return
        items = fix(load(archive, dek))
        if items is not None:
            save(archive, items, dek)


def remember(state: dict | None, entry: dict, now: float | None = None) -> None:
    try:
        _change(state, lambda items: add(items, entry, now))
    except Exception as e:
        print(f"[shown] показ не записан: {type(e).__name__}: {e}")


def set_title(state: dict | None, key: str, title: str) -> None:
    def fix(items):
        for it in items:
            if it.get("key") == key and not it.get("title"):
                it["title"] = title
                return items
        return None
    try:
        _change(state, fix)
    except Exception as e:
        print(f"[shown] название не записано: {type(e).__name__}: {e}")
