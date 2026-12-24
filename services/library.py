from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

LIBRARY_DIR = "library"
READ_CHUNK_CHARS = 24_000
ABOUT_CHARS = 300

_HEADING = re.compile(r"^(#{1,3})\s+(.+?)\s*#*\s*$")
_FENCE = re.compile(r"^\s*(```|~~~)")


class LibraryError(ValueError):
    pass


@dataclass(frozen=True)
class Heading:
    level: int
    title: str
    start: int
    end: int


@dataclass(frozen=True)
class Guide:
    name: str
    title: str
    about: str
    text: str

    @property
    def headings(self) -> list[Heading]:
        return [h for h in _headings(self.text) if h.level > 1]


def library_dir() -> Path:
    from app_paths import content_base
    return content_base() / LIBRARY_DIR


def _headings(text: str) -> list[Heading]:
    raw: list[tuple[int, str, int]] = []
    pos, fence = 0, ""
    for line in text.splitlines(keepends=True):
        mark = _FENCE.match(line)
        if mark:
            fence = "" if fence == mark[1] else (fence or mark[1])
        elif not fence:
            m = _HEADING.match(line)
            if m:
                raw.append((len(m[1]), m[2], pos))
        pos += len(line)
    return [Heading(level, title, start,
                    next((s for lv, _, s in raw[i + 1:] if lv <= level), len(text)))
            for i, (level, title, start) in enumerate(raw)]


def _load(path: Path) -> Guide:
    text = path.read_text(encoding="utf-8-sig").replace("\r\n", "\n").strip() + "\n"
    heads = _headings(text)
    top = heads[0] if heads and heads[0].level == 1 else None
    body = text[text.index("\n", top.start):] if top else text
    about = " ".join(body.strip().split("\n\n", 1)[0].split())
    if about.startswith("#"):
        about = ""
    if len(about) > ABOUT_CHARS:
        about = about[:ABOUT_CHARS].rsplit(" ", 1)[0] + "…"
    return Guide(path.stem, top.title if top else path.stem, about, text)


def guides() -> list[Guide]:
    out = []
    folder = library_dir()
    for path in sorted(folder.glob("*.md")) if folder.is_dir() else []:
        try:
            out.append(_load(path))
        except (OSError, UnicodeDecodeError) as e:
            print(f"[library] {path.name} не прочитан: {type(e).__name__}")
    return out


def _plain(s) -> str:
    return " ".join(str(s or "").strip().strip("#«»\"'` ").casefold().split())


def find(name) -> Guide:
    have = guides()
    want = _plain(name).removesuffix(".md")
    for g in have:
        if want and want in (g.name.casefold(), _plain(g.title)):
            return g
    names = ", ".join(g.name for g in have) or "пока ничего"
    raise LibraryError(f"справочника «{str(name)[:60]}» в библиотеке нет. Есть: {names}")


def find_section(guide: Guide, title) -> Heading:
    want = _plain(title)
    heads = guide.headings
    exact = [h for h in heads if _plain(h.title) == want]
    if exact:
        return exact[0]
    near = [h for h in heads if want and want in _plain(h.title)]
    if len(near) == 1:
        return near[0]
    if near:
        raise LibraryError(f"под «{str(title)[:60]}» подходит несколько разделов: "
                           + ", ".join(f"«{h.title}»" for h in near))
    raise LibraryError(f"раздела «{str(title)[:60]}» в «{guide.name}» нет. Есть: "
                       + ", ".join(f"«{h.title}»" for h in heads if h.level == 2))


def part(text: str, start: int = 0) -> tuple[int, int]:
    start = max(0, min(int(start or 0), len(text)))
    end = min(len(text), start + READ_CHUNK_CHARS)
    if end < len(text):
        for sep in ("\n\n", "\n"):
            cut = text.rfind(sep, start + READ_CHUNK_CHARS // 2, end)
            if cut > 0:
                return start, cut + len(sep)
    return start, end
