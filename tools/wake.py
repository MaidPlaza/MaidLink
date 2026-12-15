from __future__ import annotations

import time

from persona.gender import g as _g
from persona.gender import gender_of as _gender_of
from tools.registry import TIER_CONTEXTUAL, Tool, ToolContext

WAKE_TOOL_NAMES = ("wake_me",)

MIN_SECONDS = 10.0
MAX_SECONDS = 180 * 60.0
MAX_CHAIN = 40
WHY_CAP = 200
STALE_SEC = 15 * 60

STATE_KEY = "self_wake"
CHAIN_KEY = "self_wake_chain"

DEFERRED_KINDS = frozenset({"image", "change_outfit"})


def pending(state: dict | None) -> dict | None:
    w = (state or {}).get(STATE_KEY)
    return w if isinstance(w, dict) and w.get("at") else None


def clear(state: dict | None) -> dict | None:
    if state is None:
        return None
    w = pending(state)
    state.pop(STATE_KEY, None)
    return w


def reset_session(state: dict | None) -> None:
    if state is None:
        return
    state.pop(STATE_KEY, None)
    state.pop(CHAIN_KEY, None)


def note_user_message(state: dict | None) -> None:
    if state is not None:
        state[CHAIN_KEY] = 0


def chain(state: dict | None) -> int:
    try:
        return int((state or {}).get(CHAIN_KEY) or 0)
    except (TypeError, ValueError):
        return 0


def due(state: dict | None, now: float | None = None) -> dict | None:
    w = pending(state)
    if w is None:
        return None
    return w if float(w["at"]) <= (time.time() if now is None else now) else None


_PRECISE_SEC = 120


def _clock(ts: float, precise: bool = False) -> str:
    return time.strftime("%H:%M:%S" if precise else "%H:%M", time.localtime(ts))


def _dur(seconds: float) -> str:
    sec = int(round(float(seconds)))
    if sec < 60:
        return f"{sec} с"
    m, s = divmod(sec, 60)
    if s:
        return f"{m} мин {s} с"
    if m >= 60 and m % 60 == 0:
        return f"{m // 60} ч"
    return f"{m} мин"


def _span(seconds: float) -> str:
    sec = max(1, int(round(float(seconds))))
    return f"{sec} с" if sec < 60 else f"{int(round(sec / 60.0))} мин"


def _delay_of(w: dict) -> float:
    try:
        return float(w["seconds"])
    except (KeyError, TypeError, ValueError):
        return max(0.0, float(w.get("at") or 0) - float(w.get("set_at") or 0))


def plate_text(action: dict) -> str:
    if action.get("kind") == "wake_cancelled":
        return "⏰ Будильник персонажа снят"
    why = str(action.get("why") or "").strip()
    precise = 0 < float(action.get("seconds") or 0) < _PRECISE_SEC
    return (f"⏰ Персонаж вернётся к этому сам в "
            f"{_clock(float(action.get('at') or 0), precise)}"
            + (f": {why}" if why else ""))


def history_marker(w: dict) -> str:
    return f"[Сработал твой будильник: «{w.get('why', '')}»]"


def tail_note(state: dict | None, gender: str = "", now: float | None = None) -> str:
    w = pending(state)
    if w is None:
        return ""
    now = time.time() if now is None else now
    left = max(0.0, float(w["at"]) - now)
    precise = _delay_of(w) < _PRECISE_SEC
    return (f"Ты {_g(gender, 'попросила', 'попросил')} приложение разбудить тебя в "
            f"{_clock(float(w['at']), precise)} (осталось {_span(left)}): "
            f"«{w.get('why', '')}». "
            "Он сработает сам, отдельным твоим ходом. Передумать — wake_me заново "
            "или wake_me(cancel: true).")


def wake_note(w: dict, *, gender: str = "", now: float | None = None,
              last_user_at: float = 0.0, chain_no: int = 1) -> str:
    now = time.time() if now is None else now
    ago = _span(now - float(w.get("set_at") or now))
    if last_user_at and last_user_at > float(w.get("set_at") or 0):
        quiet = (f"⟪Собеседник⟫ за это время ⟪писал⟫ — последнее ⟪его⟫ сообщение было "
                 f"{_span(now - last_user_at)} назад, оно выше в разговоре.")
    else:
        quiet = "⟪Собеседник⟫ за это время ничего не ⟪писал⟫."
    left = MAX_CHAIN - chain_no
    if left <= 0:
        limit = ("Это предел пробуждений подряд без ⟪его⟫ сообщений: новый будильник "
                 "сейчас не поставится — если следить дальше нужно, спроси ⟪его⟫ об этом.")
    elif left <= 2:
        limit = (f"Пробуждений подряд без ⟪его⟫ сообщений уже {chain_no}; ещё {left} — "
                 "и новые будильники перестанут ставиться, пока ⟪он⟫ не ответит.")
    else:
        limit = ""
    return (
        f"(Служебное: сработал будильник, который ты {_g(gender, 'поставила', 'поставил')} "
        f"себе {ago} назад. Твоя записка: «{w.get('why', '')}». {quiet} "
        "Сейчас твой собственный ход: сделай то, ради чего просыпалась, — инструменты "
        "работают как в обычной реплике. Есть что сказать по делу — напиши ⟪ему⟫ коротко, "
        "в своём тоне, без пересказа того, что ⟪он⟫ и так видит. Сказать нечего — ответь "
        "одним словом SKIP, и ⟪он⟫ ничего не увидит. Будильник сработал один раз и снят: "
        "нужно вернуться ещё — заведи новый (wake_me)."
        + (" " + limit if limit else "") + ")"
    ).replace("просыпалась", _g(gender, "просыпалась", "просыпался"))


def _state(ctx: ToolContext):
    return getattr(ctx.memory, "_session_state_ref", None) if ctx.memory is not None else None


def handle_wake_me(args: dict, ctx: ToolContext) -> str:
    state = _state(ctx)
    if state is None:
        return "Будильник сейчас недоступен. Скажи об этом как есть."
    args = args or {}
    if args.get("cancel"):
        prev = clear(state)
        if prev is None:
            return "Будильник и так не заведён."
        ctx.pending_actions.append({"kind": "wake_cancelled", "why": prev.get("why", "")})
        return f"Будильник на {_clock(float(prev['at']))} снят."
    seconds = 0.0
    given = False
    for key, mult in (("minutes", 60.0), ("seconds", 1.0)):
        raw = args.get(key)
        if raw is None or raw == "":
            continue
        try:
            seconds += float(raw) * mult
        except (TypeError, ValueError):
            return (f"{key} — число. Например: wake_me(seconds=30, why=\"…\") или "
                    "wake_me(minutes=5, why=\"проверить ещё раз\").")
        given = True
    if not given:
        return ("Укажи, через сколько тебя разбудить — seconds или minutes: "
                "wake_me(minutes=5, why=\"проверить ещё раз\").")
    if not (MIN_SECONDS <= seconds <= MAX_SECONDS):
        asked = _dur(seconds) if seconds >= 1 else f"{seconds:g} с"
        return (f"Будильник ставится на срок от {_dur(MIN_SECONDS)} до {_dur(MAX_SECONDS)}, "
                f"а не на {asked}. На дату или время суток — set_reminder.")
    why = " ".join(str(args.get("why") or "").split())[:WHY_CAP]
    if not why:
        return ("Добавь why — записку себе, зачем просыпаться: по ней ты поймёшь, "
                "что делать, когда будильник сработает.")
    if chain(state) >= MAX_CHAIN:
        gender = _gender_of(state.get("character")) if state.get("character") else ""
        return (f"Будильник не поставлен: ты уже {MAX_CHAIN} раз подряд "
                f"{_g(gender, 'просыпалась', 'просыпался')} "
                "по своему будильнику, а ⟪собеседник⟫ за это время ничего не ⟪написал⟫ — "
                "возможно, ⟪его⟫ нет рядом. Спроси ⟪его⟫, нужно ли продолжать; заведёшь "
                "снова после ⟪его⟫ ответа.")
    prev = pending(state)
    now = time.time()
    at = now + seconds
    state[STATE_KEY] = {"at": at, "set_at": now, "seconds": seconds, "why": why}
    ctx.pending_actions.append({"kind": "wake_set", "at": at, "seconds": seconds,
                                "why": why})
    head = ""
    if prev is not None:
        prev_at = _clock(float(prev["at"]), _delay_of(prev) < _PRECISE_SEC)
        head = f"Прежний будильник (на {prev_at}) заменён. "
    return (f"{head}Будильник заведён: через {_dur(seconds)}, "
            f"в {_clock(at, seconds < _PRECISE_SEC)}, приложение "
            f"разбудит тебя отдельным ходом — тогда и сделаешь задуманное: «{why}». "
            "⟪Собеседник⟫ видит об этом пометку в чате, повторять ⟪ему⟫ это словами "
            "каждый раз не нужно.")


WAKE_ME_TOOL = Tool(
    name="wake_me",
    tier=TIER_CONTEXTUAL,
    capability="будильник",
    triggers=["следи", "присматривай", "мониторь", "раз в пять минут"],
    schema={
        "name": "wake_me",
        "description": (
            "Попросить приложение разбудить тебя через N секунд или минут: ты получишь "
            "собственный ход без реплики ⟪собеседника|собеседницы⟫. Нужен, когда к делу надо "
            "вернуться ⟨самой|самому⟩: проверить что-то позже, ещё раз заглянуть на "
            "страницу, дождаться и заговорить ⟨первой|первым⟩. В этом ходе "
            "инструменты работают как обычно; можно написать ⟪ему⟫, можно промолчать, "
            "можно завести будильник снова — так получается наблюдение раз в "
            "несколько секунд или минут. Срок — seconds или minutes (заданы оба — "
            "складываются). Будильник один и живёт до конца разговора: новый "
            "вызов заменяет прежний, cancel: true снимает. Не для просьб «засеки "
            "20 минут» — это set_timer."),
        "parameters": {
            "type": "object",
            "properties": {
                "seconds": {"type": "number",
                            "description": (f"через сколько секунд разбудить "
                                            f"(от {MIN_SECONDS:g}); для коротких сроков")},
                "minutes": {"type": "number",
                            "description": (f"через сколько минут разбудить "
                                            f"(до {MAX_SECONDS / 60:g})")},
                "why": {"type": "string",
                        "description": ("записка себе: зачем просыпаться и что сделать "
                                        "(«спросить, как прошёл созвон»)")},
                "cancel": {"type": "boolean",
                           "description": "true — снять заведённый будильник"},
            },
            "required": [],
        },
    },
    handler=handle_wake_me,
    summary=("wake_me(seconds | minutes, why) — разбудить себя через N секунд или минут: "
             "свой ход без реплики ⟪собеседника|собеседницы⟫"),
    help=(
        "wake_me(seconds | minutes, why) — будильник для себя.\n\n"
        f"  seconds — через сколько секунд (от {MIN_SECONDS:g})\n"
        f"  minutes — через сколько минут (до {MAX_SECONDS / 60:g}); "
        "заданы оба — складываются\n"
        "  why     — записка себе: что сделать, когда проснёшься\n"
        "  cancel  — true: снять будильник\n\n"
        "Когда срок выйдет, приложение даст тебе собственный ход: реплики "
        "⟪собеседника|собеседницы⟫ в нём нет, зато есть твоя записка. Делай задуманное "
        "инструментами, пиши ⟪ему⟫, если есть что сказать по делу, или отвечай одним "
        "словом SKIP — тогда ⟪он⟫ ничего не увидит. Чтобы наблюдать за чем-то "
        "регулярно (страница, где что-то меняется, долгая загрузка), в каждом "
        "таком ходе заводи будильник "
        "снова. Будильник один; с концом разговора он пропадает. После "
        f"{MAX_CHAIN} пробуждений подряд без сообщений ⟪собеседника|собеседницы⟫ новый не "
        "поставится — сначала спроси ⟪его⟫, продолжать ли.\n"
        "Просьбы ⟪собеседника|собеседницы⟫ «засеки время», «напомни через час» — set_timer и "
        "set_reminder: у них карточка в чате и запись в памяти."
    ),
)
