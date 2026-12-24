from __future__ import annotations

import re
import time
from datetime import datetime

from services.log_privacy import priv
from tools.registry import TIER_CONTEXTUAL, Tool, ToolContext

MIN_MINUTES = 0.2
MAX_MINUTES = 12 * 60

TIMER_WIDGET = "timer"
MAX_FIELD_TIMERS = 6
FIRED_KEEP_S = 12 * 3600
ADD_STEP_S = 60
LABEL_MAX = 80
DEFAULT_LABEL = "таймер"
BY_CHARACTER = "character"
BY_USER = "user"

_RECORD_ID = re.compile(r"[a-z0-9_]{1,48}")


class TimerError(ValueError):
    pass


def timer_widget_id(record_id) -> str:
    return f"{TIMER_WIDGET}:{record_id}"


def _is_timer(rec) -> bool:
    return (getattr(rec, "type", "") == "напоминание"
            and (getattr(rec, "details", None) or {}).get("kind") == "timer")


def _num(value) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return 0.0


def _fired(rec) -> bool:
    d = rec.details
    return bool(d.get("expired") or d.get("delivered"))


def timer_running(rec, now: float | None = None) -> bool:
    now = time.time() if now is None else now
    return not _fired(rec) and not rec.details.get("cancelled") and _num(rec.details.get("fire_at")) > now


def start_timer(mem, minutes: float, label: str = "", *, by: str = BY_CHARACTER):
    label = str(label or "").strip() or DEFAULT_LABEL
    fire_at = time.time() + minutes * 60
    return mem.add_record(
        type="напоминание",
        title=f"Таймер: {label}"[:50],
        details={
            "kind": "timer",
            "description": label,
            "duration_min": minutes,
            "fire_at": fire_at,
            "fire_at_iso": datetime.fromtimestamp(fire_at).strftime("%Y-%m-%d %H:%M"),
            "message_text": "", "message_sent": False, "message_failed": False,
            "card_shown": False, "acknowledged": False, "expired": False,
            "delivered": False,
            "last_notification_at": 0.0, "notification_count": 0,
            "started_by": by,
        },
        importance=0.7, embed_text=f"таймер {label}",
    )


def field_timers(mem, now: float | None = None) -> list:
    now = time.time() if now is None else now
    running, fired = [], []
    for rec in list(getattr(mem, "records", None) or []):
        if not _is_timer(rec) or not _RECORD_ID.fullmatch(str(rec.record_id or "")):
            continue
        d = rec.details
        fire_at = _num(d.get("fire_at"))
        if fire_at <= 0 or d.get("cancelled") or d.get("field_closed"):
            continue
        if not _fired(rec):
            running.append(rec)
        elif 0 <= now - fire_at <= FIRED_KEEP_S:
            fired.append(rec)
    running.sort(key=lambda r: _num(r.details.get("fire_at")))
    fired.sort(key=lambda r: _num(r.details.get("fire_at")), reverse=True)
    return (running + fired)[:MAX_FIELD_TIMERS]


def find_timer(mem, record_id):
    rid = str(record_id or "")
    return next((r for r in field_timers(mem) if r.record_id == rid), None)


def _clean_label(text) -> str:
    text = re.sub(r"[\x00-\x1f\x7f\u27e6-\u27eb]", " ", str(text or ""))
    return re.sub(r"\s+", " ", text).strip()[:LABEL_MAX].rstrip()


def timer_label(rec) -> str:
    text = _clean_label(rec.details.get("description"))
    return "" if text.casefold() == DEFAULT_LABEL else text


def duration_words(minutes) -> str:
    seconds = round(_num(minutes) * 60)
    if seconds <= 0:
        return ""
    whole, rest = divmod(seconds, 60)
    if not rest:
        return f"{whole} мин"
    return f"{whole} мин {rest} сек" if whole else f"{rest} сек"


def limits() -> dict:
    return {"timers": MAX_FIELD_TIMERS, "timer_min": round(MIN_MINUTES * 60),
            "timer_max": round(MAX_MINUTES * 60), "timer_label": LABEL_MAX}


def timer_view(rec) -> dict:
    d = rec.details
    return {"id": rec.record_id, "label": timer_label(rec),
            "total": max(1, round(_num(d.get("duration_min")) * 60)),
            "fire_at": _num(d.get("fire_at")), "done": _fired(rec)}


def _left_words(seconds: float) -> str:
    if seconds < 60:
        return "меньше минуты"
    minutes = round(seconds / 60)
    if minutes < 60:
        return f"{minutes} мин"
    hours, minutes = divmod(minutes, 60)
    return f"{hours} ч {minutes} мин" if minutes else f"{hours} ч"


def field_title(rec) -> str:
    from services import widget_field as _wf
    label = _wf.clean_name(timer_label(rec), 80)
    return f"таймер «{label}»" if label else "таймер без названия"


def field_phrase(rec, now: float | None = None) -> str:
    now = time.time() if now is None else now
    name = field_title(rec)
    if rec.details.get("started_by") == BY_USER:
        name += " (запустил собеседник)"
    left = _num(rec.details.get("fire_at")) - now
    if _fired(rec) or left <= 0:
        return f"{name} — время вышло"
    return f"{name} — осталось {_left_words(left)}"


def timer_add_time(rec, seconds: float = ADD_STEP_S, now: float | None = None) -> None:
    now = time.time() if now is None else now
    if not timer_running(rec, now):
        raise TimerError("этот таймер уже не идёт")
    d = rec.details
    fire_at = _num(d.get("fire_at")) + seconds
    if fire_at - now > MAX_MINUTES * 60:
        raise TimerError("дольше таймер не идёт")
    d["fire_at"] = fire_at
    d["fire_at_iso"] = datetime.fromtimestamp(fire_at).strftime("%Y-%m-%d %H:%M")
    d["duration_min"] = _num(d.get("duration_min")) + seconds / 60


def timer_close(rec, now: float | None = None) -> str:
    now = time.time() if now is None else now
    d = rec.details
    if timer_running(rec, now):
        d["expired"] = True
        d["cancelled"] = True
        d["cancelled_at"] = now
        d["expired_at"] = now
        d["cancelled_by"] = BY_USER
        return "cancelled"
    d["field_closed"] = True
    return "closed"


def timer_again(mem, rec, now: float | None = None):
    if timer_running(rec, now):
        raise TimerError("этот таймер ещё идёт")
    minutes = _num(rec.details.get("duration_min"))
    if not (0 < minutes <= MAX_MINUTES):
        raise TimerError("у этого таймера нет длительности")
    fresh = start_timer(mem, minutes, timer_label(rec), by=BY_USER)
    fresh.details["restarted"] = True
    rec.details["field_closed"] = True
    return fresh


def start_by_user(mem, seconds, label="", now: float | None = None):
    lo, hi = MIN_MINUTES * 60, MAX_MINUTES * 60
    if isinstance(seconds, bool) or not (lo <= _num(seconds) <= hi):
        raise TimerError("таймер ставится на время от 12 секунд до 12 часов")
    running = [r for r in field_timers(mem, now) if not _fired(r)]
    if len(running) >= MAX_FIELD_TIMERS:
        raise TimerError("таймеров на поле уже слишком много")
    return start_timer(mem, round(_num(seconds)) / 60, _clean_label(label), by=BY_USER)


def handle_set_timer(args: dict, ctx: ToolContext) -> str:
    mem = ctx.memory
    if mem is None:
        return "Память недоступна — таймер поставить не могу."
    try:
        minutes = float(args.get("minutes"))
    except (TypeError, ValueError):
        return "Скажи длительность числом минут: set_timer(minutes=20, label=\"курица\")."
    if not (MIN_MINUTES <= minutes <= MAX_MINUTES):
        return (f"Длительность вне разумного ({minutes:g} мин) — от "
                f"{MIN_MINUTES:g} до {MAX_MINUTES:g} минут. Дольше — set_reminder.")
    label = str(args.get("label") or "").strip() or DEFAULT_LABEL

    rec = start_timer(mem, minutes, label)
    from tools.widget_tools import _character_id, _seen_text
    cid = _character_id(ctx)
    actions = getattr(ctx, "pending_actions", None)
    if cid and actions is not None:
        actions.append({"kind": "base_widgets", "open": timer_widget_id(rec.record_id)})
    if not cid:
        on_field = ""
    elif find_timer(mem, rec.record_id) is None:
        on_field = (" Отсчётов на поле виджетов уже слишком много — этот таймер "
                    "идёт без своего.")
    else:
        on_field = _seen_text(cid, "отсчёт") or " Отсчёт стоит на поле виджетов."
    if minutes == int(minutes):
        dur = f"{int(minutes)} мин"
    else:
        dur = f"{int(minutes * 60)} сек" if minutes < 1 else f"{minutes:g} мин"
    if ctx.debug:
        print(f"[timer] set: «{priv(label)}» +{dur}")
    return (f"Таймер поставлен: «{label}», {dur} — когда сработает, ты дашь "
            f"знать ⟨сама⟩ (даже посреди разговора). Отмена — cancel_reminder."
            + on_field)


SET_TIMER_TOOL = Tool(
    name="set_timer",
    tier=TIER_CONTEXTUAL,
    capability="reminder",
    triggers=["таймер", "засеки", "отсчитай", "через минут"],
    schema={
        "name": "set_timer",
        "description": ("Поставить короткий таймер на N минут («засеки 20 минут — "
                        "курица в духовке»). Сработает точно и даст знать даже "
                        "посреди разговора. Отсчёт виден на поле виджетов рядом с "
                        "чатом. Для дат/времени суток — set_reminder."),
        "parameters": {
            "type": "object",
            "properties": {
                "minutes": {"type": "number",
                            "description": "длительность в минутах (можно дробную: 0.5 = 30 сек)"},
                "label": {"type": "string",
                          "description": "короткая метка, о чём таймер («курица»)"},
            },
            "required": ["minutes"],
        },
    },
    handler=handle_set_timer,
    summary=("set_timer(minutes, label) — короткий таймер; сработает даже посреди "
             "разговора (панелька + твоя реплика)"),
    help=(
        "set_timer(minutes, label) — короткий таймер.\n\n"
        "  minutes — число минут (дробные можно: 0.5 = 30 сек; максимум 12 часов)\n"
        "  label   — о чём («курица», «стирка»)\n\n"
        "Когда сработает — в чат придёт панелька, и ты сразу прокомментируешь "
        "⟨сама⟩, даже если идёт разговор. Посмотреть активные — list_reminders(); "
        "отменить — cancel_reminder.\n"
        "Пока таймер идёт, отсчёт стоит мини-окном на поле виджетов. Там "
        "⟪Господин⟫ может ⟪сам⟫ добавить минуту, отменить таймер крестиком, а "
        "сработавший — запустить заново; сколько осталось — в заметке о поле "
        "виджетов. Там же ⟪он⟫ может поставить таймер ⟪сам⟫, без тебя: такой "
        "тоже виден в заметке, и о нём ты тоже скажешь, когда он сработает.\n"
        "НЕ путай: «завтра в 15:00» / «каждый вечер» — это set_reminder."
    ),
)
