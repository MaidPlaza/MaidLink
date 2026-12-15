from __future__ import annotations

import re

from persona import mood as mood_mod
from persona import mood_appraisal as ma

OPEN, CLOSE = "⟦", "⟧"
_KEY = "настроение"
HEADER_RX = re.compile(r"⟦\s*настроение\s*:\s*([^⟧]*)⟧", re.IGNORECASE)
_HOLD = ma.REASON_CAP + 80

NOTE = ("Первая строка ответа — служебная: ⟦настроение: нет⟧ либо "
        "⟦настроение: состояние:сила | причина⟧ (правила — в блоке <твоё_настроение>).")

RULES = """\
<твоё_настроение>
Каждый свой ответ ⟪собеседнику⟫ ты начинаешь служебной строкой: что ЭТА ⟪его⟫ реплика сделала с твоим настроением. ⟪Собеседник⟫ строку не видит; сам ответ пишешь уже в этом настроении — сразу, а не со следующей реплики. Блок <настроение> рядом с репликой описывает настроение ДО неё: если шапка называет новое, он уже устарел, и ответ звучит по-новому. Строка идёт ⟨первой⟩ — до любого текста и до вызова инструмента — и бывает ровно трёх видов:
⟦настроение: нет⟧ — реплика ничего не изменила (так бывает чаще всего)
⟦настроение: состояние:сила | причина⟧ — реплика по-настоящему задела; пример: ⟦настроение: обиженное:0.6 | ⟪обесценил⟫ работу⟧
⟦настроение: ровное⟧ — прежнее чувство отпустило

Настроения (фон — держится и в следующих ответах):
{palette}

Вспышки (ровно на один ответ; фон под ними не меняется):
{reactions}
{traits}
Как решать:
- Настроение меняет только то, что задело явно и по-настоящему. Спокойный факт, бытовой вопрос, обычная просьба по твоей части, «ок»/«ладно» — это «нет». Сомневаешься — «нет».
- Суди своим характером, а не общим списком: пометки «у ⟨неё|него⟩» в списках — про тебя, и они важнее общего повода. Сила соразмерна поводу: 0.3 слабо · 0.5 заметно · 0.8 сильно; мелочь не бывает 0.8.
- Смотри на смысл в разговоре: ирония, ответ на твой же вопрос, продолжение затеянной игры — не свежий повод. Оцениваешь только последнюю реплику: прежнее уже отыграно.
- Текущее настроение — не клетка: сильное новое чувство перебивает прежнее. Обида и раздражение уходят, когда загладили именно их причину («ровное») или разговор потеплел и пошёл дальше (сила ниже); новый укол по той же причине — держи или усиливай.
- Если главное — сама вспышка в моменте (⟪огорошил⟫, ⟪напугал⟫, ⟪рассмешил⟫), назови вспышку; если реплика по существу меняет твоё состояние — настроение.
- Причина — коротко и конкретно, что именно ⟪он⟫ ⟪сказал⟫ или ⟪сделал⟫: «⟪обесценил⟫ работу», «⟪оборвал⟫ на полуслове», «⟪похвалил⟫ за старание». О себе в ней не пиши (не «мою работу», не «гордится мной»).
Настроение — оттенок, не другой человек: манера, словечки и юмор остаются твоими. Вслух его не объявляй; спросят о причине — можешь честно назвать.
</твоё_настроение>"""


def _traits(character, identity) -> str:
    lines: list[str] = []
    temp = ma.resolve_temperament(character)
    if temp:
        lines.append(f"Твой темперамент смены настроения: {temp}.")
    react = ma.emotional_reactivity(character, identity)
    if react:
        lines.append(f"Твоя эмоциональность: {react}.")
    weight = ma.respect_weight(character, identity)
    if weight:
        lines.append(f"Вес ⟪его⟫ мнения: {weight}.")
    styles = getattr(character, "mood_styles", None) or {}
    tones, flashes = [], []
    for state, meta in mood_mod.MOOD_STATES.items():
        if state == mood_mod.NEUTRAL:
            continue
        if meta.kind == "reaction":
            if meta.hint:
                flashes.append(f"  {state} — {meta.hint}")
            continue
        tone = (getattr(styles.get(state), "tone", "") or "").strip() or (meta.hint or "").strip()
        if tone:
            tones.append(f"  {state} — {tone}")
    if tones:
        lines.append("Как настроение звучит у тебя:\n" + "\n".join(tones))
    if flashes:
        lines.append("Как звучит вспышка (только в этом ответе):\n" + "\n".join(flashes))
    return ("\n" + "\n".join(lines) + "\n") if lines else ""


def build_block(character, identity, extra_cues=None) -> str:
    return RULES.format(palette=ma._palette(character, identity, extra_cues),
                        reactions=ma._reactions(character, identity, extra_cues),
                        traits=_traits(character, identity))


def strip_headers(text: str) -> str:
    if not text or OPEN not in text:
        return text or ""
    return HEADER_RX.sub("", text).strip()


def split_header(text: str) -> tuple[str | None, str]:
    m = HEADER_RX.search(text or "")
    return (m.group(1).strip() if m else None), strip_headers(text)


def verdict(raw: str | None, *, now: float | None = None):
    if not raw or not raw.strip():
        return None
    return ma.verdict_from_raw(raw, now=now)


def _is_header_prefix(buf: str) -> bool:
    inner = buf[len(OPEN):].lstrip().lower()
    if len(inner) < len(_KEY):
        return _KEY.startswith(inner)
    return inner.startswith(_KEY)


class HeaderStream:
    def __init__(self, on_header=None):
        self.header: str | None = None
        self._on_header = on_header
        self._buf = ""
        self._eat_ws = False
        self._started = False

    def _take(self, raw: str) -> None:
        if self.header is not None:
            return
        self.header = raw.strip()
        if self._on_header is not None:
            try:
                self._on_header(self.header)
            except Exception as e:
                print(f"[mood] обработчик шапки: {type(e).__name__}: {e}")

    def _emit(self, text: str) -> str:
        if not self._started:
            text = text.lstrip()
            if text:
                self._started = True
        return text

    def feed(self, chunk: str) -> str:
        self._buf += chunk or ""
        out: list[str] = []
        while self._buf:
            if self._eat_ws:
                rest = self._buf.lstrip()
                if not rest:
                    self._buf = ""
                    break
                self._buf, self._eat_ws = rest, False
            i = self._buf.find(OPEN)
            if i < 0:
                out.append(self._buf)
                self._buf = ""
                break
            if i > 0:
                out.append(self._buf[:i])
                self._buf = self._buf[i:]
            j = self._buf.find(CLOSE)
            if j < 0:
                if len(self._buf) > _HOLD or not _is_header_prefix(self._buf):
                    out.append(self._buf)
                    self._buf = ""
                break
            block, self._buf = self._buf[:j + 1], self._buf[j + 1:]
            m = HEADER_RX.fullmatch(block)
            if m:
                self._take(m.group(1))
                self._eat_ws = True
            else:
                out.append(block)
        return self._emit("".join(out))

    def flush(self) -> str:
        buf, self._buf = self._buf, ""
        self._eat_ws = False
        if buf.startswith(OPEN) and _is_header_prefix(buf) and ":" in buf:
            self._take(buf.split(":", 1)[1])
            return ""
        return self._emit(buf)

    def reset(self) -> None:
        self._buf = ""
        self._eat_ws = False
        self._started = False

    def segment(self) -> None:
        self._started = False


def _header_from_marker(to: str, meta: dict | None) -> str:
    to = (to or "").strip()
    if not to or to == mood_mod.NEUTRAL:
        return mood_mod.NEUTRAL
    if meta and (meta.get("state") or "").strip() == to and meta.get("intensity"):
        return f"{to}:{float(meta['intensity']):.1f}"
    return to


def wire_history(messages: list[dict]) -> list[dict]:
    out: list[dict] = []
    pending_to: str | None = None
    for m in messages or []:
        meta = m.get("mood") if isinstance(m.get("mood"), dict) else None
        role = m.get("role")
        if meta and meta.get("kind") == "marker" and meta.get("marker") == "mood":
            pending_to = meta.get("to") or mood_mod.NEUTRAL
            continue
        content = m.get("content")
        if role == "user":
            if not (meta and meta.get("kind") == "marker"):
                pending_to = None
        elif (role == "assistant" and isinstance(content, str) and content.strip()
                and not m.get("tool_calls")):
            raw = (meta or {}).get("header") if meta else None
            if not raw:
                raw = _header_from_marker(pending_to, meta) if pending_to else "нет"
            pending_to = None
            m = dict(m, content=f"{OPEN}{_KEY}: {raw}{CLOSE}\n{strip_headers(content)}")
        out.append(m)
    return out
