from __future__ import annotations

from difflib import SequenceMatcher


def _hunks(base: list[str], new: list[str]) -> list[tuple[int, int, list[str]]]:
    ops = SequenceMatcher(None, base, new, autojunk=False).get_opcodes()
    return [(a0, a1, new[b0:b1]) for tag, a0, a1, b0, b1 in ops if tag != "equal"]


def _clash(a: tuple[int, int, list[str]], b: tuple[int, int, list[str]]) -> bool:
    return a[0] < b[1] and b[0] < a[1]


def merge(base: str, mine: str, theirs: str) -> str:
    if theirs == base or mine == theirs:
        return mine
    if mine == base:
        return theirs
    lines = base.split("\n")
    own = _hunks(lines, mine.split("\n"))
    kept = [h for h in _hunks(lines, theirs.split("\n")) if not any(_clash(h, o) for o in own)]
    kept = [h for h in kept if h not in own]
    out: list[str] = []
    at = 0
    for start, end, new in sorted(kept + own, key=lambda h: (h[0], h[1])):
        out += lines[at:start] + new
        at = end
    return "\n".join(out + lines[at:])
