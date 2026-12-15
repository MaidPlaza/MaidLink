from __future__ import annotations

import hashlib
import json
import time
from dataclasses import dataclass, field
from pathlib import Path

SUPPORTED_EXTS = (".txt", ".md", ".pdf", ".docx")
MAX_FILE_MB = 20
SMALL_DOC_TOKENS = 12000
CHUNK_TOKENS = 1500
CHUNK_OVERLAP_TOKENS = 200
RAG_TOP_K = 3
HEAD_CHARS = 600


@dataclass
class DocAttachment:
    name: str
    path: str
    mode: str
    tokens: int
    pages: int = 0
    text: str = ""
    chunks: list = field(default_factory=list)
    created_at: float = field(default_factory=time.time)

    @property
    def head(self) -> str:
        src = self.text or (self.chunks[0]["text"] if self.chunks else "")
        return src[:HEAD_CHARS]


class DocumentError(ValueError):
    pass


def _read_text_file(p: Path) -> str:
    raw = p.read_bytes()
    for enc in ("utf-8", "cp1251"):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8", errors="replace")


_W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
_M = "{http://schemas.openxmlformats.org/officeDocument/2006/math}"
_MC_FALLBACK = "{http://schemas.openxmlformats.org/markup-compatibility/2006}Fallback"
_APP_PAGES = ("{http://schemas.openxmlformats.org/officeDocument/2006/"
              "extended-properties}Pages")
_DOCX_STRICT = (
    (b"http://purl.oclc.org/ooxml/wordprocessingml/main",
     b"http://schemas.openxmlformats.org/wordprocessingml/2006/main"),
    (b"http://purl.oclc.org/ooxml/officeDocument/math",
     b"http://schemas.openxmlformats.org/officeDocument/2006/math"),
    (b"http://purl.oclc.org/ooxml/officeDocument/extendedProperties",
     b"http://schemas.openxmlformats.org/officeDocument/2006/extended-properties"),
)
_DOCX_MAIN_MAX = 32 * 1024 * 1024
_DOCX_PART_MAX = 16 * 1024 * 1024
_DOCX_SKIP = frozenset({_W + "pPr", _W + "rPr", _W + "del", _W + "moveFrom", _MC_FALLBACK})
_DOCX_WRAPPERS = frozenset({_W + "ins", _W + "moveTo", _W + "customXml", _W + "smartTag"})
_RU_LETTERS = "абвгдежзиклмнопрстуфхцчшщэюя"
_ROMAN = ((1000, "m"), (900, "cm"), (500, "d"), (400, "cd"), (100, "c"), (90, "xc"),
          (50, "l"), (40, "xl"), (10, "x"), (9, "ix"), (5, "v"), (4, "iv"), (1, "i"))


def _docx_xml(z, name: str, limit: int = _DOCX_PART_MAX):
    import xml.etree.ElementTree as ET
    try:
        info = z.getinfo(name)
    except KeyError:
        return None
    if info.file_size > limit:
        raise DocumentError("Документ Word слишком большой внутри — не возьмусь.")
    raw = z.read(info)
    probe = raw
    if raw[:2] in (b"\xff\xfe", b"\xfe\xff"):
        probe = raw.decode("utf-16", "replace").encode("utf-8")
    if b"<!DOCTYPE" in probe or b"<!ENTITY" in probe:
        raise DocumentError("Документ Word устроен необычно — читать не возьмусь.")
    for strict, usual in _DOCX_STRICT:
        raw = raw.replace(strict, usual)
    return ET.fromstring(raw)


def _wval(el) -> str:
    return (el.get(_W + "val") or "") if el is not None else ""


def _to_int(value, default: int = 0) -> int:
    try:
        return int(str(value).strip())
    except (TypeError, ValueError):
        return default


def _docx_numpr(ppr):
    num = ppr.find(_W + "numPr") if ppr is not None else None
    if num is None:
        return None
    lvl = num.find(_W + "ilvl")
    return _wval(num.find(_W + "numId")), (_to_int(_wval(lvl), -1) if lvl is not None else -1)


def _num_text(n: int, fmt: str) -> str:
    if fmt in ("lowerLetter", "upperLetter", "russianLower", "russianUpper"):
        abc = _RU_LETTERS if fmt.startswith("russian") else "abcdefghijklmnopqrstuvwxyz"
        s = ""
        while n > 0:
            n, r = divmod(n - 1, len(abc))
            s = abc[r] + s
        return s.upper() if fmt.endswith("Upper") or fmt == "upperLetter" else s
    if fmt in ("lowerRoman", "upperRoman") and 0 < n < 4000:
        s = ""
        for value, mark in _ROMAN:
            while n >= value:
                s += mark
                n -= value
        return s.upper() if fmt == "upperRoman" else s
    return str(n)


class _DocxContext:
    def __init__(self, z, folder: str):
        self.styles: dict[str, dict] = {}
        self.nums: dict[str, tuple] = {}
        self.style_level: dict[tuple, int] = {}
        self.counters: dict[str, dict] = {}
        self.started: set[str] = set()
        self.footnotes: list[str] = []
        self.endnotes: list[str] = []
        self._load_styles(_docx_xml(z, folder + "styles.xml"))
        self._load_numbering(_docx_xml(z, folder + "numbering.xml"))

    def _load_styles(self, root) -> None:
        import re
        if root is None:
            return
        raw = {}
        for st in root.findall(_W + "style"):
            name = _wval(st.find(_W + "name")).strip().lower()
            m = re.fullmatch(r"heading ([1-9])", name)
            raw[st.get(_W + "styleId") or ""] = {
                "level": int(m.group(1)) if m else (1 if name == "title" else 0),
                "num": _docx_numpr(st.find(_W + "pPr")),
                "based": _wval(st.find(_W + "basedOn")),
            }
        for sid, st in raw.items():
            level, num, cur = st["level"], st["num"], st
            for _ in range(10):
                if (level and num) or not cur["based"] or cur["based"] not in raw:
                    break
                cur = raw[cur["based"]]
                level = level or cur["level"]
                num = num or cur["num"]
            self.styles[sid] = {"level": level, "num": num}

    def _load_numbering(self, root) -> None:
        if root is None:
            return
        samples = {}
        for a in root.findall(_W + "abstractNum"):
            aid = a.get(_W + "abstractNumId") or ""
            levels = {}
            for lvl in a.findall(_W + "lvl"):
                i = _to_int(lvl.get(_W + "ilvl"))
                levels[i] = (_wval(lvl.find(_W + "numFmt")) or "decimal",
                             _wval(lvl.find(_W + "lvlText")),
                             _to_int(_wval(lvl.find(_W + "start")), 1))
                linked = _wval(lvl.find(_W + "pStyle"))
                if linked:
                    self.style_level[(aid, linked)] = i
            samples[aid] = levels
        for n in root.findall(_W + "num"):
            aid = _wval(n.find(_W + "abstractNumId"))
            if aid not in samples:
                continue
            starts = {}
            for ov in n.findall(_W + "lvlOverride"):
                so = ov.find(_W + "startOverride")
                if so is not None:
                    starts[_to_int(ov.get(_W + "ilvl"))] = _to_int(_wval(so), 1)
            self.nums[n.get(_W + "numId") or ""] = (aid, samples[aid], starts)

    def label(self, num, style_id: str) -> tuple[str, int]:
        import re
        if not num or num[0] in ("", "0"):
            return "", 0
        num_id, ilvl = num
        if num_id not in self.nums:
            return "-", max(ilvl, 0)
        aid, levels, starts = self.nums[num_id]
        if ilvl < 0:
            ilvl = self.style_level.get((aid, style_id), 0)
        if ilvl not in levels:
            return "-", ilvl
        fmt, text, start = levels[ilvl]
        counts = self.counters.setdefault(aid, {})
        if num_id not in self.started:
            self.started.add(num_id)
            for lvl, value in starts.items():
                counts[lvl] = value - 1
        counts[ilvl] = counts.get(ilvl, start - 1) + 1
        for deeper in [k for k in counts if k > ilvl]:
            del counts[deeper]
        if fmt == "none":
            return "", ilvl
        if fmt == "bullet" or not text:
            return "-", ilvl

        def one(m) -> str:
            k = int(m.group(1)) - 1
            k_fmt, _, k_start = levels.get(k, ("decimal", "", 1))
            return _num_text(counts.get(k, k_start), k_fmt)

        return re.sub(r"%([1-9])", one, text).strip(), ilvl


def _docx_inline(node, ctx: _DocxContext, out: list[str]) -> None:
    for ch in node:
        tag = ch.tag
        if tag == _W + "t" or tag == _M + "t":
            out.append(ch.text or "")
        elif tag == _W + "tab":
            out.append("\t")
        elif tag in (_W + "br", _W + "cr"):
            out.append("\n")
        elif tag == _W + "noBreakHyphen":
            out.append("-")
        elif tag == _W + "footnoteReference":
            ctx.footnotes.append(ch.get(_W + "id") or "")
            out.append(f"[{len(ctx.footnotes)}]")
        elif tag == _W + "endnoteReference":
            ctx.endnotes.append(ch.get(_W + "id") or "")
            out.append(f"[к{len(ctx.endnotes)}]")
        elif tag == _W + "p":
            inner: list[str] = []
            _docx_inline(ch, ctx, inner)
            out.append("\n" + "".join(inner) + "\n")
        elif tag not in _DOCX_SKIP:
            _docx_inline(ch, ctx, out)


def _docx_blocks(parent, ctx: _DocxContext, out: list[tuple[str, bool]]) -> None:
    for el in parent:
        tag = el.tag
        if tag == _W + "p":
            ppr = el.find(_W + "pPr")
            style_id = _wval(ppr.find(_W + "pStyle")) if ppr is not None else ""
            style = ctx.styles.get(style_id) or {}
            label, ilvl = ctx.label(_docx_numpr(ppr) or style.get("num"), style_id)
            parts: list[str] = []
            _docx_inline(el, ctx, parts)
            text = "".join(parts).strip()
            if not text:
                continue
            if style.get("level"):
                number = f"{label} " if label and label != "-" else ""
                out.append(("#" * min(style["level"], 6) + " " + number + text, False))
            elif label:
                out.append(("  " * ilvl + label + " " + text, True))
            else:
                out.append((text, False))
        elif tag == _W + "tbl":
            rows = []
            for tr in _docx_children(el, _W + "tr"):
                cells = []
                for tc in _docx_children(tr, _W + "tc"):
                    inner: list[tuple[str, bool]] = []
                    _docx_blocks(tc, ctx, inner)
                    cells.append(" / ".join(" ".join(t.split()) for t, _ in inner))
                if any(cells):
                    rows.append(" | ".join(cells))
            if rows:
                out.append(("\n".join(rows), False))
        elif tag == _W + "sdt":
            content = el.find(_W + "sdtContent")
            if content is not None:
                _docx_blocks(content, ctx, out)
        elif tag in _DOCX_WRAPPERS:
            _docx_blocks(el, ctx, out)


def _docx_children(node, tag: str):
    for ch in node:
        if ch.tag == tag:
            yield ch
        elif ch.tag == _W + "sdt":
            content = ch.find(_W + "sdtContent")
            if content is not None:
                yield from _docx_children(content, tag)
        elif ch.tag in _DOCX_WRAPPERS:
            yield from _docx_children(ch, tag)


def _docx_join(blocks: list[tuple[str, bool]]) -> str:
    out: list[str] = []
    was_list = False
    for text, is_list in blocks:
        if out:
            out.append("\n" if (is_list and was_list) else "\n\n")
        out.append(text)
        was_list = is_list
    return "".join(out)


def _docx_notes(z, name: str, tag: str, ids: list[str], mark: str, ctx: _DocxContext) -> str:
    if not ids:
        return ""
    root = _docx_xml(z, name)
    if root is None:
        return ""
    texts = {}
    for note in root.findall(_W + tag):
        inner: list[tuple[str, bool]] = []
        _docx_blocks(note, ctx, inner)
        texts[note.get(_W + "id") or ""] = " ".join(" ".join(t.split()) for t, _ in inner)
    lines = [f"[{mark}{i}] {texts[nid]}" for i, nid in enumerate(ids, 1) if texts.get(nid)]
    return "\n".join(lines)


def _read_docx(p: Path) -> tuple[str, int]:
    import posixpath
    import zipfile
    with zipfile.ZipFile(p) as z:
        main = "word/document.xml"
        rels = _docx_xml(z, "_rels/.rels")
        for rel in (rels if rels is not None else ()):
            if str(rel.get("Type") or "").endswith("/officeDocument"):
                main = str(rel.get("Target") or main).lstrip("/")
        root = _docx_xml(z, main, _DOCX_MAIN_MAX)
        body = root.find(_W + "body") if root is not None else None
        if root is None or root.tag != _W + "document" or body is None:
            raise DocumentError("Это не документ Word, хотя расширение .docx.")
        folder = posixpath.dirname(main)
        folder = folder + "/" if folder else ""
        ctx = _DocxContext(z, folder)
        blocks: list[tuple[str, bool]] = []
        _docx_blocks(body, ctx, blocks)
        text = _docx_join(blocks)
        foot_ids, end_ids = list(ctx.footnotes), list(ctx.endnotes)
        foot = _docx_notes(z, folder + "footnotes.xml", "footnote", foot_ids, "", ctx)
        end = _docx_notes(z, folder + "endnotes.xml", "endnote", end_ids, "к", ctx)
        if foot:
            text += "\n\nСноски:\n" + foot
        if end:
            text += "\n\nКонцевые сноски:\n" + end
        pages = 0
        app = _docx_xml(z, "docProps/app.xml")
        if app is not None:
            pages = max(0, _to_int(getattr(app.find(_APP_PAGES), "text", None)))
    return text, pages


def parse_document(path: str | Path) -> tuple[str, dict]:
    p = Path(path)
    if not p.exists() or not p.is_file():
        raise DocumentError(f"Файл не найден: {p.name}")
    ext = p.suffix.lower()
    if ext not in SUPPORTED_EXTS:
        raise DocumentError(
            f"Формат {ext or '(без расширения)'} не поддерживается — "
            f"принимаю {', '.join(SUPPORTED_EXTS)}.")
    if p.stat().st_size > MAX_FILE_MB * 1024 * 1024:
        raise DocumentError(f"Файл больше {MAX_FILE_MB} МБ — не возьмусь.")

    if ext in (".txt", ".md"):
        text = _read_text_file(p)
        pages = 0
    elif ext == ".docx":
        try:
            text, pages = _read_docx(p)
        except DocumentError:
            raise
        except Exception:
            raise DocumentError(
                "Документ Word не открывается: файл повреждён, закрыт паролем "
                "или это старый .doc. Пересохраните его как .docx без пароля.")
    else:
        try:
            from pypdf import PdfReader
            reader = PdfReader(str(p))
            pages = len(reader.pages)
            parts = []
            for pg in reader.pages:
                try:
                    parts.append(pg.extract_text() or "")
                except Exception:
                    parts.append("")
            text = "\n\n".join(parts)
        except DocumentError:
            raise
        except Exception as e:
            raise DocumentError(f"Не смогла открыть PDF ({type(e).__name__}).")
    text = text.strip()
    if not text:
        if ext == ".pdf":
            raise DocumentError(
                "В этом PDF нет текстового слоя (похоже, скан) — читать не могу.")
        if ext == ".docx":
            raise DocumentError(
                "В этом документе Word нет текста (возможно, в нём только картинки).")
        raise DocumentError("Файл пустой.")
    return text, {"pages": pages}


def chunk_text(text: str, chunk_tokens: int = CHUNK_TOKENS,
               overlap_tokens: int = CHUNK_OVERLAP_TOKENS) -> list[str]:
    from memory.conversation import estimate_tokens
    paras = [pp for pp in (s.strip() for s in text.split("\n\n")) if pp]
    chunks: list[str] = []
    cur: list[str] = []
    cur_tok = 0
    for para in paras:
        pt = estimate_tokens(para)
        if pt > chunk_tokens:
            step = chunk_tokens * 3
            for i in range(0, len(para), step):
                piece = para[i:i + step]
                if cur:
                    chunks.append("\n\n".join(cur))
                    cur, cur_tok = [], 0
                chunks.append(piece)
            continue
        if cur_tok + pt > chunk_tokens and cur:
            chunks.append("\n\n".join(cur))
            tail = cur[-1]
            from memory.conversation import estimate_tokens as _et
            cur = [tail] if _et(tail) <= overlap_tokens else []
            cur_tok = _et(tail) if cur else 0
        cur.append(para)
        cur_tok += pt
    if cur:
        chunks.append("\n\n".join(cur))
    return chunks


def _cache_path(project_root: Path, digest: str) -> Path:
    return project_root / "runtime_cache" / "documents" / f"{digest}.json"


def attach_document(path: str | Path, *, embed_fn, project_root: Path) -> DocAttachment:
    from memory.conversation import estimate_tokens
    p = Path(path)
    text, meta = parse_document(p)
    tokens = estimate_tokens(text)
    att = DocAttachment(name=p.name, path=str(p), mode="full", tokens=tokens,
                        pages=int(meta.get("pages") or 0))
    if tokens <= SMALL_DOC_TOKENS:
        att.text = text
        return att

    att.mode = "rag"
    digest = hashlib.sha1(text.encode("utf-8", "replace")).hexdigest()[:16]
    cache = _cache_path(project_root, digest)
    if cache.exists():
        try:
            att.chunks = json.loads(cache.read_text(encoding="utf-8"))["chunks"]
            return att
        except Exception:
            pass
    chunks = chunk_text(text)
    out = []
    for c in chunks:
        emb = []
        try:
            emb = embed_fn(c) or []
        except Exception:
            emb = []
        out.append({"text": c, "embedding": emb})
    att.chunks = out
    try:
        cache.parent.mkdir(parents=True, exist_ok=True)
        cache.write_text(json.dumps({"name": p.name, "chunks": out},
                                    ensure_ascii=False), encoding="utf-8")
    except OSError as e:
        print(f"[docs] cache write fail: {e}")
    return att


def search_chunks(att: DocAttachment, *, query: str = "",
                  query_embedding: list | None = None,
                  top_k: int = RAG_TOP_K) -> list[str]:
    if att is None or att.mode != "rag" or not att.chunks:
        return []
    if query_embedding:
        from memory.unified import cosine_similarity
        scored = [(cosine_similarity(query_embedding, c["embedding"]), c)
                  for c in att.chunks if c.get("embedding")]
        scored.sort(key=lambda x: x[0], reverse=True)
        return [c["text"] for s, c in scored[:top_k] if s > 0.3]
    ql = (query or "").lower().strip()
    if not ql:
        return []
    hits = [c["text"] for c in att.chunks if ql in c["text"].lower()]
    return hits[:top_k]


def document_block(att: DocAttachment | None) -> str | None:
    if att is None:
        return None
    pages = f", {att.pages} стр." if att.pages else ""
    if att.mode == "full":
        return (f"<документ>\n{att.name}{pages} — приложен к разговору; полный "
                f"текст ниже. Отвечай по нему точно, не выдумывай сверх "
                f"написанного.\n---\n{att.text}\n---\n</документ>")
    return (f"<документ>\nК разговору приложен объёмный документ: {att.name}"
            f"{pages} (~{att.tokens} токенов) — целиком в контекст не помещается, "
            f"но он у тебя под рукой.\nНачало:\n«{att.head}…»\n"
            f"Релевантные куски подкладываются в <из_документа> автоматически; "
            f"если нужно найти конкретное место — инструмент "
            f"search_document(query).\n</документ>")


def excerpts_block(excerpts: list[str]) -> str | None:
    if not excerpts:
        return None
    joined = "\n---\n".join(e.strip()[:2500] for e in excerpts)
    return ("<из_документа>\nКуски приложенного документа, похожие на текущую "
            "реплику (автоподбор — могут быть неточными):\n"
            + joined + "\n</из_документа>")
