from __future__ import annotations

import re


def g(gender: str, female: str, male: str) -> str:
    return male if (gender or "").strip().lower() == "male" else female


class CharGender(str):
    user: str = "male"

    def __new__(cls, value: str = "female", user: str = "male"):
        obj = super().__new__(cls, value)
        obj.user = normalize_user_gender(user)
        return obj


def normalize_user_gender(value) -> str:
    return "female" if str(value or "").strip().lower() == "female" else "male"


def user_gender_of(character) -> str:
    return normalize_user_gender(getattr(character, "user_gender", ""))


def gender_of(character) -> str:
    value = (getattr(character, "gender", "") or "female").strip().lower() or "female"
    return CharGender(value, user_gender_of(character))


try:
    import yaml as _yaml

    def _represent_char_gender(dumper, value):
        return dumper.represent_str(str(value))

    for _dumper in (_yaml.SafeDumper, _yaml.Dumper):
        _dumper.add_representer(CharGender, _represent_char_gender)
except Exception:
    pass


USER_WORDS: dict[str, str] = {
    "он": "она", "его": "её", "ему": "ей", "него": "неё", "нему": "ней",
    "им": "ей", "ним": "ней", "нём": "ней", "сам": "сама", "один": "одна",
    "собеседник": "собеседница", "собеседнику": "собеседнице",
    "собеседником": "собеседницей", "собеседнике": "собеседнице",
    "господин": "госпожа", "господину": "госпоже",
    "господином": "госпожой", "господине": "госпоже",
    "хозяин": "хозяйка", "хозяину": "хозяйке",
    "хозяином": "хозяйкой", "хозяине": "хозяйке",
    "герой": "героиня", "герою": "героине",
    "героем": "героиней", "герое": "героине",
}
USER_PRONOUNS = USER_WORDS
BOTH_WORDS: dict[str, str] = {
    "оба": "обе", "обоих": "обеих", "обоим": "обеим", "обоими": "обеими",
}
_USER_RX = re.compile(
    "\\{\\{([\u0410-\u044f\u0401\u0451 ,\\-\u2014]*)"
    "(?:\\|([\u0410-\u044f\u0401\u0451 ,\\-\u2014]*))?\\}\\}")
_USER_ANY_RX = re.compile(r"\{\{([^{}|]*)(?:\|([^{}|]*))?\}\}")
_CYR = "\u0410-\u044f\u0401\u0451"
_SLOT = "\\{[A-Za-z_][A-Za-z_0-9.]*\\}"
_CODE_RX = re.compile(
    "\u27ea((?:[" + _CYR + "]|" + _SLOT + ")(?:[" + _CYR + " ,\\-\u2014]|" + _SLOT + ")*)"
    "(?:\\|((?:[" + _CYR + " ,\\-\u2014]|" + _SLOT + ")*))?"
    "(:вин|:род|=род|=вин|=дат|=тв|=пр)?\u27eb")
_CODE_ANY_RX = re.compile(
    "\u27ea([^\u27ea\u27eb|\n]{1,200}?)"
    "(?:\\|([^\u27ea\u27eb|\n]{0,200}?))?"
    "(:вин|:род|=род|=вин|=дат|=тв|=пр)?\u27eb")
CODE_OPEN, CODE_CLOSE = "\u27ea", "\u27eb"

CHAR_OPEN, CHAR_CLOSE = "\u27e8", "\u27e9"
_CHAR_IN = "[" + _CYR + "A-Za-z0-9_ ,\\-\u2014\u00ab\u00bb]"
_CHAR_RX = re.compile(
    "\u27e8([" + _CYR + "]" + _CHAR_IN + "*)"
    "(?:\\|(" + _CHAR_IN + "*))?\u27e9")
_PAST_VOWELS = "аяиыуеою"
_GLUED_RX = re.compile("(.*[ая])(ом|а|у|е)", re.IGNORECASE)
_GLUED_SLOT_RX = re.compile(_SLOT + "(?:ом|а|у|е)")
_BARE_SLOT_RX = re.compile(_SLOT)
_GLUED_CASE = {"а": "gen", "у": "dat", "ом": "ins", "е": "pre"}
_CASE_HINT = {"род": "gen", "вин": "acc", "дат": "dat", "тв": "ins", "пр": "pre"}
_INS_OY = {"госпожа"}


def decline_feminine(word: str, case: str) -> str:
    if len(word) < 2 or word[-1].lower() not in "ая":
        return word
    stem, last, prev = word[:-1], word[-1].lower(), word[-2].lower()
    if case == "gen":
        end = "и" if last == "я" or prev in "гкхжчшщ" else "ы"
    elif case in ("dat", "pre"):
        end = "и" if last == "я" and prev == "и" else "е"
    elif case == "acc":
        end = "ю" if last == "я" else "у"
    elif case == "ins":
        soft = last == "я" or (prev in "жчшщц" and word.lower() not in _INS_OY)
        end = "ей" if soft else "ой"
    else:
        return word
    return stem + (end.upper() if word[-1].isupper() else end)


_GOSPOZHA_FORMS = (("Госпожой", "ins"), ("Госпожи", "gen"), ("Госпоже", "dat"),
                   ("Госпожу", "acc"), ("Госпожа", ""))


def honorific_in_text(text: str, honorific: str, user_gender: str = "male") -> str:
    if not text or not honorific or honorific == "Господин":
        return text
    text = text.replace(CODE_OPEN + "Господин" + CODE_CLOSE, honorific)
    text = text.replace("Господин", honorific)
    if normalize_user_gender(user_gender) == "female" and "Госпож" not in honorific:
        for form, case in _GOSPOZHA_FORMS:
            text = text.replace(form, decline_feminine(honorific, case) if case else honorific)
    return text


_MALE_A_FORMS = {"господина": "госпожа", "хозяина": "хозяйка", "героя": "героиня"}


_MALE_BASE = {"господин": "госпожа", "хозяин": "хозяйка", "герой": "героиня"}


def _glued_feminine(word: str, hint: str | None) -> str | None:
    low = word.lower()
    sep, case = (hint[:1], _CASE_HINT.get(hint[1:])) if hint else ("", None)

    def cap(fem: str) -> str:
        return fem[:1].upper() + fem[1:] if word[:1].isupper() else fem

    if sep == "=" and case:
        fem = _MALE_BASE.get(low)
        return cap(decline_feminine(fem, case)) if fem else decline_feminine(word, case)
    fem = _MALE_A_FORMS.get(low)
    if fem is not None:
        return cap(decline_feminine(fem, case or "gen"))
    m = _GLUED_RX.fullmatch(word)
    if m:
        return decline_feminine(m.group(1), case or _GLUED_CASE[m.group(2).lower()])
    return None


def user_feminine(word: str) -> str | None:
    low = word.lower()
    fem = USER_WORDS.get(low) or BOTH_WORDS.get(low)
    if fem is not None:
        return fem
    if not low.isalpha():
        return None
    if low.endswith("шёлся"):
        return low[:-5] + "шлась"
    if low.endswith("шёл"):
        return low[:-3] + "шла"
    if low.endswith("лся") and len(low) > 4 and low[-4] in _PAST_VOWELS:
        return low[:-3] + "лась"
    if low.endswith("л") and len(low) > 2 and low[-2] in _PAST_VOWELS:
        return low + "а"
    return None


def ug(user_gender: str, male: str, female: str) -> str:
    return female if normalize_user_gender(user_gender) == "female" else male


def _form(left: str, right: str | None, hint: str | None, whole: str,
          female: bool, char_gender: str | None, code: bool) -> str:
    if right is not None:
        return right if female else left
    if code and hint:
        return (_glued_feminine(left, hint) if female else None) or left
    if left.lower() in BOTH_WORDS:
        if not (female and char_gender is not None and g(char_gender, True, False)):
            return left
        fem = BOTH_WORDS[left.lower()]
        return fem[:1].upper() + fem[1:] if left[:1].isupper() else fem
    fem = user_feminine(left)
    if fem is None:
        if not code:
            return whole
        return (_glued_feminine(left, hint) if female else None) or left
    if not female:
        return left
    return fem[:1].upper() + fem[1:] if left[:1].isupper() else fem


def code_forms(text: str, user_gender: str, char_gender: str | None = None) -> str:
    if not text:
        return ""
    text = str(text)
    if CODE_OPEN in text:
        female = normalize_user_gender(user_gender) == "female"
        text = _CODE_ANY_RX.sub(
            lambda m: _form(m.group(1), m.group(2), m.group(3), m.group(0),
                            female, char_gender, True), text)
    if CHAR_OPEN in text:
        male = char_gender is not None and g(char_gender, False, True)
        text = _CHAR_RX.sub(lambda m: _char_sub(m, male), text)
    return text


def char_masculine(word: str) -> str | None:
    low = word.lower()
    pair = DESCRIPTION_TOKENS.get(low)
    male = pair[1] if pair is not None else _derive_masculine(low)
    if not male or male == low:
        return None
    if len(word) > 1 and word.isupper():
        return male.upper()
    return male[:1].upper() + male[1:] if word[:1].isupper() else male


def _char_sub(m: "re.Match[str]", male: bool) -> str:
    left, right = m.group(1), m.group(2)
    if right is None and (" " in left or "," in left
                          or char_masculine(left) is None):
        return m.group(0)
    return _char_form(left, right, male)


def _char_form(left: str, right: str | None, male: bool) -> str:
    if not male:
        return left
    if right is not None:
        return right
    return char_masculine(left) or left


def char_markup_errors(text: str) -> list[str]:
    errors: list[str] = []
    text = str(text or "")
    for m in _CHAR_RX.finditer(text):
        left, right = m.group(1), m.group(2)
        if right is None:
            if " " in left.strip() or char_masculine(left.strip()) is None:
                errors.append("короткая запись — одно слово с выводимой мужской "
                              f"формой, иначе нужна пара: {m.group(0)}")
        elif not right.strip():
            errors.append(f"пустая правая часть: {m.group(0)}")
        elif left == right:
            errors.append(f"обе части одинаковы: {m.group(0)}")
    rest = _CHAR_RX.sub("", text)
    if CHAR_OPEN in rest or CHAR_CLOSE in rest:
        errors.append("скобка ⟨ или ⟩ вне разметки (метка начинается с русской "
                      "буквы, внутри — слова, латиница и цифры; пара целиком "
                      "на одной строке)")
    return errors


def user_forms(text: str, user_gender: str, char_gender: str | None = None) -> str:
    if not text:
        return ""
    text = str(text)
    if "{{" in text:
        female = normalize_user_gender(user_gender) == "female"
        text = _USER_RX.sub(
            lambda m: _form(m.group(1), m.group(2), None, m.group(0),
                            female, char_gender, False), text)
    return code_forms(text, user_gender, char_gender)


def code_forms_deep(obj, user_gender: str, char_gender: str | None = None):
    if isinstance(obj, str):
        return (code_forms(obj, user_gender, char_gender)
                if CODE_OPEN in obj or CHAR_OPEN in obj else obj)
    if isinstance(obj, dict):
        out = {k: code_forms_deep(v, user_gender, char_gender) for k, v in obj.items()}
        return obj if all(out[k] is obj[k] for k in obj) else out
    if isinstance(obj, list):
        out = [code_forms_deep(v, user_gender, char_gender) for v in obj]
        return obj if all(a is b for a, b in zip(out, obj)) else out
    return obj


def user_forms_request(body: dict, gender: str) -> dict:
    messages, tools = body.get("messages"), body.get("tools")
    user = getattr(gender, "user", "male")
    new_messages = messages
    if isinstance(messages, list):
        new_messages = []
        for m in messages:
            content = m.get("content") if isinstance(m, dict) else None
            if isinstance(content, (str, list)):
                rendered = code_forms_deep(content, user, gender)
                if rendered is not content:
                    m = {**m, "content": rendered}
            new_messages.append(m)
        if all(a is b for a, b in zip(new_messages, messages)):
            new_messages = messages
    new_tools = code_forms_deep(tools, user, gender) if tools is not None else tools
    if new_messages is messages and new_tools is tools:
        return body
    out = dict(body)
    if new_messages is not messages:
        out["messages"] = new_messages
    if new_tools is not tools:
        out["tools"] = new_tools
    return out


def code_markup_errors(text: str) -> list[str]:
    errors: list[str] = []
    text = str(text or "")
    for m in _CODE_RX.finditer(text):
        left, right = m.group(1), m.group(2)
        hint = m.group(3) or ""
        if right is None and (
                (_GLUED_SLOT_RX.fullmatch(left) and not hint.startswith("="))
                or (_BARE_SLOT_RX.fullmatch(left) and hint.startswith("="))):
            continue
        if hint or "{" in m.group(0):
            errors.append("подстановка и пометка падежа — только у обращения "
                          f"(⟪{{honorific}}а:вин⟫, ⟪{{honorific}}=род⟫): {m.group(0)}")
        elif right is None:
            if user_feminine(left) is None:
                errors.append(f"короткая запись не выводится — нужна пара: {m.group(0)}")
        elif not right.strip():
            errors.append(f"пустая правая часть: {m.group(0)}")
        elif left == right:
            errors.append(f"обе части одинаковы: {m.group(0)}")
    rest = _CODE_RX.sub("", text)
    if CODE_OPEN in rest or CODE_CLOSE in rest:
        errors.append("скобка ⟪ или ⟫ вне разметки (внутри — только русские слова, "
                      "пара целиком на одной строке)")
    return errors


def user_forms_deep(obj, user_gender: str, char_gender: str | None = None):
    if isinstance(obj, str):
        return (user_forms(obj, user_gender, char_gender)
                if "{{" in obj or CODE_OPEN in obj or CHAR_OPEN in obj else obj)
    if isinstance(obj, dict):
        return {k: user_forms_deep(v, user_gender, char_gender)
                for k, v in obj.items()}
    if isinstance(obj, list):
        return [user_forms_deep(v, user_gender, char_gender) for v in obj]
    return obj


def user_forms_for(who, obj):
    gender = who if isinstance(who, str) else gender_of(who)
    return code_forms_deep(obj, getattr(gender, "user", "male"), gender)


def user_markup_errors(text: str) -> list[str]:
    errors: list[str] = []
    text = str(text or "")
    for m in _USER_ANY_RX.finditer(text):
        left, right = m.group(1), m.group(2)
        if not _USER_RX.fullmatch(m.group(0)):
            errors.append("в двойных скобках — только русские слова (пробел, "
                          f"запятая, дефис): {m.group(0)}")
        elif right is None:
            if user_feminine(left) is None:
                errors.append("короткая запись не выводится (нет в таблице и не "
                              f"прошедшее время на -л) — нужна пара: {m.group(0)}")
        elif not left.strip() and not right.strip():
            errors.append(f"пустая пара: {m.group(0)}")
        elif left == right:
            errors.append(f"обе части одинаковы: {m.group(0)}")
    if "{{" in _USER_ANY_RX.sub("", text):
        errors.append("незакрытые двойные скобки (пара целиком — на одной строке)")
    return errors


def has_user_markup(text: str) -> bool:
    for m in _USER_RX.finditer(str(text or "")):
        if (m.group(1) or "").strip() or (m.group(2) or "").strip():
            return True
    return False


def _archive_has_markup(archive) -> bool:
    for name in archive.list_entries():
        if not name.endswith((".yaml", ".yml")):
            continue
        try:
            text = archive.read_bytes(name).decode("utf-8")
        except (KeyError, UnicodeDecodeError):
            continue
        if has_user_markup(text):
            return True
    return False


def archive_knows_user_forms(archive) -> bool:
    from persona.maid_archive import FEATURE_USER_FORMS
    return archive.requires_feature(FEATURE_USER_FORMS) or _archive_has_markup(archive)


def sync_user_forms_feature(archive) -> bool:
    from persona.maid_archive import FEATURE_USER_FORMS
    need = _archive_has_markup(archive)
    if need == archive.requires_feature(FEATURE_USER_FORMS):
        return False
    if need:
        archive.declare_feature(FEATURE_USER_FORMS)
    else:
        archive.revoke_feature(FEATURE_USER_FORMS)
    return True


PAIRS = ("f4m", "f4f", "m4f", "m4m")


def pair_of(character) -> str:
    cg = "m" if gender_of(character) == "male" else "f"
    ug_raw = (getattr(character, "user_gender", "") or "male").strip().lower()
    ug = "f" if ug_raw == "female" else "m"
    return f"{cg}4{ug}"


def _expand(code: str) -> set[str]:
    code = (code or "").strip().lower()
    if code in PAIRS:
        return {code}
    if code == "f4*":
        return {"f4m", "f4f"}
    if code == "m4*":
        return {"m4f", "m4m"}
    if code == "*4m":
        return {"f4m", "m4m"}
    if code == "*4f":
        return {"f4f", "m4f"}
    if code in ("*", "*4*"):
        return set(PAIRS)
    return set()


def pair_allows(declared, pair: str) -> bool:
    if not declared:
        return True
    if isinstance(declared, str):
        declared = [declared]
    allowed: set[str] = set()
    for code in declared:
        allowed |= _expand(code)
    if not allowed:
        return True
    return (pair or "").strip().lower() in allowed


DESCRIPTION_TOKENS: dict[str, tuple[str, str]] = {
    "кто":       ("Эта горничная", "Этот дворецкий"),
    "кто_мл":    ("эта горничная", "этот дворецкий"),
    "кто_рд":    ("этой горничной", "этого дворецкого"),
    "кто_дт":    ("этой горничной", "этому дворецкому"),
    "она":       ("она",           "он"),
    "ей":        ("ей",            "ему"),
    "её":        ("её",            "его"),
    "неё":       ("неё",           "него"),
    "ней":       ("ней",           "ним"),
    "ней_д":     ("ней",           "нему"),
    "самой_д":   ("самой",         "самому"),
    "нём":       ("ней",           "нём"),
    "сама":      ("сама",          "сам"),
    "рада":      ("рада",          "рад"),
    "собиралась": ("собиралась",   "собирался"),
    "хотела":    ("хотела",        "хотел"),
    "угадала":   ("угадала",       "угадал"),
    "ждала":     ("ждала",         "ждал"),
    "сняла":     ("сняла",         "снял"),
    "первой":    ("первой",        "первым"),
    "цифровая":  ("цифровая",      "цифровой"),
}


_IRREGULAR = {
    "влезла": "влез", "ошиблась": "ошибся", "перенесла": "перенёс",
    "зашла": "зашёл", "нашла": "нашёл", "пришла": "пришёл",
    "склонна": "склонен", "нужна": "нужен", "желанна": "желанен",
    "произошла": "произошёл", "подошла": "подошёл",
    "довольна": "доволен", "довела": "довёл",
    "вела": "вёл", "привела": "привёл", "провела": "провёл", "завела": "завёл",
    "перевела": "перевёл", "подвела": "подвёл", "свела": "свёл",
    "отвела": "отвёл", "повела": "повёл", "произвела": "произвёл",
    "несла": "нёс", "принесла": "принёс", "отнесла": "отнёс", "унесла": "унёс",
    "внесла": "внёс", "легла": "лёг", "прилегла": "прилёг",
    "берегла": "берёг", "сберегла": "сберёг", "жгла": "жёг", "зажгла": "зажёг",
    "зажглась": "зажёгся", "обожглась": "обжёгся", "улеглась": "улёгся",
    "увлеклась": "увлёкся", "отвлеклась": "отвлёкся", "привлекла": "привлёк",
    "отвлекла": "отвлёк", "пекла": "пёк", "текла": "тёк",
    "одна": "один", "полна": "полон", "смешна": "смешон", "сильна": "силён",
    "умна": "умён", "хитра": "хитёр", "остра": "остёр", "больна": "болен",
    "светла": "светел", "тепла": "тёпел", "зла": "зол",
}
_VOWELS = "аеёиоуыэюя"


def _derive_masculine(fem: str) -> str:
    low = fem.lower()
    if low in _IRREGULAR:
        return _IRREGULAR[low]
    if low.endswith("шлась"):
        return fem[:-5] + ("шелся" if low.startswith("вы") else "шёлся")
    if low.endswith("шла"):
        return fem[:-3] + ("шел" if low.startswith("вы") else "шёл")
    if low.endswith("лась"):
        base = fem[:-4]
        return base + ("лся" if base[-1:].lower() in _VOWELS else "ся")
    if low.endswith("ла"):
        base = fem[:-2]
        return base + "л" if base[-1:].lower() in _VOWELS else base
    if low.endswith("на") and len(low) > 3:
        prev = low[-3]
        if prev in "ьй":
            return fem[:-3] + "ен"
        if prev not in _VOWELS:
            return fem[:-2] + "ен"
    if low.endswith("а"):
        return fem[:-1]
    return ""


def fill_forms(text: str, gender: str) -> str:
    if not text:
        return ""
    text = user_forms(str(text), getattr(gender, "user", "male"), gender)

    def _one(m):
        token = m.group(1)
        if "|" in token:
            fem, _, masc = token.partition("|")
            return g(gender, fem, masc)
        pair = DESCRIPTION_TOKENS.get(token)
        if pair is not None:
            return g(gender, *pair)
        low = token.lower()
        cap = token[:1].isupper()
        pair = DESCRIPTION_TOKENS.get(low)
        male = pair[1] if pair is not None else _derive_masculine(low)
        if not male:
            return m.group(0)
        out = g(gender, low, male)
        return out[:1].upper() + out[1:] if cap else out

    return _CHAR_TOKEN_RX.sub(_one, text)


_CHAR_TOKEN_RX = re.compile(r"(?<!\{)\{([^{}\s]+)\}(?!\})")


fill_description = fill_forms
