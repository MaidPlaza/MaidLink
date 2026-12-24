from __future__ import annotations

import base64
import binascii
import hashlib
import io
import re
import struct
import threading
from collections import OrderedDict

JPEG_QUALITY = 92
UNREADABLE_NOTE = "[изображение не отправлено: файл не удалось прочитать]"

_PNG_SIG = b"\x89PNG\r\n\x1a\n"
_PNG_KEEP = frozenset({b"IHDR", b"PLTE", b"tRNS", b"IDAT", b"IEND", b"gAMA", b"cHRM",
                       b"sRGB", b"sBIT", b"bKGD", b"pHYs"})
_JPEG_KEEP = frozenset({0xC4, 0xDB, 0xDD, 0xE0, 0xEE}
                       | (set(range(0xC0, 0xD0)) - {0xC4, 0xC8, 0xCC}))
_DATA_URL = re.compile(r"data:([\w.+-]+/[\w.+-]+)?(?:;[\w=.+-]+)*;base64,", re.I)


class UnreadableImage(ValueError):
    pass


def _png_chunks(data: bytes):
    i = len(_PNG_SIG)
    while True:
        if i + 12 > len(data):
            raise ValueError("PNG оборван")
        size = struct.unpack(">I", data[i:i + 4])[0]
        end = i + 12 + size
        if end > len(data):
            raise ValueError("PNG оборван")
        kind = data[i + 4:i + 8]
        yield kind, data[i:end]
        if kind == b"IEND":
            return
        i = end


def _png_size(data: bytes) -> int:
    return len(_PNG_SIG) + sum(len(c) for _, c in _png_chunks(data))


def _jpeg_clean(data: bytes) -> bool:
    i = 2
    while i + 4 <= len(data):
        if data[i] != 0xFF:
            return False
        marker = data[i + 1]
        if marker == 0xDA:
            return data.find(b"\xff\xd9", i) == len(data) - 2
        if marker not in _JPEG_KEEP:
            return False
        size = struct.unpack(">H", data[i + 2:i + 4])[0]
        if marker == 0xE0 and (data[i + 4:i + 9] != b"JFIF\x00" or size != 16):
            return False
        if marker == 0xEE and size != 14:
            return False
        i += 2 + size
    return False


def is_clean(data: bytes) -> bool:
    if data.startswith(_PNG_SIG):
        try:
            return (all(kind in _PNG_KEEP for kind, _ in _png_chunks(data))
                    and _png_size(data) == len(data))
        except ValueError:
            return False
    if data.startswith(b"\xff\xd8"):
        return _jpeg_clean(data)
    return False


def _rebuild(data: bytes) -> tuple[bytes, str]:
    from PIL import Image, ImageOps
    try:
        im = Image.open(io.BytesIO(data))
        im.load()
        im = ImageOps.exif_transpose(im)
        alpha = im.mode in ("RGBA", "LA", "PA") or "transparency" in im.info
        im = im.convert("RGBA" if alpha else "RGB")
    except Exception as e:
        raise UnreadableImage(type(e).__name__) from None
    im.info = {}
    buf = io.BytesIO()
    if alpha:
        im.save(buf, format="PNG")
        return buf.getvalue(), "image/png"
    im.save(buf, format="JPEG", quality=JPEG_QUALITY)
    return buf.getvalue(), "image/jpeg"


def strip_metadata(data: bytes) -> tuple[bytes, str]:
    if data.startswith(_PNG_SIG):
        try:
            chunks = list(_png_chunks(data))
            if not any(kind == b"eXIf" for kind, _ in chunks):
                out = _PNG_SIG + b"".join(c for kind, c in chunks if kind in _PNG_KEEP)
                return out, "image/png"
        except ValueError:
            pass
    elif is_clean(data):
        return data, "image/jpeg"
    out, mime = _rebuild(data)
    if not is_clean(out):
        raise UnreadableImage("метаданные остались после пересборки")
    return out, mime


def clean_data_url(url: str) -> str:
    m = _DATA_URL.match(url or "")
    if not m:
        raise UnreadableImage("не data-URL картинки")
    try:
        data = base64.b64decode(url[m.end():], validate=False)
    except (binascii.Error, ValueError):
        raise UnreadableImage("base64 не разобрался") from None
    if is_clean(data):
        return url
    out, mime = strip_metadata(data)
    return f"data:{mime};base64,{base64.b64encode(out).decode('ascii')}"


_CACHE_MAX = 24
_cache: "OrderedDict[bytes, str | None]" = OrderedDict()
_cache_lock = threading.Lock()


def _clean_cached(url: str) -> str:
    key = hashlib.blake2b(url.encode("utf-8", "replace"), digest_size=16).digest()
    with _cache_lock:
        if key in _cache:
            _cache.move_to_end(key)
            return _cache[key] or url
    out = clean_data_url(url)
    with _cache_lock:
        _cache[key] = None if out is url else out
        while len(_cache) > _CACHE_MAX:
            _cache.popitem(last=False)
    return out


def clean_messages(messages: list) -> list:
    out = messages
    for i, m in enumerate(messages):
        content = m.get("content") if isinstance(m, dict) else None
        if not isinstance(content, list):
            continue
        parts = None
        for j, part in enumerate(content):
            if not isinstance(part, dict) or part.get("type") != "image_url":
                continue
            holder = part.get("image_url")
            url = holder.get("url") if isinstance(holder, dict) else holder
            if isinstance(url, str) and re.match(r"https?://", url, re.I):
                continue
            try:
                new_url = _clean_cached(url if isinstance(url, str) else "")
                if new_url is url:
                    continue
                new = {**part, "image_url": ({**holder, "url": new_url}
                                             if isinstance(holder, dict) else {"url": new_url})}
            except UnreadableImage as e:
                print(f"[image] картинка не отправлена: {e}")
                new = {"type": "text", "text": UNREADABLE_NOTE}
            if parts is None:
                parts = list(content)
            parts[j] = new
        if parts is not None:
            if out is messages:
                out = list(messages)
            out[i] = {**m, "content": parts}
    return out
