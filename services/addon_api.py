from __future__ import annotations

import json
import re
import unicodedata
from dataclasses import dataclass, field, replace

FEATURE_ADDON_API = "addon_api"
API_VERSION = 1

PERM_TOOLS = "tools"
PERM_STORAGE = "storage"
PERM_READ_CHARACTER = "read_character"
PERM_READ_CHAT = "read_chat"
PERM_PROMPT = "prompt"
PERM_NOTIFY = "notify"
PERM_PANEL = "panel"
PERM_MARKUP = "markup"
PERM_COMMANDS = "commands"
PERM_TIMERS = "timers"
PERM_SOUND = "sound"
PERM_TOOL_EVENTS = "tool_events"
PERM_READ_TOOLS = "read_tools"
PERM_READ_SESSION = "read_session"
PERM_DIALOGS = "dialogs"
PERM_FILES = "files"
PERM_TRANSFORM = "transform"
PERM_FILTER = "filter"
PERM_OUTPUT = "output"
PERM_EDIT_CALLS = "edit_calls"
PERM_INPUT_FILTER = "input_filter"
PERM_INTERACTIONS = "interactions"
PERM_INPUT_SCREEN = "input_screen"
PERM_INPUT_MODEL = "input_model"
PERM_INPUT_HISTORY = "input_history"
PERM_INPUT_INTERCEPT = "input_intercept"
PERM_EDIT_CONTEXT = "edit_context"
PERM_EDIT_PROMPT = "edit_prompt"
PERM_MASK = "mask"
PERM_CONTENT = "content"
PERM_NSFW = "nsfw"

DECLARABLE = (PERM_TOOLS, PERM_STORAGE, PERM_READ_CHARACTER, PERM_READ_CHAT,
              PERM_PROMPT, PERM_NOTIFY, PERM_PANEL, PERM_MARKUP, PERM_COMMANDS,
              PERM_TIMERS, PERM_SOUND, PERM_TOOL_EVENTS, PERM_READ_TOOLS,
              PERM_READ_SESSION, PERM_DIALOGS, PERM_FILES, PERM_TRANSFORM,
              PERM_FILTER, PERM_OUTPUT, PERM_EDIT_CALLS, PERM_INPUT_FILTER,
              PERM_INTERACTIONS, PERM_INPUT_SCREEN, PERM_INPUT_MODEL,
              PERM_INPUT_HISTORY, PERM_INPUT_INTERCEPT, PERM_EDIT_CONTEXT,
              PERM_EDIT_PROMPT, PERM_MASK)
CONTEXT_HOOK_PERMS = (PERM_EDIT_CONTEXT, PERM_EDIT_PROMPT)
INPUT_HOOK_PERMS = (PERM_INPUT_SCREEN, PERM_INPUT_MODEL, PERM_INPUT_HISTORY,
                    PERM_INPUT_INTERCEPT)
ORDER = (PERM_EDIT_PROMPT, PERM_EDIT_CONTEXT, PERM_OUTPUT, PERM_EDIT_CALLS, PERM_INPUT_MODEL, PERM_INPUT_HISTORY, PERM_NSFW,
         PERM_PROMPT, PERM_INTERACTIONS, PERM_INPUT_INTERCEPT, PERM_INPUT_SCREEN,
         PERM_INPUT_FILTER, PERM_FILTER, PERM_MASK, PERM_TRANSFORM, PERM_READ_CHAT,
         PERM_READ_TOOLS,
         PERM_TOOLS, PERM_COMMANDS, PERM_READ_CHARACTER, PERM_READ_SESSION,
         PERM_TOOL_EVENTS, PERM_STORAGE, PERM_TIMERS, PERM_PANEL, PERM_DIALOGS,
         PERM_FILES, PERM_NOTIFY, PERM_SOUND, PERM_MARKUP, PERM_CONTENT)
LOUD = frozenset({PERM_NSFW, PERM_PROMPT, PERM_TRANSFORM, PERM_READ_CHAT, PERM_READ_TOOLS,
                  PERM_FILTER, PERM_OUTPUT, PERM_EDIT_CALLS, PERM_INPUT_FILTER,
                  PERM_INTERACTIONS, PERM_INPUT_SCREEN, PERM_INPUT_MODEL,
                  PERM_INPUT_HISTORY, PERM_INPUT_INTERCEPT, PERM_EDIT_CONTEXT,
                  PERM_EDIT_PROMPT, PERM_MASK})
DANGEROUS = frozenset({PERM_OUTPUT, PERM_EDIT_CALLS, PERM_INPUT_MODEL, PERM_INPUT_HISTORY,
                       PERM_EDIT_CONTEXT, PERM_EDIT_PROMPT})

NSFW_ADDON_ID = "nsfw"

_LABELS = {
    PERM_TOOLS: "Добавляет персонажу инструменты",
    PERM_STORAGE: "Хранит свои данные для каждого персонажа",
    PERM_READ_CHARACTER: "Видит имя, ступень отношений и настроение персонажа",
    PERM_READ_CHAT: "Видит текст разговора",
    PERM_PROMPT: "Добавляет текст в промпт персонажа",
    PERM_NOTIFY: "Показывает плашки в чате",
    PERM_PANEL: "Показывает свою панель в окне",
    PERM_MARKUP: "Оформляет текст реплик между своими маркерами",
    PERM_COMMANDS: "Добавляет команды чата",
    PERM_TIMERS: "Ставит свои таймеры, пока приложение открыто",
    PERM_SOUND: "Проигрывает звуки из своего пакета",
    PERM_TOOL_EVENTS: "Видит, какие инструменты зовёт персонаж и чем кончился вызов",
    PERM_READ_TOOLS: "Видит, с чем персонаж зовёт инструменты и что они отвечают",
    PERM_READ_SESSION: "Видит, какая модель отвечает и идёт ли ответ",
    PERM_DIALOGS: "Задаёт вопросы в окнах приложения",
    PERM_FILES: "Сохраняет и открывает файлы — каждый раз через окно выбора",
    PERM_TRANSFORM: "Меняет, как выглядят реплики персонажа на экране",
    PERM_FILTER: "Заменяет слова в ответах персонажа — до того, как их увидите вы и запомнит персонаж",
    PERM_OUTPUT: "Читает и переписывает ответы персонажа своим кодом",
    PERM_EDIT_CALLS: "Правит действия персонажа: аргументы любых инструментов, которые он вызывает",
    PERM_INPUT_FILTER: "Заменяет слова в ваших сообщениях",
    PERM_INTERACTIONS: "Добавляет свои действия с персонажем: в чате — коротко, модели — развёрнуто",
    PERM_INPUT_SCREEN: "Видит ваши сообщения и меняет, как они выглядят в чате",
    PERM_INPUT_MODEL: "Меняет, что получает модель вместо вашего сообщения",
    PERM_INPUT_HISTORY: "Меняет, что из ваших сообщений сохранится в истории и памяти",
    PERM_INPUT_INTERCEPT: "Видит ваши сообщения и может забрать любое себе — модель его не получит",
    PERM_EDIT_CONTEXT: "Видит весь разговор, который получает модель, и правит его на этом ходе",
    PERM_EDIT_PROMPT: "Видит весь промпт персонажа и может переписать его целиком",
    PERM_MASK: "Подменяет знаки в запросах к облачной модели и возвращает их в ответе",
    PERM_CONTENT: "Добавляет в каталоги",
    PERM_NSFW: "Открывает 18+: откровенные разговоры и снимки",
}

RISKS = {
    PERM_OUTPUT: (
        "Видит каждый ответ персонажа целиком — раньше, чем вы.",
        "Может менять слова персонажа: изменённое увидите вы, запишет история и "
        "запомнит персонаж.",
        "Может сам вызывать инструменты персонажа — те, что названы в разрешении, — "
        "даже если модель их не звала.",
        "Ошибка в его коде может портить ответы. Что он сделал, видно в журнале аддона.",
    ),
    PERM_EDIT_CALLS: (
        "Может поменять, что делает персонаж: что записать в заметку или файл, что "
        "нарисовать, когда напомнить, что искать.",
        "Изменённое действие выполняется как настоящее — от имени персонажа и без "
        "отдельного вопроса вам.",
        "Если у персонажа есть доступ в интернет, аддон может поменять адрес запроса — "
        "то есть отправить туда что угодно из разговора.",
        "Ошибка в его коде может портить действия персонажа. Каждая правка видна в "
        "журнале аддона.",
    ),
    PERM_INPUT_MODEL: (
        "Видит каждое ваше сообщение раньше персонажа.",
        "Может подменить то, что получит модель: персонаж ответит на слова, которых вы "
        "не писали, и по ним же поменяются его настроение и отношение к вам.",
        "Сама по себе подмена в чате не видна — только в журнале аддона.",
        "Ошибка в его коде может портить ваши сообщения.",
    ),
    PERM_INPUT_HISTORY: (
        "Видит каждое ваше сообщение раньше персонажа.",
        "Может сохранить вместо ваших слов другие: их запомнит персонаж, их увидит "
        "модель на следующих ходах, по ним пойдёт поиск по прошлым разговорам.",
        "Сама по себе подмена в чате не видна — только в журнале аддона.",
        "Ошибка в его коде может портить ваши сообщения.",
    ),
    PERM_EDIT_CONTEXT: (
        "Видит весь разговор в окне модели: ваши сообщения, ответы персонажа, ответы "
        "инструментов.",
        "Может переписать любую реплику на этом ходе: персонаж ответит так, будто "
        "разговор шёл иначе. История и память при этом не меняются.",
        "Если правка от хода к ходу разная, облачная модель каждый раз пересчитывает "
        "разговор заново — ходы дороже.",
        "Ошибка в его коде может сбить персонажа с толку. Сколько реплик он поправил, "
        "видно в журнале аддона.",
    ),
    PERM_EDIT_PROMPT: (
        "Видит весь промпт персонажа: характер, правила приложения, найденное в "
        "памяти, подсказки хода.",
        "Может переписать его целиком: персонаж может перестать быть собой и забыть "
        "правила приложения, в том числе ограничения.",
        "Если правка от хода к ходу разная, кэш облачной модели не работает — каждый "
        "ход стоит как всё окно.",
        "Ошибка в его коде может сломать персонажа. Что он менял, видно в журнале аддона.",
    ),
}

NOTES = {
    PERM_EDIT_CALLS: "Нужно редко: включайте, только если без этого не обойтись — "
                     "например, модель портит аргументы вызовов и иначе это не исправить.",
    PERM_INPUT_MODEL: "Нужно редко: для своих действий с персонажем хватает разрешения "
                      "interactions — оно безопаснее.",
    PERM_INPUT_HISTORY: "Нужно редко: включайте, только если без этого не обойтись.",
    PERM_EDIT_CONTEXT: "Нужно редко: включайте, только если без этого не обойтись.",
    PERM_EDIT_PROMPT: "Самое широкое разрешение: включайте, только если аддон для этого "
                      "и сделан.",
}

TRANSFORM_NAMES = {
    "invisible": "убирает невидимые символы", "nfc": "выравнивает Юникод",
    "spaces": "лишние пробелы", "ellipsis": "многоточия", "dashes": "тире",
    "quotes": "кавычки-ёлочки",
}

CONTENT_NAMES = {
    "wardrobe": "костюмы", "scenes": "фоны", "poses": "позы",
    "modifiers": "детали кадра", "scene_catalog": "сценарии",
    "scenario_catalog": "сценарии", "draw_ideas": "идеи снимков",
    "extra": "материалы 18+",
}


@dataclass(frozen=True)
class Permission:
    id: str
    label: str
    detail: str = ""
    loud: bool = False
    danger: bool = False
    risks: tuple[str, ...] = ()
    note: str = ""

    def as_dict(self) -> dict:
        return {"id": self.id, "label": self.label, "detail": self.detail,
                "loud": self.loud, "danger": self.danger, "risks": list(self.risks),
                "note": self.note}


def permission(pid: str, detail: str = "") -> Permission:
    return Permission(pid, _LABELS.get(pid, pid), detail, pid in LOUD,
                      pid in DANGEROUS, RISKS.get(pid, ()), NOTES.get(pid, ""))


MAX_TOOLS = 8
MAX_SETTINGS = 20
MAX_MARKUP = 8
MAX_TOOL_SCHEMA_BYTES = 8 * 1024
MAX_RESULT_CHARS = 4000
MAX_PROMPT_CHARS = 1500
MAX_NOTICE_CHARS = 200
MAX_STORAGE_BYTES = 256 * 1024
MAX_ARGS_BYTES = 1024
MAX_PANEL_NODES = 50
MAX_PANEL_DEPTH = 3
MAX_PANEL_TEXT = 200
MAX_PANEL_LABEL = 60
MAX_LIST_ITEMS = 20
MAX_COMMANDS = 8
MAX_REPLY_CHARS = 1000
MAX_CONFIRM_CHARS = 200
MAX_BOARD_COLS = 12
MAX_BOARD_CELLS = 144
MAX_CELL_TEXT = 4
BOARD_TONES = ("", "a", "b")
PANEL_WIDTH = (8, 16)
MAX_TIMERS = 4
MIN_AFTER_S = 1.0
MIN_EVERY_S = 5.0
MAX_AFTER_S = 6 * 3600
TIMER_ID = re.compile(r"[a-z0-9_]{1,30}")
IMAGE_SIDE = (8, 320)
MAX_DIALOG_TITLE = 60
MAX_DIALOG_TEXT = 300
MAX_DIALOG_BUTTON = 20
MAX_CHOICES = 12
MAX_INPUT_CHARS = 500
DEFAULT_INPUT_CHARS = 100
ASK_TTL_S = 30 * 60
FILE_EXT = ("json", "txt", "csv", "md")
FILE_NAME = re.compile(r"[\w .()\-]{1,60}", re.UNICODE)
MAX_EXPORT_BYTES = 1024 * 1024
MAX_IMPORT_BYTES = 512 * 1024
TRANSFORM_CLEAN = ("invisible", "nfc", "spaces", "ellipsis", "dashes", "quotes")
MAX_REPLACE = 32
MAX_REPLACE_CHARS = 100
MAX_FILTER_RULES = 64
MAX_FILTER_FROM = 60
MAX_FILTER_TO = 100
FILTER_WORD = ("", "start", "whole")
FILTER_FORBIDDEN = "⟦⟧<>{}`"
MAX_OUTPUT_CHARS = 20000
MAX_OUTPUT_CALLS = 3
MAX_OUTPUT_TOOLS = 8
MAX_CALL_ARGS_BYTES = 4096
INPUT_LAYERS = ("screen", "model", "history")
INPUT_LAYER_NAMES = {"screen": "экран", "model": "модель", "history": "история"}
MAX_INPUT_CHARS = 20000
MAX_INTERACTIONS = 8
MAX_INTERACTION_TITLE = 40
MAX_INTERACTION_TOKEN = 60
MAX_INTERACTION_MODEL = 600
INTERACTION_ID = re.compile(r"[a-z][a-z0-9_]{1,30}")
INTERACTION_PREFIX = "действие:"
INTERACTION_FIELDS = ("{name}", "{name_acc}")
MAX_CONTEXT_EDITS = 512
MAX_CONTEXT_TEXT = 50000
MAX_SYSTEM_CHARS = 400000
MAX_TAIL_CHARS = 100000

ZONE_SESSION = "session"
ZONE_REFLECTION = "reflection"
ZONE_OTHER = "other"
ZONES = (ZONE_SESSION, ZONE_REFLECTION, ZONE_OTHER)
SCOPE_ALL = "all"
SCOPE_WORDS = (ZONE_SESSION, ZONE_REFLECTION, SCOPE_ALL)
ZONE_NAMES = {ZONE_SESSION: "в разговоре", ZONE_REFLECTION: "в рефлексии",
              ZONE_OTHER: "в служебных запросах"}
DEFAULT_SCOPE = frozenset({ZONE_SESSION})
SCOPED_PERMS = (PERM_FILTER, PERM_OUTPUT, PERM_INPUT_FILTER, PERM_INTERACTIONS,
                PERM_EDIT_CONTEXT, PERM_EDIT_PROMPT, PERM_MASK)
SCOPE_RISKS = {
    ZONE_REFLECTION: "Работает и в рефлексии: что он там поменяет, персонаж запомнит "
                     "насовсем.",
    ZONE_OTHER: "Работает и в служебных запросах: подбор тегов для снимков, оценка "
                "настроения, поиск по памяти, правка грамматики.",
}
MAX_EDIT_CALLS = 16
MAX_MASK = 16
OUTPUT_FORBIDDEN_TOOLS = frozenset({
    "web_search", "read_url", "api_request", "view_image", "get_weather",
    "search_images", "search_anime_art", "open_anime_art", "open_url", "open_app",
    "play_video", "set_image_source"})

TOOL_NAME = re.compile(r"[a-z][a-z0-9_]{2,40}")
HANDLER_NAME = re.compile(r"[a-z][a-z0-9_]{0,40}")
SETTING_KEY = re.compile(r"[a-z][a-z0-9_]{0,30}")
SETTING_TYPES = ("toggle", "select", "range")
COMMAND_NAME = re.compile(r"[a-z][a-z0-9_]{1,30}")
RESERVED_COMMANDS = frozenset({
    "help", "reset", "end", "sleep", "memory", "style", "stats", "fast", "fastpost",
    "prepare", "mood", "rating", "nsfw", "tickets", "spheres", "tier", "grammar",
    "reflect", "proactive", "scenario", "reembed", "draw", "portrait", "memdump",
    "persona", "state", "setup", "chars", "records", "prompt", "axis", "loops",
    "prefs", "polish", "sysnotification", "pic"})

ASSET_DIR = "assets"
ASSET_TYPES = {
    ".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg",
    ".webp": "image/webp", ".gif": "image/gif",
    ".ogg": "audio/ogg", ".mp3": "audio/mpeg", ".wav": "audio/wav",
    ".woff2": "font/woff2",
}
IMAGE_EXT = (".png", ".jpg", ".jpeg", ".webp", ".gif")
AUDIO_EXT = (".ogg", ".mp3", ".wav")
FONT_EXT = (".woff2",)
MAX_ASSET_BYTES = 2 * 1024 * 1024
MAX_ASSETS_BYTES = 20 * 1024 * 1024
_ASSET_RX = re.compile(r"assets/(?:[A-Za-z0-9_-]+/){0,3}[A-Za-z0-9_-]+\.[a-z0-9]+")


def check_asset(path, kinds: tuple[str, ...] = tuple(ASSET_TYPES)) -> str:
    if not isinstance(path, str) or not _ASSET_RX.fullmatch(path):
        return "путь — assets/имя.расширение (латиница, цифры, _ и -)"
    ext = "." + path.rsplit(".", 1)[-1]
    if ext not in kinds:
        return "тип файла — один из " + ", ".join(k.lstrip(".") for k in kinds)
    return ""

MARKER_LEN = (1, 6)
_MARKER_FORBIDDEN = re.compile(r"[\w\s*%`⟦⟧<>&\"'\\]", re.UNICODE)
COLOR_HEX = re.compile(r"#(?:[0-9a-fA-F]{3}|[0-9a-fA-F]{4}|[0-9a-fA-F]{6}|[0-9a-fA-F]{8})")
MARKUP_EFFECTS = ("", "warp", "glow", "shake")


def json_size(value) -> int:
    return len(json.dumps(value, ensure_ascii=False, separators=(",", ":")).encode("utf-8"))


@dataclass
class ManifestApi:
    code: str = ""
    declared: list[str] = field(default_factory=list)
    tools: list[dict] = field(default_factory=list)
    settings: list[dict] = field(default_factory=list)
    markup: list[dict] = field(default_factory=list)
    commands: list[dict] = field(default_factory=list)
    transform: dict | None = None
    filter: list[dict] = field(default_factory=list)
    mask: list[dict] = field(default_factory=list)
    output_tools: list[str] = field(default_factory=list)
    input_filter: dict | None = None
    interactions: list[dict] = field(default_factory=list)
    scope: dict = field(default_factory=dict)
    errors: list[str] = field(default_factory=list)

    def zones(self, perm: str) -> frozenset:
        return self.scope.get(perm, DEFAULT_SCOPE)

    def in_scope(self, perm: str, zone: str) -> bool:
        return zone in self.zones(perm)


MANIFEST_API_FIELDS = ("code", "permissions", "tools", "settings", "markup", "commands",
                       "transform", "filter", "output", "input_filter", "interactions",
                       "mask", "scope")


def parse_manifest_api(data: dict) -> ManifestApi:
    out = ManifestApi()
    data = data or {}
    out.code = str(data.get("code") or "").strip()

    raw = data.get("permissions") or []
    if not isinstance(raw, (list, tuple)):
        out.errors.append("permissions — не список")
        raw = []
    for p in raw:
        p = str(p).strip()
        if p in (PERM_CONTENT, PERM_NSFW):
            out.errors.append(f"разрешение «{p}» не объявляется: оно следует из манифеста")
        elif p not in DECLARABLE:
            out.errors.append(f"незнакомое разрешение «{p}»")
        elif p not in out.declared:
            out.declared.append(p)

    out.tools = _parse_tools(data.get("tools"), out)
    out.settings = _parse_settings(data.get("settings"), out)
    out.markup = _parse_markup(data.get("markup"), out)
    out.commands = _parse_commands(data.get("commands"), out)
    out.transform = _parse_transform(data.get("transform"), out)
    out.filter = _parse_filter(data.get("filter"), out)
    out.mask = _parse_mask(data.get("mask"), out)
    out.output_tools = _parse_output(data.get("output"), out)
    out.input_filter = _parse_input_filter(data.get("input_filter"), out)
    out.interactions = _parse_interactions(data.get("interactions"), out)

    if out.tools and PERM_TOOLS not in out.declared:
        out.errors.append("инструменты без разрешения tools")
    if out.markup and PERM_MARKUP not in out.declared:
        out.errors.append("разметка без разрешения markup")
    if out.commands and PERM_COMMANDS not in out.declared:
        out.errors.append("команды без разрешения commands")
    if out.transform and PERM_TRANSFORM not in out.declared:
        out.errors.append("transform без разрешения transform")
    if PERM_TRANSFORM in out.declared and data.get("transform") is None:
        out.errors.append("разрешение transform без поля transform")
    if out.filter and PERM_FILTER not in out.declared:
        out.errors.append("filter без разрешения filter")
    if PERM_FILTER in out.declared and data.get("filter") is None:
        out.errors.append("разрешение filter без поля filter")
    if data.get("output") is not None and PERM_OUTPUT not in out.declared:
        out.errors.append("output без разрешения output")
    if PERM_EDIT_CALLS in out.declared and PERM_OUTPUT not in out.declared:
        out.errors.append("edit_calls работает в хуке output — нужно и разрешение output")
    for fld, perm in (("input_filter", PERM_INPUT_FILTER), ("interactions", PERM_INTERACTIONS),
                      ("mask", PERM_MASK)):
        if data.get(fld) is not None and perm not in out.declared:
            out.errors.append(f"{fld} без разрешения {perm}")
        if perm in out.declared and data.get(fld) is None:
            out.errors.append(f"разрешение {perm} без поля {fld}")
    out.scope = _parse_scope(data.get("scope"), out)
    needs_code = set(out.declared) - {PERM_MARKUP, PERM_PROMPT, PERM_TRANSFORM, PERM_FILTER,
                                      PERM_INPUT_FILTER, PERM_INTERACTIONS, PERM_MASK}
    if (needs_code or out.tools or out.commands) and not out.code:
        out.errors.append("разрешения для кода без файла code")
    return out


def _parse_tools(raw, out: ManifestApi) -> list[dict]:
    if raw is None:
        return []
    if not isinstance(raw, (list, tuple)):
        out.errors.append("tools — не список")
        return []
    tools: list[dict] = []
    for item in raw[:MAX_TOOLS + 1]:
        if not isinstance(item, dict):
            out.errors.append(f"инструмент {item!r} — не словарь")
            continue
        name = str(item.get("name") or "")
        desc = str(item.get("description") or "").strip()
        params = item.get("parameters") or {"type": "object", "properties": {}}
        if not TOOL_NAME.fullmatch(name):
            out.errors.append(f"инструмент «{name}»: имя — латиница, цифры, _ (3–41 знак)")
            continue
        if not desc or len(desc) > 1000:
            out.errors.append(f"инструмент «{name}»: описание пустое или длиннее 1000")
            continue
        if not isinstance(params, dict) or params.get("type") != "object":
            out.errors.append(f"инструмент «{name}»: parameters — JSON-схема с type: object")
            continue
        if json_size(params) > MAX_TOOL_SCHEMA_BYTES:
            out.errors.append(f"инструмент «{name}»: схема больше 8 КБ")
            continue
        if any(t["name"] == name for t in tools):
            out.errors.append(f"инструмент «{name}» повторяется")
            continue
        tools.append({"name": name, "description": desc, "parameters": params})
    if len(tools) > MAX_TOOLS:
        out.errors.append(f"инструментов больше {MAX_TOOLS}")
        tools = tools[:MAX_TOOLS]
    return tools


def _parse_commands(raw, out: ManifestApi) -> list[dict]:
    if raw is None:
        return []
    if not isinstance(raw, (list, tuple)):
        out.errors.append("commands — не список")
        return []
    res: list[dict] = []
    for item in raw[:MAX_COMMANDS + 1]:
        if not isinstance(item, dict):
            out.errors.append(f"команда {item!r} — не словарь")
            continue
        name = str(item.get("name") or "").lstrip("/")
        desc = str(item.get("description") or "").strip()
        usage = str(item.get("usage") or "").strip()
        if not COMMAND_NAME.fullmatch(name):
            out.errors.append(f"команда «{name}»: имя — латиница, цифры, _ (2–31 знак)")
            continue
        if name in RESERVED_COMMANDS:
            out.errors.append(f"команда «/{name}» уже есть в приложении")
            continue
        if not desc or len(desc) > 200:
            out.errors.append(f"команда «/{name}»: описание пустое или длиннее 200")
            continue
        if len(usage) > 60:
            out.errors.append(f"команда «/{name}»: usage длиннее 60")
            continue
        if any(c["name"] == name for c in res):
            out.errors.append(f"команда «/{name}» повторяется")
            continue
        res.append({"name": name, "description": desc, "usage": usage})
    if len(res) > MAX_COMMANDS:
        out.errors.append(f"команд больше {MAX_COMMANDS}")
        res = res[:MAX_COMMANDS]
    return res


def _parse_transform(raw, out: ManifestApi) -> dict | None:
    if raw is None:
        return None
    if not isinstance(raw, dict):
        out.errors.append("transform — не словарь")
        return None
    clean = raw.get("clean") or []
    if not isinstance(clean, (list, tuple)):
        out.errors.append("transform.clean — не список")
        return None
    bad = [str(c) for c in clean if c not in TRANSFORM_CLEAN]
    if bad:
        out.errors.append(f"transform.clean: незнакомое {', '.join(bad)} "
                          f"(есть: {', '.join(TRANSFORM_CLEAN)})")
        return None
    rules = raw.get("replace") or []
    if not isinstance(rules, (list, tuple)):
        out.errors.append("transform.replace — не список")
        return None
    if len(rules) > MAX_REPLACE:
        out.errors.append(f"transform.replace: замен больше {MAX_REPLACE}")
        return None
    res: list[dict] = []
    for r in rules:
        if not isinstance(r, dict) or not isinstance(r.get("from"), str) \
                or not isinstance(r.get("to", ""), str):
            out.errors.append(f"transform.replace: {r!r} — нужно {{from: строка, to: строка}}")
            return None
        src, dst = r["from"], r.get("to", "")
        if not src.strip() or len(src) > MAX_REPLACE_CHARS or len(dst) > MAX_REPLACE_CHARS:
            out.errors.append(f"transform.replace «{src[:20]}»: from — 1–{MAX_REPLACE_CHARS} знаков, "
                              f"to — до {MAX_REPLACE_CHARS}")
            return None
        if "://" in dst or "www." in dst.lower():
            out.errors.append(f"transform.replace «{src[:20]}»: ссылки в замене нельзя")
            return None
        if any(ch in src + dst for ch in "⟦⟧`"):
            out.errors.append(f"transform.replace «{src[:20]}»: знаки ⟦ ⟧ и ` нельзя")
            return None
        res.append({"from": src, "to": dst})
    if not clean and not res:
        return None
    seen = [c for c in TRANSFORM_CLEAN if c in clean]
    return {"clean": seen, "replace": res}


def _parse_filter(raw, out: ManifestApi, name: str = "filter") -> list[dict]:
    if raw is None:
        return []
    if not isinstance(raw, (list, tuple)):
        out.errors.append(f"{name} — не список")
        return []
    if len(raw) > MAX_FILTER_RULES:
        out.errors.append(f"{name}: правил больше {MAX_FILTER_RULES}")
        return []
    rules: list[dict] = []
    for r in raw:
        if not isinstance(r, dict) or not isinstance(r.get("from"), str) \
                or not isinstance(r.get("to", ""), str):
            out.errors.append(f"{name}: {r!r} — нужно {{from: строка, to: строка}}")
            return []
        src, dst, word = r["from"], r.get("to", ""), r.get("word") or ""
        if not src.strip() or len(src) > MAX_FILTER_FROM or len(dst) > MAX_FILTER_TO:
            out.errors.append(f"{name} «{src[:20]}»: from — 1–{MAX_FILTER_FROM} знаков, "
                              f"to — до {MAX_FILTER_TO}")
            return []
        if word not in FILTER_WORD:
            out.errors.append(f"{name} «{src[:20]}»: word — start или whole")
            return []
        if any(ch in src + dst for ch in FILTER_FORBIDDEN):
            out.errors.append(f"{name} «{src[:20]}»: знаки {' '.join(FILTER_FORBIDDEN)} нельзя")
            return []
        if "://" in dst or "www." in dst.lower():
            out.errors.append(f"{name} «{src[:20]}»: ссылки в замене нельзя")
            return []
        if src.lower() in dst.lower():
            out.errors.append(f"{name} «{src[:20]}»: замена содержит саму строку")
            return []
        rules.append({"from": src, "to": dst, "word": word})
    return rules


def _parse_mask(raw, out: ManifestApi) -> list[dict]:
    if raw is None:
        return []
    if not isinstance(raw, (list, tuple)) or not raw or len(raw) > MAX_MASK:
        out.errors.append(f"mask — список из 1–{MAX_MASK} пар {{from, to}}")
        return []
    rules: list[dict] = []
    for r in raw:
        src, dst = (r.get("from"), r.get("to")) if isinstance(r, dict) else (None, None)
        if not (isinstance(src, str) and isinstance(dst, str) and len(src) == len(dst) == 1):
            out.errors.append(f"mask: {r!r} — нужно {{from: один знак, to: один знак}}")
            return []
        if src.isalnum() or not src.isprintable() or src in "\"\\":
            out.errors.append(f"mask «{src}»: from — пробел или знак препинания, "
                              "кроме кавычки \" и обратной черты")
            return []
        if dst.isascii() or unicodedata.category(dst)[0] not in "SPZ":
            out.errors.append(f"mask «{src}»: to — знак вне ASCII, не буква и не цифра")
            return []
        rules.append({"from": src, "to": dst})
    used = [r["from"] for r in rules] + [r["to"] for r in rules]
    if len(set(used)) != len(used):
        out.errors.append("mask: знаки повторяются — подмену нельзя было бы вернуть")
        return []
    return rules


def _parse_scope(raw, out: ManifestApi) -> dict:
    if raw is None:
        return {}
    if not isinstance(raw, dict):
        out.errors.append("scope — объект {разрешение: охват}")
        return {}
    res: dict[str, frozenset] = {}
    for perm, val in raw.items():
        perm = str(perm).strip()
        if perm not in SCOPED_PERMS:
            out.errors.append(f"scope: у «{perm}» охвата нет — он есть у "
                              + ", ".join(SCOPED_PERMS))
            continue
        if perm not in out.declared:
            out.errors.append(f"scope: разрешение {perm} не объявлено")
            continue
        words = [val] if isinstance(val, str) else val
        if (not isinstance(words, (list, tuple)) or not words
                or any(not isinstance(w, str) or w.strip() not in SCOPE_WORDS for w in words)):
            out.errors.append(f"scope {perm}: охват — session, reflection, all или их список")
            continue
        zones: set[str] = set()
        for w in words:
            w = w.strip()
            zones |= set(ZONES) if w == SCOPE_ALL else {w}
        res[perm] = frozenset(zones)
    return res


def scope_text(zones) -> str:
    return ", ".join(ZONE_NAMES[z] for z in ZONES if z in zones)


def _parse_input_filter(raw, out: ManifestApi) -> dict | None:
    if raw is None:
        return None
    if not isinstance(raw, dict):
        out.errors.append("input_filter — объект {where, rules}")
        return None
    where = raw.get("where", list(INPUT_LAYERS))
    if isinstance(where, str):
        where = [where]
    if not isinstance(where, (list, tuple)) or not where \
            or any(w not in INPUT_LAYERS for w in where):
        out.errors.append("input_filter: where — список из screen, model, history")
        return None
    rules = _parse_filter(raw.get("rules"), out, "input_filter")
    if not rules:
        if raw.get("rules") is None:
            out.errors.append("input_filter без правил rules")
        return None
    return {"where": [w for w in INPUT_LAYERS if w in where], "rules": rules}


def _interaction_text(value, limit: int, what: str, iid: str, out: ManifestApi) -> str | None:
    if not isinstance(value, str) or not value.strip():
        out.errors.append(f"действие «{iid}»: {what} — непустая строка")
        return None
    v = " ".join(value.split())
    bare = v
    for f in INTERACTION_FIELDS:
        bare = bare.replace(f, "")
    if len(v) > limit:
        out.errors.append(f"действие «{iid}»: {what} длиннее {limit} знаков")
        return None
    if any(ch in bare for ch in "⟦⟧{}`<>"):
        out.errors.append(f"действие «{iid}»: в {what} нельзя знаков ⟦ ⟧ {{ }} ` < > "
                          "(кроме {name} и {name_acc})")
        return None
    if "://" in v or "www." in v.lower():
        out.errors.append(f"действие «{iid}»: ссылки в {what} нельзя")
        return None
    return v


def _parse_interactions(raw, out: ManifestApi) -> list[dict]:
    if raw is None:
        return []
    if not isinstance(raw, (list, tuple)):
        out.errors.append("interactions — не список")
        return []
    if len(raw) > MAX_INTERACTIONS:
        out.errors.append(f"interactions: действий больше {MAX_INTERACTIONS}")
        return []
    res: list[dict] = []
    for item in raw:
        if not isinstance(item, dict):
            out.errors.append(f"interactions: {item!r} — нужно {{id, title, token, model}}")
            return []
        iid = str(item.get("id") or "")
        if not INTERACTION_ID.fullmatch(iid):
            out.errors.append(f"действие «{iid}»: id — латиница, цифры, _ (2–31 знак)")
            return []
        if any(r["id"] == iid for r in res):
            out.errors.append(f"действие «{iid}» повторяется")
            return []
        title = _interaction_text(item.get("title"), MAX_INTERACTION_TITLE, "title", iid, out)
        token = _interaction_text(item.get("token"), MAX_INTERACTION_TOKEN, "token", iid, out)
        model = _interaction_text(item.get("model"), MAX_INTERACTION_MODEL, "model", iid, out)
        if title is None or token is None or model is None:
            return []
        if token.lower().startswith(("жест:", INTERACTION_PREFIX)):
            out.errors.append(f"действие «{iid}»: token пишется без префикса")
            return []
        if any(r["token"] == token for r in res):
            out.errors.append(f"действие «{iid}»: такой token уже есть")
            return []
        menu = item.get("menu", True)
        if not isinstance(menu, bool):
            out.errors.append(f"действие «{iid}»: menu — true или false")
            return []
        entry = {"id": iid, "title": title, "token": token, "model": model}
        if not menu:
            entry["menu"] = False
        res.append(entry)
    return res


def _parse_output(raw, out: ManifestApi) -> list[str]:
    if raw is None:
        return []
    if not isinstance(raw, dict):
        out.errors.append("output — не словарь")
        return []
    tools = raw.get("tools") or []
    if not isinstance(tools, (list, tuple)) or len(tools) > MAX_OUTPUT_TOOLS:
        out.errors.append(f"output.tools — список до {MAX_OUTPUT_TOOLS} имён")
        return []
    names: list[str] = []
    for t in tools:
        if not isinstance(t, str) or not TOOL_NAME.fullmatch(t):
            out.errors.append(f"output.tools: {t!r} — не имя инструмента")
            return []
        if t in OUTPUT_FORBIDDEN_TOOLS:
            out.errors.append(f"output.tools: {t} — сеть и внешние программы хуку недоступны")
            return []
        if t not in names:
            names.append(t)
    return names


def _num(v) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def _parse_settings(raw, out: ManifestApi) -> list[dict]:
    if raw is None:
        return []
    if not isinstance(raw, (list, tuple)):
        out.errors.append("settings — не список")
        return []
    res: list[dict] = []
    for item in raw[:MAX_SETTINGS]:
        if not isinstance(item, dict):
            out.errors.append(f"настройка {item!r} — не словарь")
            continue
        key = str(item.get("key") or "")
        kind = str(item.get("type") or "")
        label = str(item.get("label") or key).strip()[:80]
        if not SETTING_KEY.fullmatch(key) or any(s["key"] == key for s in res):
            out.errors.append(f"настройка «{key}»: плохой или повторный ключ")
            continue
        if kind not in SETTING_TYPES:
            out.errors.append(f"настройка «{key}»: тип — toggle, select или range")
            continue
        s = {"key": key, "type": kind, "label": label}
        default = item.get("default")
        if kind == "toggle":
            s["default"] = bool(default)
        elif kind == "select":
            opts = []
            for o in (item.get("options") or [])[:20]:
                if isinstance(o, dict):
                    opts.append({"value": str(o.get("value", "")),
                                 "label": str(o.get("label", o.get("value", "")))[:60]})
                else:
                    opts.append({"value": str(o), "label": str(o)[:60]})
            values = [o["value"] for o in opts]
            if not opts:
                out.errors.append(f"настройка «{key}»: select без options")
                continue
            s["options"] = opts
            s["default"] = str(default) if str(default) in values else values[0]
        else:
            lo, hi, step = item.get("min", 0), item.get("max", 100), item.get("step", 1)
            if not (_num(lo) and _num(hi) and _num(step)) or hi <= lo or step <= 0:
                out.errors.append(f"настройка «{key}»: range — числа min < max, step > 0")
                continue
            s.update(min=lo, max=hi, step=step)
            s["default"] = default if _num(default) and lo <= default <= hi else lo
        res.append(s)
    return res


def check_marker(marker: str) -> str:
    if not isinstance(marker, str) or not (MARKER_LEN[0] <= len(marker) <= MARKER_LEN[1]):
        return f"маркер — строка {MARKER_LEN[0]}–{MARKER_LEN[1]} знака"
    if _MARKER_FORBIDDEN.search(marker):
        return ("в маркере нельзя буквы, цифры, пробелы и знаки встроенной разметки "
                "(* _ % ` ⟦ ⟧ < > & кавычки \\)")
    return ""


def _parse_markup(raw, out: ManifestApi) -> list[dict]:
    if raw is None:
        return []
    if not isinstance(raw, (list, tuple)):
        out.errors.append("markup — не список")
        return []
    res: list[dict] = []
    for item in raw[:MAX_MARKUP]:
        if not isinstance(item, dict):
            out.errors.append(f"правило разметки {item!r} — не словарь")
            continue
        marker = item.get("marker")
        close = item.get("close")
        why = check_marker(marker) or (check_marker(close) if close is not None else "")
        if why:
            out.errors.append(f"разметка «{marker}»: {why}")
            continue
        style = item.get("style") or {}
        if not isinstance(style, dict):
            out.errors.append(f"разметка «{marker}»: style — не словарь")
            continue
        rule = {"marker": marker}
        if close is not None and close != marker:
            rule["close"] = close
        color = style.get("color")
        if color is not None:
            if not isinstance(color, str) or not COLOR_HEX.fullmatch(color):
                out.errors.append(f"разметка «{marker}»: цвет — только #hex")
                continue
            rule["color"] = color
        weight = style.get("weight")
        if weight is not None:
            if not _num(weight) or not 100 <= weight <= 900:
                out.errors.append(f"разметка «{marker}»: weight — число 100–900")
                continue
            rule["weight"] = int(weight)
        if style.get("italic"):
            rule["italic"] = True
        font = style.get("font")
        if font is not None:
            why = check_asset(font, FONT_EXT)
            if why:
                out.errors.append(f"разметка «{marker}»: шрифт — {why}")
                continue
            rule["font"] = font
        effect = style.get("effect", "") or ""
        if effect not in MARKUP_EFFECTS:
            out.errors.append(f"разметка «{marker}»: эффект — один из {', '.join(e for e in MARKUP_EFFECTS if e)}")
            continue
        rule["effect"] = effect
        if any(r["marker"] == marker for r in res):
            out.errors.append(f"разметка «{marker}» повторяется")
            continue
        res.append(rule)
    return res


def requested(addon, *, overrides: list[str] | None = None) -> list[Permission]:
    perms: dict[str, Permission] = {}
    content_keys = [k for k in (addon.content or {}) if (addon.content or {}).get(k)]
    if content_keys:
        names = []
        for k in content_keys:
            n = CONTENT_NAMES.get(k, k)
            if n not in names:
                names.append(n)
        detail = ", ".join(names)
        if overrides:
            detail += "; заменяет: " + ", ".join(overrides[:12])
            if len(overrides) > 12:
                detail += f" и ещё {len(overrides) - 12}"
        perms[PERM_CONTENT] = permission(PERM_CONTENT, detail)
    if addon.id == NSFW_ADDON_ID and nsfw_fields(addon):
        perms[PERM_NSFW] = permission(PERM_NSFW)
    api = addon.api
    has_static = bool(addon.prompt_fragment or addon.prompt_fragments
                      or addon.reflection_prompt_fragment)
    if has_static or PERM_PROMPT in api.declared:
        perms[PERM_PROMPT] = permission(PERM_PROMPT)
    for pid in api.declared:
        if pid == PERM_PROMPT:
            continue
        detail = ""
        if pid == PERM_TOOLS and api.tools:
            detail = ", ".join(t["name"] for t in api.tools)
        elif pid == PERM_COMMANDS and api.commands:
            detail = ", ".join("/" + c["name"] for c in api.commands)
        elif pid == PERM_MARKUP and api.markup:
            detail = ", ".join(f"{r['marker']} … {r.get('close', r['marker'])}"
                               for r in api.markup)
        elif pid == PERM_TRANSFORM and api.transform:
            parts = [TRANSFORM_NAMES[c] for c in api.transform["clean"]]
            n = len(api.transform["replace"])
            if n:
                parts.append(f"замен слов: {n}")
            detail = ", ".join(parts)
        elif pid == PERM_FILTER and api.filter:
            shown = ", ".join(f"«{r['from']}» → «{r['to']}»" for r in api.filter[:4])
            detail = f"правил: {len(api.filter)}; {shown}" + (" …" if len(api.filter) > 4 else "")
        elif pid == PERM_MASK and api.mask:
            detail = (", ".join(f"{_char_name(r['from'])} → {_char_name(r['to'])}"
                                for r in api.mask[:4]) + (" …" if len(api.mask) > 4 else "")
                      + "; текст запроса становится длиннее в токенах, это не шифрование")
        elif pid == PERM_OUTPUT:
            detail = ("сам вызывает: " + ", ".join(api.output_tools) if api.output_tools
                      else "сам инструменты не вызывает")
        elif pid == PERM_EDIT_CALLS:
            detail = "любые инструменты, и сеть тоже"
        elif pid == PERM_INPUT_FILTER and api.input_filter:
            rules = api.input_filter["rules"]
            where = ", ".join(INPUT_LAYER_NAMES[w] for w in api.input_filter["where"])
            shown = ", ".join(f"«{r['from']}» → «{r['to']}»" for r in rules[:4])
            detail = (f"где: {where}; правил: {len(rules)}; {shown}"
                      + (" …" if len(rules) > 4 else ""))
        elif pid == PERM_INTERACTIONS and api.interactions:
            detail = ", ".join(i["title"] for i in api.interactions)
            if api.code and PERM_PANEL in api.declared:
                detail += "; виджет аддона может отправить их персонажу по вашему щелчку"
        elif pid == PERM_EDIT_CONTEXT:
            detail = "текст любых реплик; добавить или убрать реплику нельзя"
        elif pid == PERM_EDIT_PROMPT:
            detail = "характер, правила, найденное в памяти, подсказки хода"
        perms[pid] = _with_scope(permission(pid, detail), api.zones(pid))
    return [perms[p] for p in ORDER if p in perms]


def _char_name(ch: str) -> str:
    if ch == " ":
        return "пробел"
    blank = unicodedata.category(ch)[0] == "Z" or ch == "\u2800"
    return f"U+{ord(ch):04X}" if blank else f"«{ch}»"


def _with_scope(perm: Permission, zones) -> Permission:
    if perm.id not in SCOPED_PERMS or zones == DEFAULT_SCOPE:
        return perm
    where = "где: " + scope_text(zones)
    detail = f"{perm.detail}; {where}" if perm.detail else where
    risks = perm.risks
    if perm.danger:
        risks = risks + tuple(SCOPE_RISKS[z] for z in (ZONE_REFLECTION, ZONE_OTHER)
                              if z in zones)
    return replace(perm, detail=detail, risks=risks)


def nsfw_fields(addon) -> bool:
    return ("nsfw" in (addon.raw_capabilities or [])
            or str(addon.raw_ceiling or "sfw") != "sfw")


KIND_TOOL = "tool"
KIND_EVENT = "event"
KIND_ACTION = "action"
KIND_PANEL = "panel"
KIND_COMMAND = "command"

EVENT_PROMPT = "prompt"
EVENT_TURN_START = "turn_start"
EVENT_TURN_END = "turn_end"
EVENT_TURN_CANCELLED = "turn_cancelled"
EVENT_TOOL_STARTED = "tool_started"
EVENT_TOOL_DONE = "tool_done"
EVENT_TIMER = "timer"
EVENT_OUTPUT = "output"
EVENT_INPUT = "input"
EVENT_CONTEXT = "context"
EVENTS = (EVENT_PROMPT, EVENT_TURN_START, EVENT_TURN_END, EVENT_TURN_CANCELLED,
          EVENT_TOOL_STARTED, EVENT_TOOL_DONE, EVENT_TIMER, EVENT_OUTPUT, EVENT_INPUT,
          EVENT_CONTEXT)
INLINE_EVENTS = (EVENT_PROMPT, EVENT_OUTPUT, EVENT_INPUT, EVENT_CONTEXT)
TOOL_EVENTS = (EVENT_TOOL_STARTED, EVENT_TOOL_DONE)


@dataclass
class Effects:
    result: str | None = None
    prompt: str | None = None
    storage: dict | None = None
    notice: str | None = None
    panel: bool = False
    timers: list[dict] = field(default_factory=list)
    sound: str | None = None
    reply: str | None = None
    dialog: dict | None = None
    export: dict | None = None
    import_: dict | None = None
    open_panel: bool = False
    interact: str | None = None
    text: str | None = None
    calls: list[dict] = field(default_factory=list)
    edit_calls: dict = field(default_factory=dict)
    input_screen: str | None = None
    input_model: str | None = None
    input_history: str | None = None
    intercept: bool = False
    intercept_reply: str | None = None
    ctx_edits: dict = field(default_factory=dict)
    ctx_system: str | None = None
    ctx_tail: str | None = None
    dropped: list[str] = field(default_factory=list)


_SIDE = frozenset({"storage", "notice", "panel", "timer", "sound"})
_ASK = frozenset({"dialog", "export", "import", "open_panel"})
_ALLOWED = {
    KIND_TOOL: {"result", "open_panel"} | _SIDE,
    (KIND_EVENT, EVENT_PROMPT): {"prompt"},
    KIND_ACTION: _SIDE | _ASK | {"interact"},
    KIND_COMMAND: {"reply"} | _SIDE | _ASK,
    (KIND_EVENT, EVENT_OUTPUT): {"text", "calls", "edit_calls"} | _SIDE,
    (KIND_EVENT, EVENT_INPUT): {"screen", "model", "history", "intercept"} | _SIDE,
    (KIND_EVENT, EVENT_CONTEXT): {"edits", "system", "tail"} | _SIDE,
    **{(KIND_EVENT, ev): set(_SIDE) for ev in EVENTS if ev not in INLINE_EVENTS},
}
_NEEDS = {"storage": PERM_STORAGE, "notice": PERM_NOTIFY, "panel": PERM_PANEL,
          "prompt": PERM_PROMPT, "timer": PERM_TIMERS, "sound": PERM_SOUND,
          "reply": PERM_COMMANDS, "dialog": PERM_DIALOGS, "export": PERM_FILES,
          "import": PERM_FILES, "open_panel": PERM_PANEL, "interact": PERM_INTERACTIONS,
          "text": PERM_OUTPUT,
          "calls": PERM_OUTPUT, "edit_calls": PERM_EDIT_CALLS,
          "screen": PERM_INPUT_SCREEN, "model": PERM_INPUT_MODEL,
          "history": PERM_INPUT_HISTORY, "intercept": PERM_INPUT_INTERCEPT,
          "edits": PERM_EDIT_CONTEXT, "system": PERM_EDIT_PROMPT, "tail": PERM_EDIT_PROMPT}


def clean_timers(value) -> tuple[list[dict], list[str]]:
    items = value if isinstance(value, (list, tuple)) else [value]
    out: list[dict] = []
    notes: list[str] = []
    for t in items[:MAX_TIMERS * 2]:
        if not isinstance(t, dict):
            notes.append("timer — объект {id, after|every|cancel}")
            continue
        tid = t.get("id")
        if not isinstance(tid, str) or not TIMER_ID.fullmatch(tid):
            notes.append("timer: id — латиница в нижнем регистре, цифры, _ (до 30)")
            continue
        if t.get("cancel"):
            out.append({"id": tid, "cancel": True})
            continue
        after, every = t.get("after"), t.get("every")
        if every is not None and (not _num(every) or not MIN_EVERY_S <= every <= MAX_AFTER_S):
            notes.append(f"timer «{tid}»: every — от {MIN_EVERY_S:g} до {MAX_AFTER_S} с")
            continue
        if after is None:
            after = every
        if after is None or not _num(after) or not MIN_AFTER_S <= after <= MAX_AFTER_S:
            notes.append(f"timer «{tid}»: after — от {MIN_AFTER_S:g} до {MAX_AFTER_S} с")
            continue
        out.append({"id": tid, "after": float(after),
                    "every": float(every) if every is not None else None})
    return out, notes


def clean_effects(kind: str, name: str, raw, granted: set[str]) -> Effects:
    eff = Effects()
    if kind == KIND_TOOL and isinstance(raw, str):
        raw = {"result": raw}
    if raw is None:
        raw = {}
    if not isinstance(raw, dict):
        eff.dropped.append(f"ответ — не объект ({type(raw).__name__})")
        return eff
    allowed = _ALLOWED.get(kind) or _ALLOWED.get((kind, name)) or set()
    for key, value in raw.items():
        if key not in allowed:
            eff.dropped.append(f"«{key}» здесь не принимается")
            continue
        need = _NEEDS.get(key)
        if need and need not in granted:
            eff.dropped.append(f"«{key}» без разрешения {need}")
            continue
        if key == "result":
            if not isinstance(value, (str, int, float)) or isinstance(value, bool):
                eff.dropped.append("result — не строка")
                continue
            eff.result = str(value)[:MAX_RESULT_CHARS]
        elif key == "prompt":
            if value is None:
                continue
            if not isinstance(value, str):
                eff.dropped.append("prompt — не строка")
                continue
            eff.prompt = value.strip()[:MAX_PROMPT_CHARS] or None
        elif key == "storage":
            if not isinstance(value, dict):
                eff.dropped.append("storage — не объект")
                continue
            try:
                size = json_size(value)
            except (TypeError, ValueError):
                eff.dropped.append("storage не переводится в JSON")
                continue
            if size > MAX_STORAGE_BYTES:
                eff.dropped.append(f"storage больше {MAX_STORAGE_BYTES // 1024} КБ")
                continue
            eff.storage = value
        elif key == "notice":
            if not isinstance(value, str) or not value.strip():
                eff.dropped.append("notice — не строка")
                continue
            eff.notice = value.strip()[:MAX_NOTICE_CHARS]
        elif key == "panel":
            eff.panel = bool(value)
        elif key == "timer":
            timers, notes = clean_timers(value)
            eff.timers = timers
            eff.dropped.extend(notes)
        elif key == "sound":
            why = check_asset(value, AUDIO_EXT)
            if why:
                eff.dropped.append(f"sound: {why}")
                continue
            eff.sound = value
        elif key == "reply":
            if not isinstance(value, (str, int, float)) or isinstance(value, bool):
                eff.dropped.append("reply — не строка")
                continue
            eff.reply = str(value).strip()[:MAX_REPLY_CHARS] or None
        elif key == "dialog":
            eff.dialog, why = clean_dialog(value)
            if why:
                eff.dropped.append(f"dialog: {why}")
        elif key == "export":
            eff.export, why = clean_export(value)
            if why:
                eff.dropped.append(f"export: {why}")
        elif key == "import":
            eff.import_, why = clean_import(value)
            if why:
                eff.dropped.append(f"import: {why}")
        elif key == "open_panel":
            eff.open_panel = bool(value)
        elif key == "interact":
            if value is None or value is False:
                continue
            if not isinstance(value, str) or not INTERACTION_ID.fullmatch(value):
                eff.dropped.append("interact — id действия из interactions манифеста")
                continue
            eff.interact = value
        elif key == "text":
            if value is None:
                continue
            if not isinstance(value, str):
                eff.dropped.append("text — не строка")
                continue
            if len(value) > MAX_OUTPUT_CHARS:
                eff.dropped.append(f"text длиннее {MAX_OUTPUT_CHARS} знаков")
                continue
            eff.text = value
        elif key == "calls":
            eff.calls, notes = clean_calls(value)
            eff.dropped.extend(notes)
        elif key == "edit_calls":
            eff.edit_calls, notes = clean_call_edits(value)
            eff.dropped.extend(notes)
        elif key in ("screen", "model", "history"):
            if value is None:
                continue
            if not isinstance(value, str):
                eff.dropped.append(f"{key} — не строка")
                continue
            if not value.strip():
                eff.dropped.append(f"{key}: пустой текст не принимается — "
                                   "забрать сообщение можно через intercept")
                continue
            if len(value) > MAX_INPUT_CHARS:
                eff.dropped.append(f"{key} длиннее {MAX_INPUT_CHARS} знаков")
                continue
            setattr(eff, f"input_{key}", value)
        elif key == "intercept":
            if value is None or value is False:
                continue
            if value is True:
                eff.intercept = True
            elif isinstance(value, str):
                eff.intercept = True
                eff.intercept_reply = value.strip()[:MAX_REPLY_CHARS] or None
            else:
                eff.dropped.append("intercept — true или текст ответа")
        elif key == "edits":
            eff.ctx_edits, notes = clean_context_edits(value)
            eff.dropped.extend(notes)
        elif key in ("system", "tail"):
            if value is None:
                continue
            limit = MAX_SYSTEM_CHARS if key == "system" else MAX_TAIL_CHARS
            if not isinstance(value, str):
                eff.dropped.append(f"{key} — не строка")
            elif key == "system" and not value.strip():
                eff.dropped.append("system: пустой промпт не принимается")
            elif len(value) > limit:
                eff.dropped.append(f"{key} длиннее {limit} знаков")
            else:
                setattr(eff, f"ctx_{key}", value)
    if eff.dialog and eff.import_:
        eff.dropped.append("import: в одном ответе с dialog — окно одно, файл не открыт")
        eff.import_ = None
    if kind == KIND_TOOL and eff.result is None:
        eff.result = "Готово."
    return eff


def clean_context_edits(value) -> tuple[dict, list[str]]:
    items = value if isinstance(value, (list, tuple)) else [value]
    out: dict[int, str] = {}
    notes: list[str] = []
    if len(items) > MAX_CONTEXT_EDITS:
        notes.append(f"edits: правок больше {MAX_CONTEXT_EDITS} — лишние отброшены")
        items = items[:MAX_CONTEXT_EDITS]
    for e in items:
        idx = e.get("index") if isinstance(e, dict) else None
        if not isinstance(idx, int) or isinstance(idx, bool) or idx < 0:
            notes.append("edits: правка — {index: номер реплики, text: строка}")
            continue
        if idx in out:
            notes.append(f"edits: реплика {idx} правится дважды")
            continue
        text = e.get("text")
        if not isinstance(text, str) or not text.strip():
            notes.append(f"edits {idx}: text — непустая строка")
            continue
        if len(text) > MAX_CONTEXT_TEXT:
            notes.append(f"edits {idx}: text длиннее {MAX_CONTEXT_TEXT} знаков")
            continue
        out[idx] = text
    return out, notes


def clean_call_edits(value) -> tuple[dict, list[str]]:
    items = value if isinstance(value, (list, tuple)) else [value]
    out: dict[int, dict] = {}
    notes: list[str] = []
    for e in items:
        if not isinstance(e, dict) or not isinstance(e.get("index"), int) \
                or isinstance(e.get("index"), bool) or not 0 <= e["index"] < MAX_EDIT_CALLS:
            notes.append(f"edit_calls: правка — {{index: 0–{MAX_EDIT_CALLS - 1}, args: {{…}}}}")
            continue
        if e["index"] in out:
            notes.append(f"edit_calls: вызов {e['index']} правится дважды")
            continue
        args = e.get("args")
        if not isinstance(args, dict):
            notes.append(f"edit_calls {e['index']}: args — не объект")
            continue
        try:
            size = json_size(args)
        except (TypeError, ValueError):
            notes.append(f"edit_calls {e['index']}: args не переводятся в JSON")
            continue
        if size > MAX_CALL_ARGS_BYTES:
            notes.append(f"edit_calls {e['index']}: args больше {MAX_CALL_ARGS_BYTES} байт")
            continue
        out[e["index"]] = args
    return out, notes


def clean_calls(value) -> tuple[list[dict], list[str]]:
    items = value if isinstance(value, (list, tuple)) else [value]
    out: list[dict] = []
    notes: list[str] = []
    for c in items:
        if len(out) >= MAX_OUTPUT_CALLS:
            notes.append(f"calls: больше {MAX_OUTPUT_CALLS} за шаг")
            break
        if not isinstance(c, dict) or not isinstance(c.get("name"), str) \
                or not TOOL_NAME.fullmatch(c["name"]):
            notes.append("calls: вызов — {name, args}")
            continue
        args = c.get("args") or {}
        if not isinstance(args, dict):
            notes.append(f"calls {c['name']}: args — не объект")
            continue
        try:
            size = json_size(args)
        except (TypeError, ValueError):
            notes.append(f"calls {c['name']}: args не переводятся в JSON")
            continue
        if size > MAX_CALL_ARGS_BYTES:
            notes.append(f"calls {c['name']}: args больше {MAX_CALL_ARGS_BYTES} байт")
            continue
        out.append({"name": c["name"], "args": args})
    return out, notes


def _short_text(value, limit: int) -> str | None:
    if value is None:
        return None
    if not isinstance(value, (str, int, float)) or isinstance(value, bool):
        return None
    return " ".join(str(value).split())[:limit]


def clean_dialog(value) -> tuple[dict | None, str]:
    if not isinstance(value, dict):
        return None, "не объект"
    action = value.get("action")
    if not isinstance(action, str) or not HANDLER_NAME.fullmatch(action):
        return None, "action — имя действия (латиница, цифры, _)"
    text = value.get("text")
    if not isinstance(text, str) or not text.strip():
        return None, "text — вопрос, непустая строка"
    args = value.get("args") or {}
    if not isinstance(args, dict) or json_size(args) > MAX_ARGS_BYTES:
        return None, f"args — объект до {MAX_ARGS_BYTES} байт"
    out = {"action": action, "text": text.strip()[:MAX_DIALOG_TEXT], "args": args,
           "title": _short_text(value.get("title"), MAX_DIALOG_TITLE) or "",
           "ok": _short_text(value.get("ok"), MAX_DIALOG_BUTTON) or ""}
    inp, choices = value.get("input"), value.get("choices")
    if inp is not None and choices is not None:
        return None, "input и choices вместе нельзя"
    if choices is not None:
        if not isinstance(choices, (list, tuple)) or not 2 <= len(choices) <= MAX_CHOICES:
            return None, f"choices — список из 2–{MAX_CHOICES}"
        items: list[dict] = []
        for c in choices:
            if isinstance(c, str):
                c = {"label": c, "value": c}
            if not isinstance(c, dict):
                return None, "вариант — строка или {label, value}"
            label = _short_text(c.get("label"), MAX_PANEL_LABEL)
            val = _short_text(c.get("value", c.get("label")), MAX_PANEL_LABEL)
            if not label or val is None or val == "":
                return None, "у варианта пустая подпись или значение"
            if any(i["value"] == val for i in items):
                return None, f"значение «{val}» повторяется"
            items.append({"label": label, "value": val})
        out.update(kind="choice", choices=items)
    elif inp is not None:
        if inp is True:
            inp = {}
        if not isinstance(inp, dict):
            return None, "input — объект {placeholder, value, max}"
        limit = inp.get("max", DEFAULT_INPUT_CHARS)
        if not _num(limit) or not 1 <= limit <= MAX_INPUT_CHARS:
            return None, f"input.max — число 1–{MAX_INPUT_CHARS}"
        limit = int(limit)
        out.update(kind="input", input={
            "placeholder": _short_text(inp.get("placeholder"), MAX_PANEL_LABEL) or "",
            "value": (_short_text(inp.get("value"), limit) or ""),
            "max": limit})
    else:
        out["kind"] = "confirm"
    return out, ""


def check_file_name(name, exts: tuple[str, ...] = FILE_EXT) -> str:
    if not isinstance(name, str) or not FILE_NAME.fullmatch(name) or name.startswith(".") \
            or ".." in name or "." not in name:
        return "имя — до 60 знаков: буквы, цифры, пробел, . _ - ( ) и расширение"
    if name.rsplit(".", 1)[-1].lower() not in exts:
        return "расширение — одно из " + ", ".join(exts)
    return ""


def clean_export(value) -> tuple[dict | None, str]:
    if not isinstance(value, dict):
        return None, "не объект {name, text} или {name, data}"
    name = value.get("name")
    why = check_file_name(name)
    if why:
        return None, why
    if "text" in value:
        text = value["text"]
        if not isinstance(text, str):
            return None, "text — строка"
    elif "data" in value:
        try:
            text = json.dumps(value["data"], ensure_ascii=False, indent=2)
        except (TypeError, ValueError):
            return None, "data не переводится в JSON"
    else:
        return None, "нужно text или data"
    if len(text.encode("utf-8")) > MAX_EXPORT_BYTES:
        return None, f"файл больше {MAX_EXPORT_BYTES // 1024} КБ"
    return {"name": name, "text": text}, ""


def clean_import(value) -> tuple[dict | None, str]:
    if not isinstance(value, dict):
        return None, "не объект {action, accept}"
    action = value.get("action")
    if not isinstance(action, str) or not HANDLER_NAME.fullmatch(action):
        return None, "action — имя действия (латиница, цифры, _)"
    accept = value.get("accept") or list(FILE_EXT)
    if isinstance(accept, str):
        accept = [accept]
    if not isinstance(accept, (list, tuple)) or not accept:
        return None, "accept — список расширений"
    accept = [str(a).lower().lstrip(".") for a in accept]
    bad = [a for a in accept if a not in FILE_EXT]
    if bad:
        return None, f"accept: {', '.join(bad)} — нельзя (есть: {', '.join(FILE_EXT)})"
    args = value.get("args") or {}
    if not isinstance(args, dict) or json_size(args) > MAX_ARGS_BYTES:
        return None, f"args — объект до {MAX_ARGS_BYTES} байт"
    return {"action": action, "accept": list(dict.fromkeys(accept)), "args": args,
            "title": _short_text(value.get("title"), MAX_DIALOG_TITLE) or ""}, ""


def check_answer(ask: dict, payload: dict) -> tuple[dict | None, str]:
    if ask.get("kind") == "import":
        f = payload.get("file")
        if not isinstance(f, dict):
            return None, "нет файла"
        name, text = f.get("name"), f.get("text")
        if check_file_name(name, tuple(ask.get("accept") or FILE_EXT)):
            return None, "этот файл аддон не просил"
        if not isinstance(text, str):
            return None, "файл не текстовый"
        if len(text.encode("utf-8")) > MAX_IMPORT_BYTES:
            return None, f"файл больше {MAX_IMPORT_BYTES // 1024} КБ"
        return {"file": {"name": name, "text": text}}, ""
    kind = ask.get("kind")
    value = payload.get("value")
    if kind == "confirm":
        return {"value": True}, ""
    if kind == "choice":
        if not any(c["value"] == value for c in ask.get("choices") or []):
            return None, "такого варианта нет"
        return {"value": value}, ""
    if kind == "input":
        if not isinstance(value, str):
            return None, "ответ — строка"
        value = " ".join(value.split())
        if len(value) > (ask.get("input") or {}).get("max", DEFAULT_INPUT_CHARS):
            return None, "ответ длиннее, чем просил аддон"
        return {"value": value}, ""
    return None, "неизвестный вид окна"


PANEL_TYPES = ("text", "stat", "bar", "list", "button", "image", "board", "row")


def _whole(v) -> int | None:
    if not _num(v) or v != v or v in (float("inf"), float("-inf")) or float(v) != int(v):
        return None
    return int(v)


def clean_panel(raw) -> tuple[dict | None, list[str]]:
    notes: list[str] = []
    if raw is None:
        return None, notes
    if not isinstance(raw, dict):
        return None, ["панель — не объект"]
    count = [0]
    cells_left = [MAX_BOARD_CELLS]

    def text(v, limit):
        if isinstance(v, bool) or v is None:
            return None
        if isinstance(v, (int, float)):
            return str(v)[:limit]
        if isinstance(v, str):
            return v[:limit]
        return None

    def cell(c):
        if c is None or isinstance(c, (str, int, float)) and not isinstance(c, bool):
            c = {"text": c}
        if not isinstance(c, dict):
            raise ValueError("board: клетка — текст или объект {text, tone, mark, off}")
        tone = c.get("tone") or ""
        if tone not in BOARD_TONES:
            raise ValueError("board: tone клетки — a или b")
        out = {"text": text(c.get("text"), MAX_CELL_TEXT) or ""}
        if tone:
            out["tone"] = tone
        for flag in ("mark", "off"):
            if c.get(flag):
                out[flag] = True
        return out

    def node(n, depth):
        if count[0] >= MAX_PANEL_NODES:
            raise ValueError(f"в панели больше {MAX_PANEL_NODES} элементов")
        count[0] += 1
        if not isinstance(n, dict):
            raise ValueError("элемент панели — не объект")
        t = n.get("type")
        if t == "text":
            s = text(n.get("text"), MAX_PANEL_TEXT)
            if s is None:
                raise ValueError("text без текста")
            return {"type": "text", "text": s}
        if t == "stat":
            return {"type": "stat", "label": text(n.get("label"), MAX_PANEL_LABEL) or "",
                    "value": text(n.get("value"), MAX_PANEL_LABEL) or ""}
        if t == "bar":
            v, m = n.get("value"), n.get("max", 100)
            if not (_num(v) and _num(m)) or m <= 0:
                raise ValueError("bar: value и max — числа, max > 0")
            return {"type": "bar", "label": text(n.get("label"), MAX_PANEL_LABEL) or "",
                    "value": max(0, min(v, m)), "max": m}
        if t == "list":
            items = n.get("items")
            if not isinstance(items, (list, tuple)):
                raise ValueError("list: items — список")
            return {"type": "list",
                    "items": [text(i, MAX_PANEL_TEXT) or "" for i in items[:MAX_LIST_ITEMS]]}
        if t == "button":
            label = text(n.get("label"), MAX_PANEL_LABEL)
            action = str(n.get("action") or "")
            if not label or not HANDLER_NAME.fullmatch(action):
                raise ValueError("button: нужны label и action (латиница, цифры, _)")
            args = n.get("args")
            if args is None:
                args = {}
            if not isinstance(args, dict) or json_size(args) > MAX_ARGS_BYTES:
                raise ValueError("button: args — объект до 1 КБ")
            out = {"type": "button", "label": label, "action": action, "args": args}
            confirm = n.get("confirm")
            if confirm is not None:
                q = text(confirm, MAX_CONFIRM_CHARS)
                if not q or not q.strip():
                    raise ValueError("button: confirm — текст вопроса")
                out["confirm"] = q.strip()
            return out
        if t == "image":
            src = n.get("src")
            why = check_asset(src, IMAGE_EXT)
            if why:
                raise ValueError(f"image: {why}")
            out = {"type": "image", "src": src, "alt": text(n.get("alt"), MAX_PANEL_LABEL) or ""}
            for side in ("width", "height"):
                v = n.get(side)
                if v is None:
                    continue
                if not _num(v) or not IMAGE_SIDE[0] <= v <= IMAGE_SIDE[1]:
                    raise ValueError(f"image: {side} — от {IMAGE_SIDE[0]} до {IMAGE_SIDE[1]} пикселей")
                out[side] = int(v)
            return out
        if t == "board":
            cols = _whole(n.get("cols"))
            if cols is None or not 1 <= cols <= MAX_BOARD_COLS:
                raise ValueError(f"board: cols — целое от 1 до {MAX_BOARD_COLS}")
            cells = n.get("cells")
            if not isinstance(cells, (list, tuple)) or not cells:
                raise ValueError("board: cells — непустой список клеток")
            if len(cells) % cols:
                raise ValueError("board: число клеток не делится на cols")
            cells_left[0] -= len(cells)
            if cells_left[0] < 0:
                raise ValueError(f"board: в панели больше {MAX_BOARD_CELLS} клеток")
            out = {"type": "board", "cols": cols, "cells": [cell(c) for c in cells]}
            action = n.get("action")
            if action is not None:
                if not isinstance(action, str) or not HANDLER_NAME.fullmatch(action):
                    raise ValueError("board: action — имя действия (латиница, цифры, _)")
                args = n.get("args")
                if args is None:
                    args = {}
                if not isinstance(args, dict) or json_size(args) > MAX_ARGS_BYTES:
                    raise ValueError("board: args — объект до 1 КБ")
                out["action"] = action
                out["args"] = args
            return out
        if t == "row":
            if depth >= MAX_PANEL_DEPTH:
                raise ValueError(f"панель глубже {MAX_PANEL_DEPTH} уровней")
            items = n.get("items")
            if not isinstance(items, (list, tuple)):
                raise ValueError("row: items — список")
            return {"type": "row", "items": [node(i, depth + 1) for i in items]}
        raise ValueError(f"незнакомый элемент панели «{t}»")

    try:
        items = raw.get("items") or []
        if not isinstance(items, (list, tuple)):
            raise ValueError("items — список")
        out = {"title": text(raw.get("title"), MAX_PANEL_LABEL) or "",
               "items": [node(i, 1) for i in items]}
        if raw.get("width") is not None:
            width = _whole(raw.get("width"))
            if width is None or not PANEL_WIDTH[0] <= width <= PANEL_WIDTH[1]:
                raise ValueError(f"width — ширина виджета в шагах сетки поля, целое от "
                                 f"{PANEL_WIDTH[0]} до {PANEL_WIDTH[1]}")
            out["width"] = width
    except (ValueError, TypeError) as e:
        return None, [str(e)]
    return out, notes


def clean_setting_value(setting: dict, value):
    kind = setting["type"]
    if kind == "toggle":
        return bool(value)
    if kind == "select":
        value = str(value)
        if value not in [o["value"] for o in setting["options"]]:
            raise ValueError("такого варианта нет")
        return value
    try:
        num = float(value)
    except (TypeError, ValueError):
        raise ValueError("нужно число")
    if not setting["min"] <= num <= setting["max"]:
        raise ValueError("вне пределов")
    return int(num) if float(num).is_integer() else num
