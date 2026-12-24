from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import threading
import time
import uuid
from dataclasses import dataclass
from pathlib import Path

ROOMS_DIR = "rooms"
SERVICE_DIR = ".room"

DOCUMENT_EXTS = (".pdf", ".docx")
IMAGE_EXTS = (".png", ".jpg", ".jpeg", ".webp", ".gif", ".bmp")
BINARY_EXTS = frozenset((
    *IMAGE_EXTS, *DOCUMENT_EXTS,
    ".ico", ".tif", ".tiff", ".heic", ".avif", ".psd",
    ".doc", ".xls", ".xlsx", ".ppt", ".pptx", ".odt", ".ods", ".odp", ".epub",
    ".mp3", ".wav", ".ogg", ".flac", ".m4a", ".aac", ".opus",
    ".mp4", ".mkv", ".avi", ".mov", ".webm", ".wmv",
    ".zip", ".7z", ".rar", ".gz", ".tar", ".bz2", ".xz", ".iso",
    ".exe", ".dll", ".msi", ".lnk", ".sys", ".com", ".scr", ".bin", ".so", ".dylib",
    ".pyc", ".class", ".jar", ".apk", ".wasm",
    ".ttf", ".otf", ".woff", ".woff2",
    ".db", ".sqlite", ".gguf", ".safetensors", ".ckpt", ".pt", ".onnx", ".maid",
))

MAX_WRITE_CHARS = 200_000
MAX_READ_BYTES = 5 * 1024 * 1024
MAX_IMAGE_BYTES = 12 * 1024 * 1024
READ_CHUNK_CHARS = 12_000
MAX_LIST_ENTRIES = 200
MAX_PATH_CHARS = 200
MAX_DEPTH = 6
MAX_CHANGES = 200
TRASH_DAYS = 30

OWNER_SELF = "self"
OWNER_USER = "user"

_RESERVED = {"con", "prn", "aux", "nul", *(f"com{i}" for i in range(1, 10)),
             *(f"lpt{i}" for i in range(1, 10))}
_BAD_CHARS = re.compile(r'[<>:"|?*\x00-\x1f]')
_ID_RX = re.compile(r"^[A-Za-z0-9_~.\-]{1,80}$")
_lock = threading.RLock()


class RoomError(ValueError):
    pass


@dataclass
class Change:
    id: str
    op: str
    path: str
    owner: str
    at: float

    def as_dict(self) -> dict:
        return {"id": self.id, "op": self.op, "path": self.path, "owner": self.owner,
                "at": self.at}


def _safe_id(character_id: str) -> str:
    cid = str(character_id or "").strip()
    if _ID_RX.match(cid) and cid not in (".", ".."):
        return cid
    return "c_" + hashlib.sha1(cid.encode("utf-8")).hexdigest()[:16]


def room_dir(character_id: str, project_root: Path | None = None) -> Path:
    if project_root is None:
        import app_paths
        project_root = Path(app_paths.PROJECT_ROOT)
    return Path(project_root) / ROOMS_DIR / _safe_id(character_id)


def ensure_room(character_id: str, project_root: Path | None = None) -> Path:
    room = room_dir(character_id, project_root)
    room.mkdir(parents=True, exist_ok=True)
    return room


def norm_rel(rel) -> str:
    raw = str(rel or "").strip().replace("\\", "/")
    while raw.startswith("./"):
        raw = raw[2:]
    raw = raw.rstrip("/")
    if raw in ("", "."):
        return ""
    if len(raw) > MAX_PATH_CHARS:
        raise RoomError("путь слишком длинный")
    if raw.startswith("/") or re.match(r"^[A-Za-z]:", raw):
        raise RoomError("путь должен быть внутри твоей комнаты — без диска и "
                        "без начала от корня")
    parts = [p for p in raw.split("/")]
    if len(parts) > MAX_DEPTH:
        raise RoomError(f"слишком глубоко: не больше {MAX_DEPTH} уровней папок")
    for part in parts:
        if part in ("", ".", ".."):
            raise RoomError("в пути не должно быть «..» и пустых частей — файлы "
                            "только внутри твоей комнаты")
        if part.startswith("."):
            raise RoomError("имена с точки в начале — служебные, их не трогаем")
        if _BAD_CHARS.search(part):
            raise RoomError(f"в имени «{part}» недопустимый символ "
                            "(нельзя < > : \" | ? *)")
        if part != part.rstrip(". "):
            raise RoomError(f"имя «{part}» не должно кончаться точкой или пробелом")
        if part.split(".")[0].lower() in _RESERVED:
            raise RoomError(f"имя «{part}» занято системой — выбери другое")
    return "/".join(parts)


def resolve(room: Path, rel) -> tuple[Path, str]:
    rel_n = norm_rel(rel)
    target = room.joinpath(*rel_n.split("/")) if rel_n else room
    root_real = os.path.normcase(os.path.realpath(room))
    real = os.path.normcase(os.path.realpath(target))
    if real != root_real and not real.startswith(root_real + os.sep):
        raise RoomError("этот путь ведёт за пределы твоей комнаты")
    return target, rel_n


def _service(room: Path) -> Path:
    return room / SERVICE_DIR


def _index_path(room: Path) -> Path:
    return _service(room) / "index.json"


def _load_index(room: Path) -> dict:
    try:
        data = json.loads(_index_path(room).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        data = {}
    if not isinstance(data, dict):
        data = {}
    data.setdefault("files", {})
    data.setdefault("seen", [])
    data.setdefault("changes", [])
    return data


def _save_index(room: Path, data: dict) -> None:
    svc = _service(room)
    svc.mkdir(parents=True, exist_ok=True)
    tmp = svc / "index.json.tmp"
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    os.replace(tmp, _index_path(room))


def file_hash(path: Path) -> str:
    h = hashlib.sha1()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(65536), b""):
            h.update(block)
    return h.hexdigest()


def owner_of(room: Path, rel: str) -> str:
    return OWNER_SELF if norm_rel(rel) in _load_index(room)["files"] else OWNER_USER


def origin_of(room: Path, rel: str) -> str:
    return str((_load_index(room)["files"].get(norm_rel(rel)) or {}).get("origin") or "")


def _record(room: Path, data: dict, op: str, rel: str, owner: str, *,
            change_id: str = "", **extra) -> Change:
    ch = Change(id=change_id or uuid.uuid4().hex[:12], op=op, path=rel, owner=owner,
                at=time.time())
    data["changes"].append({**ch.as_dict(), **extra})
    _prune(room, data)
    _save_index(room, data)
    return ch


def _prune(room: Path, data: dict) -> None:
    now = time.time()
    keep, drop = [], []
    changes = data["changes"]
    for i, c in enumerate(changes):
        too_many = len(changes) - i > MAX_CHANGES
        too_old = now - float(c.get("at") or 0) > TRASH_DAYS * 86400
        (drop if (too_many or too_old) else keep).append(c)
    for c in drop:
        for key in ("backup", "trash"):
            name = c.get(key)
            if name:
                try:
                    (_service(room) / ("history" if key == "backup" else "trash")
                     / name).unlink()
                except OSError:
                    pass
    data["changes"] = keep


def _backup(room: Path, target: Path, change_id: str) -> str:
    hist = _service(room) / "history"
    hist.mkdir(parents=True, exist_ok=True)
    name = f"{change_id}{target.suffix}"
    shutil.copy2(target, hist / name)
    return name


def _decode(raw: bytes) -> str:
    for enc in ("utf-8-sig", "utf-8", "cp1251"):
        try:
            text = raw.decode(enc)
            break
        except UnicodeDecodeError:
            continue
    else:
        text = raw.decode("utf-8", errors="replace")
    return text.replace("\r\n", "\n").replace("\r", "\n")


def _write_text(target: Path, text: str, *, crlf: bool) -> None:
    text = text.replace("\r\n", "\n")
    if crlf:
        text = text.replace("\n", "\r\n")
    tmp = target.with_name(target.name + ".tmp~")
    tmp.write_text(text, encoding="utf-8", newline="")
    os.replace(tmp, target)


def _has_crlf(target: Path) -> bool:
    try:
        with open(target, "rb") as f:
            return b"\r\n" in f.read(65536)
    except OSError:
        return False


def _size_text(n: int) -> str:
    if n < 1024:
        return f"{n} Б"
    if n < 1024 * 1024:
        return f"{n / 1024:.0f} КБ"
    return f"{n / 1024 / 1024:.1f} МБ"


def list_dir(room: Path, rel="") -> dict:
    with _lock:
        target, rel_n = resolve(room, rel)
        if not target.exists():
            if not rel_n:
                return {"path": "", "entries": [], "more": 0}
            raise RoomError(f"папки «{rel_n}» в комнате нет")
        if not target.is_dir():
            raise RoomError(f"«{rel_n}» — файл, а не папка: его читают read_file")
        data = _load_index(room)
        seen = set(data["seen"])
        entries = []
        for item in sorted(target.iterdir(), key=lambda p: (p.is_file(), p.name.lower())):
            if item.name.startswith("."):
                continue
            sub = f"{rel_n}/{item.name}" if rel_n else item.name
            try:
                st = item.stat()
            except OSError:
                continue
            if item.is_dir():
                count = sum(1 for x in item.iterdir() if not x.name.startswith("."))
                entries.append({"name": item.name, "kind": "dir", "count": count,
                                "mtime": st.st_mtime})
            else:
                own = OWNER_SELF if sub in data["files"] else OWNER_USER
                entries.append({"name": item.name, "kind": "file", "size": st.st_size,
                                "mtime": st.st_mtime, "owner": own,
                                "new": own == OWNER_USER and sub not in seen})
        more = max(0, len(entries) - MAX_LIST_ENTRIES)
        return {"path": rel_n, "entries": entries[:MAX_LIST_ENTRIES], "more": more}


def all_files(room: Path) -> list[str]:
    out: list[str] = []
    if not room.exists():
        return out
    for base, dirs, files in os.walk(room):
        dirs[:] = sorted(d for d in dirs if not d.startswith("."))
        for name in sorted(files):
            if name.startswith("."):
                continue
            out.append(Path(base, name).relative_to(room).as_posix())
    return out


def unseen_user_files(room: Path) -> list[str]:
    with _lock:
        data = _load_index(room)
        seen = set(data["seen"])
        return [f for f in all_files(room) if f not in data["files"] and f not in seen]


def mark_seen(room: Path, rels) -> None:
    with _lock:
        data = _load_index(room)
        existing = set(all_files(room))
        merged = [r for r in dict.fromkeys(list(data["seen"]) + [norm_rel(r) for r in rels])
                  if r in existing]
        if merged != data["seen"]:
            data["seen"] = merged
            _save_index(room, data)


def read_file(room: Path, rel, start: int = 0) -> dict:
    with _lock:
        target, rel_n = resolve(room, rel)
        if not rel_n:
            raise RoomError("укажи путь к файлу (список комнаты — list_files)")
        if not target.exists():
            raise RoomError(f"файла «{rel_n}» в комнате нет (что есть — list_files)")
        if target.is_dir():
            raise RoomError(f"«{rel_n}» — папка: её содержимое показывает list_files")
        data = _load_index(room)
        size = target.stat().st_size
        info = {"path": rel_n, "size": size, "hash": file_hash(target),
                "owner": OWNER_SELF if rel_n in data["files"] else OWNER_USER,
                "origin": str((data["files"].get(rel_n) or {}).get("origin") or ""),
                "source": str((data["files"].get(rel_n) or {}).get("source") or "")}
        ext = target.suffix.lower()
        if ext in IMAGE_EXTS:
            if size > MAX_IMAGE_BYTES:
                return {**info, "kind": "other",
                        "reason": f"картинка слишком большая ({_size_text(size)})"}
            return {**info, "kind": "image", "data": target.read_bytes()}
        pages = 0
        if ext in DOCUMENT_EXTS:
            from services.documents import DocumentError, parse_document
            try:
                text, meta = parse_document(target)
            except DocumentError as e:
                return {**info, "kind": "other", "reason": str(e)}
            pages = int((meta or {}).get("pages") or 0)
        else:
            if size > MAX_READ_BYTES:
                return {**info, "kind": "other",
                        "reason": f"файл слишком большой для чтения ({_size_text(size)})"}
            raw = target.read_bytes()
            if b"\x00" in raw[:8192]:
                return {**info, "kind": "other",
                        "reason": f"это не текст ({ext or 'без расширения'}, "
                                  f"{_size_text(size)}) — прочитать не могу"}
            text = _decode(raw)
        total = len(text)
        start = max(0, min(int(start or 0), total))
        end = min(total, start + READ_CHUNK_CHARS)
        return {**info, "kind": "text", "text": text[start:end], "start": start,
                "end": end, "total": total, "pages": pages}


def read_text(room: Path, rel) -> str:
    target, rel_n = resolve(room, rel)
    if not target.is_file():
        raise RoomError(f"файла «{rel_n}» в комнате нет")
    if target.stat().st_size > MAX_READ_BYTES:
        raise RoomError("файл слишком большой для правки")
    raw = target.read_bytes()
    if b"\x00" in raw[:8192]:
        raise RoomError("это не текстовый файл — править его нельзя")
    return _decode(raw)


def _check_writable_name(rel_n: str) -> None:
    ext = Path(rel_n).suffix.lower()
    if ext in BINARY_EXTS:
        hint = (" Рисунок можно сделать файлом .svg, арт с danbooru сохраняет "
                "save_image" if ext in IMAGE_EXTS else
                " Текст документа — файлом .md или .txt" if ext in (*DOCUMENT_EXTS, ".doc", ".odt")
                else "")
        raise RoomError(f"«{ext}» — не текстовый формат: текстом такой файл не "
                        f"сделать{'.' + hint if hint else ''}")


SVG_NS = "http://www.w3.org/2000/svg"
_XHTML_NS = "http://www.w3.org/1999/xhtml"
_SVG_BAD_TAGS = frozenset({
    "script", "foreignobject", "iframe", "embed", "object", "link", "meta", "base",
    "handler", "listener", "audio", "video", "source", "form", "input", "button",
    "textarea"})
_SVG_ANIMATION = frozenset({"animate", "set", "animatetransform", "animatemotion"})
_SVG_DATA_IMAGE = re.compile(r"data:image/(png|jpeg|gif|webp);base64,[a-z0-9+/=\s]*",
                             re.IGNORECASE)
_SVG_URL = re.compile(r"url\s*\(\s*([^)]*)\)", re.IGNORECASE)
_SVG_PI = re.compile(r"<\?(?!xml[\s?])", re.IGNORECASE)
_SVG_HINT = ("В рисунке .svg нельзя: скрипты, обработчики событий (onload, onclick…), "
             "foreignObject, ссылки наружу и подгрузку чужих файлов — только сам рисунок.")


def _svg_local(name: str) -> tuple[str, str]:
    if name.startswith("{"):
        ns, _, local = name[1:].partition("}")
        return ns, local.lower()
    return "", name.lower()


def _svg_css_problem(css: str) -> str:
    low = css.lower()
    if "\\" in css:
        return "обратная косая черта в стилях"
    if "@import" in low:
        return "@import в стилях"
    if "expression(" in low or "javascript:" in low:
        return "исполняемое в стилях"
    for m in _SVG_URL.finditer(css):
        if not m.group(1).strip().strip("\"'").strip().startswith("#"):
            return "url(…) на внешний файл (можно только url(#id) внутри рисунка)"
    return ""


def check_svg(text: str) -> None:
    import xml.etree.ElementTree as ET
    raw = str(text or "")
    low = raw.lower()
    if "<!doctype" in low or "<!entity" in low:
        raise RoomError("в .svg не нужна строка <!DOCTYPE …> и объявления <!ENTITY …> — "
                        "убери их, начни сразу с <svg …>")
    if _SVG_PI.search(raw):
        raise RoomError("в .svg нельзя инструкции вида <?…?> (кроме первой строки "
                        "<?xml …?>). " + _SVG_HINT)
    if raw[:1].isspace() and raw.lstrip().startswith("<?xml"):
        raise RoomError("перед строкой <?xml …?> не должно быть пробелов и пустых строк")
    try:
        root = ET.fromstring(raw.encode("utf-8"))
    except ET.ParseError as e:
        line, col = getattr(e, "position", (0, 0))
        raise RoomError(f"это не разбирается как .svg (ошибка разметки: строка {line}, "
                        f"позиция {col}) — проверь, что все теги закрыты, а знаки & и < "
                        "в тексте записаны как &amp; и &lt;")
    if _svg_local(root.tag) != (SVG_NS, "svg"):
        raise RoomError('файл .svg должен начинаться с тега '
                        '<svg xmlns="http://www.w3.org/2000/svg" …>')
    for el in root.iter():
        if not isinstance(el.tag, str):
            continue
        ns, tag = _svg_local(el.tag)
        if ns == _XHTML_NS or tag in _SVG_BAD_TAGS:
            shown = el.tag.rpartition("}")[2]
            raise RoomError(f"тег <{shown}> в рисунке не разрешён. " + _SVG_HINT)
        if tag == "style":
            problem = _svg_css_problem("".join(el.itertext()))
            if problem:
                raise RoomError(f"в <style> — {problem}. " + _SVG_HINT)
        for name, value in el.attrib.items():
            _, attr = _svg_local(name)
            val = str(value or "").strip()
            squeezed = re.sub(r"[\s\x00-\x1f]+", "", val).lower()
            if attr.startswith("on"):
                raise RoomError(f"обработчик события {attr} в рисунке не разрешён. " + _SVG_HINT)
            if attr == "base":
                raise RoomError("атрибут xml:base в рисунке не разрешён. " + _SVG_HINT)
            if "javascript:" in squeezed or "vbscript:" in squeezed:
                raise RoomError(f"в {attr} — исполняемая ссылка. " + _SVG_HINT)
            if attr in ("href", "src"):
                inner = val.startswith("#")
                link = tag == "a" and squeezed.startswith(("http://", "https://", "mailto:"))
                picture = tag == "image" and _SVG_DATA_IMAGE.fullmatch(val) is not None
                if not (inner or link or picture):
                    raise RoomError(
                        f"<{tag} {attr}=…> ссылается наружу. Можно: «#id» внутри рисунка, "
                        "адрес http(s) у ссылки <a>, картинку data:image/png;base64 у "
                        "<image>. " + _SVG_HINT)
            elif attr == "attributename" and tag in _SVG_ANIMATION:
                if val.lower().split(":")[-1] in ("href", "src") or val.lower().startswith("on"):
                    raise RoomError("анимация не может менять ссылки и обработчики. " + _SVG_HINT)
            else:
                problem = _svg_css_problem(val) if (attr == "style" or "(" in val) else ""
                if problem:
                    raise RoomError(f"в {attr} — {problem}. " + _SVG_HINT)


def _check_content(rel_n: str, text: str) -> None:
    if Path(rel_n).suffix.lower() == ".svg":
        check_svg(text)


def write_file(room: Path, rel, content: str, *, origin: str = "") -> Change:
    text = str(content if content is not None else "")
    if len(text) > MAX_WRITE_CHARS:
        raise RoomError(f"слишком длинно ({len(text)} символов, максимум "
                        f"{MAX_WRITE_CHARS}) — раздели на несколько файлов")
    with _lock:
        target, rel_n = resolve(room, rel)
        if not rel_n:
            raise RoomError("укажи имя файла")
        _check_writable_name(rel_n)
        _check_content(rel_n, text)
        if target.is_dir():
            raise RoomError(f"«{rel_n}» — папка, а не файл")
        data = _load_index(room)
        existed = target.exists()
        owner = (OWNER_SELF if rel_n in data["files"] else OWNER_USER) if existed else OWNER_SELF
        change_id = uuid.uuid4().hex[:12]
        extra = {}
        crlf = existed and _has_crlf(target)
        if existed:
            extra["backup"] = _backup(room, target, change_id)
        target.parent.mkdir(parents=True, exist_ok=True)
        resolve(room, rel_n)
        _write_text(target, text, crlf=crlf)
        new_hash = file_hash(target)
        if owner == OWNER_SELF:
            entry = dict(data["files"].get(rel_n) or {})
            entry.update({"hash": new_hash, "at": time.time()})
            if origin or not existed:
                entry["origin"] = origin or ""
            data["files"][rel_n] = entry
        return _record(room, data, "overwrite" if existed else "create", rel_n, owner,
                       change_id=change_id, hash=new_hash, **extra)


_IMAGE_FORMAT_EXT = {"PNG": ".png", "JPEG": ".jpg", "MPO": ".jpg", "WEBP": ".webp",
                     "GIF": ".gif", "BMP": ".bmp"}


def safe_stem(text, cap: int = 60) -> str:
    clean = _BAD_CHARS.sub("_", str(text or "")).replace("/", "_").replace("\\", "_")
    return clean[:cap].strip(" ._")


def image_info(data: bytes) -> tuple[str, int, int]:
    import io

    from PIL import Image
    try:
        with Image.open(io.BytesIO(data)) as im:
            fmt, (width, height) = str(im.format or ""), im.size
            im.verify()
    except Exception:
        raise RoomError("файл не открывается как картинка") from None
    ext = _IMAGE_FORMAT_EXT.get(fmt)
    if not ext:
        raise RoomError(f"картинки формата {fmt or '?'} в комнате не хранятся")
    return ext, width, height


def find_source(room: Path, source: str) -> str:
    if not source:
        return ""
    with _lock:
        for rel, entry in _load_index(room)["files"].items():
            if (entry or {}).get("source") == source and (room / rel).is_file():
                return rel
    return ""


def _image_name(room: Path, rel, stem: str, ext: str) -> str:
    rel_n = norm_rel(rel)
    folder = (not rel_n or str(rel).strip().replace("\\", "/").endswith("/")
              or resolve(room, rel_n)[0].is_dir())
    if folder:
        base = f"{rel_n}/{stem}" if rel_n else stem
    else:
        base, given = rel_n, Path(rel_n).suffix
        if given.lower() in (*IMAGE_EXTS, ".avif"):
            base = rel_n[:-len(given)]
            if given.lower() == ".jpeg" and ext == ".jpg":
                ext = given
    for n in range(1, 1000):
        name = norm_rel(f"{base}{ext}" if n == 1 else f"{base} ({n}){ext}")
        if not resolve(room, name)[0].exists():
            return name
    raise RoomError(f"картинок с именем «{base}» уже слишком много — назови иначе")


def save_image(room: Path, rel, data: bytes, *, stem: str = "картинка",
               source: str = "") -> Change:
    if len(data) > MAX_IMAGE_BYTES:
        raise RoomError(f"картинка слишком большая ({_size_text(len(data))}, максимум "
                        f"{_size_text(MAX_IMAGE_BYTES)})")
    ext, _, _ = image_info(data)
    with _lock:
        rel_n = _image_name(room, rel, safe_stem(stem) or "картинка", ext)
        target, _ = resolve(room, rel_n)
        target.parent.mkdir(parents=True, exist_ok=True)
        resolve(room, rel_n)
        tmp = target.with_name(target.name + ".tmp~")
        try:
            tmp.write_bytes(data)
            os.replace(tmp, target)
        except OSError:
            tmp.unlink(missing_ok=True)
            raise
        index = _load_index(room)
        new_hash = file_hash(target)
        index["files"][rel_n] = {"hash": new_hash, "at": time.time(), "origin": "web",
                                 "source": str(source or "")}
        return _record(room, index, "create", rel_n, OWNER_SELF, hash=new_hash)


def edit_file(room: Path, rel, old: str, new: str, *, replace_all: bool = False,
              origin: str = "") -> tuple[Change, int]:
    old = str(old or "").replace("\r\n", "\n")
    new = str(new if new is not None else "").replace("\r\n", "\n")
    if not old:
        raise RoomError("old — что заменить — не должно быть пустым")
    if old == new:
        raise RoomError("old и new совпадают — менять нечего")
    with _lock:
        target, rel_n = resolve(room, rel)
        text = read_text(room, rel_n)
        count = text.count(old)
        if count == 0:
            raise RoomError("такой строки в файле нет. Она должна совпасть дословно, "
                            "с пробелами и переносами — перечитай файл и возьми точный "
                            "кусок")
        if count > 1 and not replace_all:
            raise RoomError(f"строка встречается {count} раз(а) — возьми кусок "
                            "подлиннее, чтобы он был единственным, или передай "
                            "replace_all: true")
        updated = text.replace(old, new) if replace_all else text.replace(old, new, 1)
        if len(updated) > MAX_WRITE_CHARS:
            raise RoomError("после правки файл стал бы слишком большим")
        _check_writable_name(rel_n)
        _check_content(rel_n, updated)
        data = _load_index(room)
        owner = OWNER_SELF if rel_n in data["files"] else OWNER_USER
        change_id = uuid.uuid4().hex[:12]
        crlf = _has_crlf(target)
        backup = _backup(room, target, change_id)
        _write_text(target, updated, crlf=crlf)
        new_hash = file_hash(target)
        if owner == OWNER_SELF:
            entry = dict(data["files"].get(rel_n) or {})
            entry.update({"hash": new_hash, "at": time.time()})
            if origin:
                entry["origin"] = origin
            data["files"][rel_n] = entry
        ch = _record(room, data, "edit", rel_n, owner, change_id=change_id,
                     hash=new_hash, backup=backup)
        return ch, (count if replace_all else 1)


def delete_file(room: Path, rel) -> Change:
    with _lock:
        target, rel_n = resolve(room, rel)
        if not rel_n:
            raise RoomError("укажи путь к файлу")
        if not target.exists():
            raise RoomError(f"файла «{rel_n}» в комнате нет")
        if target.is_dir():
            raise RoomError(f"«{rel_n}» — папка; убирать можно только файлы")
        data = _load_index(room)
        owner = OWNER_SELF if rel_n in data["files"] else OWNER_USER
        change_id = uuid.uuid4().hex[:12]
        trash = _service(room) / "trash"
        trash.mkdir(parents=True, exist_ok=True)
        name = f"{change_id}{target.suffix}"
        shutil.move(str(target), str(trash / name))
        entry = data["files"].pop(rel_n, None)
        data["seen"] = [s for s in data["seen"] if s != rel_n]
        parent = target.parent
        while parent != room:
            try:
                parent.rmdir()
            except OSError:
                break
            parent = parent.parent
        return _record(room, data, "delete", rel_n, owner, change_id=change_id,
                       trash=name, entry=entry or None)


def changes(room: Path, limit: int = 20) -> list[dict]:
    data = _load_index(room)
    return [{k: c[k] for k in ("id", "op", "path", "owner", "at") if k in c}
            | {"undone": bool(c.get("undone"))}
            for c in reversed(data["changes"][-limit:])]


def undo(room: Path, change_id: str) -> str:
    with _lock:
        data = _load_index(room)
        ch = next((c for c in data["changes"] if c.get("id") == change_id), None)
        if ch is None:
            raise RoomError("это изменение уже не найти — оно слишком старое")
        if ch.get("undone"):
            raise RoomError("это изменение уже возвращено")
        rel_n = ch["path"]
        target, _ = resolve(room, rel_n)
        svc = _service(room)
        op = ch["op"]
        if op == "delete":
            src = svc / "trash" / str(ch.get("trash") or "")
            if not src.is_file():
                raise RoomError("в корзине этого файла уже нет")
            if target.exists():
                raise RoomError(f"на месте «{rel_n}» уже лежит другой файл")
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(str(src), str(target))
            if ch.get("entry"):
                data["files"][rel_n] = ch["entry"]
            done = f"файл «{rel_n}» возвращён из корзины"
        else:
            if not target.is_file():
                raise RoomError(f"файла «{rel_n}» уже нет на месте")
            if ch.get("hash") and file_hash(target) != ch["hash"]:
                raise RoomError(f"«{rel_n}» менялся после этого изменения — "
                                "вернуть прежнее автоматически нельзя")
            if op == "create":
                trash = svc / "trash"
                trash.mkdir(parents=True, exist_ok=True)
                shutil.move(str(target), str(trash / f"{ch['id']}-undo{target.suffix}"))
                data["files"].pop(rel_n, None)
                done = f"файл «{rel_n}» убран"
            else:
                src = svc / "history" / str(ch.get("backup") or "")
                if not src.is_file():
                    raise RoomError("прежней версии уже нет")
                shutil.copy2(src, target)
                if rel_n in data["files"]:
                    data["files"][rel_n]["hash"] = file_hash(target)
                done = f"файлу «{rel_n}» возвращена прежняя версия"
        ch["undone"] = True
        _save_index(room, data)
        return done


def _trash_files(room: Path) -> list[os.DirEntry]:
    trash = _service(room) / "trash"
    root_real = os.path.normcase(os.path.realpath(room))
    real = os.path.normcase(os.path.realpath(trash))
    if not real.startswith(root_real + os.sep):
        return []
    try:
        with os.scandir(trash) as it:
            return [e for e in it if not e.is_dir(follow_symlinks=False)]
    except OSError:
        return []


def trash_info(room: Path) -> dict:
    files = size = 0
    for entry in _trash_files(room):
        try:
            size += entry.stat(follow_symlinks=False).st_size
        except OSError:
            continue
        files += 1
    return {"files": files, "bytes": size}


def empty_trash(room: Path) -> dict:
    with _lock:
        removed = size = left = 0
        for entry in _trash_files(room):
            try:
                n = entry.stat(follow_symlinks=False).st_size
                os.unlink(entry.path)
            except OSError:
                left += 1
                continue
            removed += 1
            size += n
        return {"removed": removed, "bytes": size, "left": left}
