from dataclasses import dataclass, field


VRAM_FREE_MIB = 1024
FIT_SLACK_MIB = 1024
VRAM_RESERVE_MIB = VRAM_FREE_MIB + FIT_SLACK_MIB

@dataclass
class LLMConfig:
    model: str = "models/llm/gemma-4-12b-it-qat-q4_0.gguf"
    family: str = ""
    model_choice: str = "gemma"
    reasoning_mode: str = "fast"
    preset: str = "standard"
    base_url: str = "http://127.0.0.1:8000"
    embed_base_url: str = "http://127.0.0.1:8002"
    temperature: float = 1.0
    top_p: float = 0.95
    top_k: int = 20
    presence_penalty: float = 1.5
    repeat_penalty: float = 1.0
    num_ctx: int = 32768
    max_history_tokens: int = 12000
    max_history_messages: int = 300
    ctx_overrides: dict[str, int] = field(default_factory=dict)

    server_binary: str = "llama-server/llama-server.exe"
    server_mmproj: str = "models/mmproj/mmproj-gemma-4-12b-it-qat-q4_0.gguf"
    server_mtp_draft: str = "models/llm/mtp-gemma-4-12b-it-Q8_0.gguf"
    mtp_draft_n_max: int = 2
    vram_free_mib: int = VRAM_FREE_MIB
    server_launch_args: list[str] = field(default_factory=lambda: [
        "-ngl", "auto",
        "-c", "32768",
        "--port", "8000",
        "--jinja",
        "--reasoning", "on",
        "--reasoning-budget", "8192",
        "-fa", "on",
    ])
    server_extra_args: list[str] = field(default_factory=list)
    server_startup_timeout_sec: int = 120
    server_shutdown_timeout_sec: int = 15

    remote_base: str = ""
    remote_model: str = ""
    remote_key_env: str = ""
    remote_reasoning_effort: str = "low"
    remote_vision: bool = False
    remote_window: int = 0
    remote_pricing: dict = field(default_factory=dict)
    cloud_choice: str = ""
    local_model_choice: str = ""
    cloud_base: str = ""
    cloud_model: str = ""
    cloud_family: str = ""
    cloud_vision: str = ""
    cloud_service_thinking: str = ""
    cloud_effort_session: str = ""
    cloud_effort_reflection: str = ""
    cloud_effort_other: str = ""
    cloud_endpoints: list = field(default_factory=list)
    cloud_key_host: str = ""


@dataclass
class EmbedderConfig:
    model: str = "models/embed/nomic-embed-text-v1.5.Q4_K_M.gguf"
    base_url: str = "http://127.0.0.1:8002"
    server_binary: str = "llama-server/llama-server.exe"
    server_mmproj: str = ""
    server_launch_args: list[str] = field(default_factory=lambda: [
        "--embeddings", "--port", "8002", "-ngl", "0",
        "-c", "8192", "-np", "4", "-b", "2048", "-ub", "2048",
    ])
    server_startup_timeout_sec: int = 60
    server_shutdown_timeout_sec: int = 10


@dataclass
class ImageGenConfig:
    enabled: bool = True
    base_url: str = "http://127.0.0.1:8188"
    keep_generated: bool = False

    launch_command: list[str] = field(default_factory=lambda: [
        "image_gen/ComfyUI_windows_portable/python_embeded/python.exe",
        "-s",
        "image_gen/ComfyUI_windows_portable/ComfyUI/main.py",
        "--windows-standalone-build",
        "--cache-none",
        "--disable-auto-launch",
        "--port", "8188",
        "--listen", "127.0.0.1",
    ])
    server_startup_timeout_sec: int = 90
    server_shutdown_timeout_sec: int = 10

    workflow_default: str = "image_gen/workflows/maid_portrait.json"

    output_dir: str = "image_gen/generated"
    comfy_output_dir: str = "image_gen/comfy_output"

    poll_interval_sec: float = 0.5
    generation_timeout_sec: int = 180
    generation_hard_timeout_sec: int = 600


@dataclass
class WeatherConfig:
    enabled: bool = True
    cache_ttl_seconds: int = 600
    forecast_days: int = 7


@dataclass
class LifecycleConfig:
    foreground_unloaded_after_sec: float = 999_999.0
    idle_foreground_unloaded_after_sec: float = 600.0
    background_unloaded_after_sec: float = 60.0


@dataclass
class SessionConfig:
    proactive_enabled: bool = True

    idle_timeout_minutes: int = 15

    reflection_max_attempts: int = 3

    queue_path: str = "data/reflection_queue.json"

    continuation_budget: int = 3

    grammar_polish: bool = True

    burst_wait_seconds: float = 0.6
    burst_typing_grace_seconds: float = 4.0
    burst_max_hold_seconds: float = 90.0
    burst_interrupt_visible_chars: int = 160


@dataclass
class DrawingConfig:
    max_rating: str = "sfw"
    negative_safety_tags: list[str] = field(default_factory=lambda: [
        "child", "loli", "shota", "school uniform",
    ])
    positive_safety_tags: list[str] = field(default_factory=list)
    quality_tags: list[str] = field(default_factory=lambda: [
        "masterpiece", "best quality", "very aesthetic", "absurdres", "newest",
    ])
    renderer_id: str = "sdxl"

    vision_critic_enabled: bool = True
    vision_critic_max_retries: int = 1
    vision_critic_soft_threshold: float = 0.7

    active_style_id: str = "default"
    outfit_change_min_tier: str = "warming"

    portrait_align_enabled: bool = False
    portrait_align_scale: float = 4.5
    portrait_align_shift: float = 0.22

    mood_portraits_enabled: bool = True


@dataclass
class AppConfig:
    character_id: str = ""
    user_gender: str = ""
    state_path: str = "data/state.json"
    llm: LLMConfig = field(default_factory=LLMConfig)
    embedder: EmbedderConfig = field(default_factory=EmbedderConfig)
    weather: WeatherConfig = field(default_factory=WeatherConfig)
    image_gen: ImageGenConfig = field(default_factory=ImageGenConfig)
    drawing: DrawingConfig = field(default_factory=DrawingConfig)
    session: SessionConfig = field(default_factory=SessionConfig)
    lifecycle: LifecycleConfig = field(default_factory=LifecycleConfig)


GEMMA_IMAGE_MAX_TOKENS = 512

LLM_MODELS: dict[str, dict] = {
    "qwen": {
        "label": "Qwen 3.5 9B (Q8)",
        "model": "models/llm/Qwen3.5-9B-Q8_0.gguf",
        "mmproj": "models/mmproj/mmproj-BF16.gguf",
        "family": "qwen",
        "ctx": 16384,
        "history_budget": 5000,
        "kv_kib_per_token": 128,
        "ctx_steps": [[16384, 5000]],
    },
    "gemma": {
        "label": "Gemma 4 12B QAT Q4_0",
        "vram_gb": 8,
        "model": "models/llm/gemma-4-12b-it-qat-q4_0.gguf",
        "mmproj": "models/mmproj/mmproj-gemma-4-12b-it-qat-q4_0.gguf",
        "family": "gemma",
        "ctx": 65536,
        "history_budget": 24000,
        "ctx_steps": [[32768, 10000], [49152, 17000], [65536, 24000],
                      [98304, 38000], [131072, 52000]],
        "kv_kib_per_token": 16,
        "mtp": "models/llm/mtp-gemma-4-12b-it-Q8_0.gguf",
        "extra_args": ["--chat-template-file", "llama-server/gemma4-fixed.jinja",
                       "--image-max-tokens", str(GEMMA_IMAGE_MAX_TOKENS)],
        "fast_post": True,
        "expected_tps": 30,
    },
    "gemma-strong": {
        "label": "Gemma 4 31B Q3_K_XL",
        "vram_gb": 24,
        "model": "models/llm/gemma-4-31B-it-UD-Q3_K_XL.gguf",
        "mmproj": "",
        "family": "gemma",
        "mtp": "models/llm/mtp-gemma-4-31B-it-Q8_0.gguf",
        "ctx": 32768,
        "history_budget": 16000,
        "ctx_steps": [[16384, 6000], [24576, 10000], [32768, 16000],
                      [40960, 20000], [49152, 24000]],
        "kv_kib_per_token": 42,
        "extra_args": ["-ctk", "q8_0", "-ctv", "q8_0",
                       "--ctx-checkpoints", "32", "--checkpoint-min-step", "2048",
                       "--cache-ram", "16384", "-ub", "1024",
                       "--chat-template-file", "llama-server/gemma4-fixed.jinja"],
        "fast_post": True,
        "fast_live": True,
        "reasoning_budget": 2048,
        "expected_tps": 9,
    },
    "gemma-strong-fast": {
        "label": "Gemma 4 31B IQ3_XXS",
        "vram_gb": 16,
        "model": "models/llm/gemma-4-31B-it-UD-IQ3_XXS.gguf",
        "mmproj": "",
        "family": "gemma",
        "ctx": 32768,
        "history_budget": 16000,
        "ctx_steps": [[16384, 6000], [24576, 10000], [32768, 16000],
                      [40960, 20000], [49152, 24000]],
        "kv_kib_per_token": 42,
        "extra_args": ["-ctk", "q8_0", "-ctv", "q8_0",
                       "--ctx-checkpoints", "32", "--checkpoint-min-step", "2048",
                       "--cache-ram", "16384", "-ub", "1024",
                       "--chat-template-file", "llama-server/gemma4-fixed.jinja"],
        "fast_post": True,
        "fast_live": True,
        "reasoning_budget": 3072,
        "expected_tps": 24,
    },
    "gemma-mid": {
        "label": "Gemma 4 26B-A4B IQ4 (экспериментальная, vision)",
        "experimental": True,
        "model": "models/llm/gemma-4-26B-A4B-it-UD-IQ4_XS.gguf",
        "mmproj": "models/mmproj/mmproj-gemma-4-26B-A4B-it-F16.gguf",
        "family": "gemma",
        "ctx": 32768,
        "history_budget": 10000,
        "ctx_steps": [[32768, 10000], [49152, 17000], [65536, 24000]],
        "extra_args": ["-ctk", "q8_0", "-ctv", "q8_0",
                       "--load-mode", "none",
                       "--ctx-checkpoints", "32", "--checkpoint-min-step", "2048",
                       "--cache-ram", "16384",
                       "--chat-template-file", "llama-server/gemma4-fixed.jinja",
                       "--image-max-tokens", str(GEMMA_IMAGE_MAX_TOKENS)],
        "reasoning_budget": 6144,
        "expected_tps": 45,
    },
    "gemma-mid-q4": {
        "label": "Gemma 4 26B-A4B Q4 (экспериментальная, без vision)",
        "experimental": True,
        "model": "models/llm/gemma-4-26B-A4B-it-UD-Q4_K_XL.gguf",
        "mmproj": "",
        "family": "gemma",
        "ctx": 32768,
        "history_budget": 10000,
        "ctx_steps": [[32768, 10000], [49152, 17000], [65536, 24000]],
        "extra_args": ["-ctk", "q8_0", "-ctv", "q8_0",
                       "--load-mode", "none",
                       "--ctx-checkpoints", "32", "--checkpoint-min-step", "2048",
                       "--cache-ram", "16384",
                       "--chat-template-file", "llama-server/gemma4-fixed.jinja"],
        "reasoning_budget": 6144,
        "expected_tps": 35,
    },
}


MODEL_CATALOG = ["gemma", "gemma-strong-fast", "gemma-strong"]

LLM_MODELS["deepseek-cloud"] = {
    "label": "DeepSeek V4.1 Flash (облако, DeepInfra)",
    "model": "",
    "mmproj": "",
    "family": "deepseek",
    "ctx": 262144,
    "history_budget": 110000,
    "ctx_steps": [[65536, 24000], [131072, 52000], [262144, 110000]],
    "history_messages": 2000,
    "silence_budget_s": 45,
    "remote": {
        "window": 1_048_576,
        "base": "https://api.deepinfra.com/v1/openai",
        "model": "deepseek-ai/DeepSeek-V4.1-Flash-1017",
        "key_env": "DEEPINFRA_API_KEY",
        "reasoning_effort": "low",
        "vision": True,
    },
}

LLM_MODELS["gemma-cloud"] = {
    "label": "Gemma 4 31B fp8 (облако, DeepInfra)",
    "model": "",
    "mmproj": "",
    "family": "gemma-cloud",
    "ctx": 131072,
    "history_budget": 52000,
    "ctx_steps": [[32768, 10000], [65536, 24000], [131072, 52000], [262144, 110000]],
    "history_messages": 2000,
    "silence_budget_s": 45,
    "remote": {
        "window": 262_144,
        "base": "https://api.deepinfra.com/v1/openai",
        "model": "google/gemma-4-31B-it",
        "key_env": "DEEPINFRA_API_KEY",
        "reasoning_effort": "low",
        "vision": True,
    },
}

LLM_MODELS["gemma-cloud-turbo"] = {
    "label": "Gemma 4 31B fp4 Turbo (облако, DeepInfra)",
    "model": "",
    "mmproj": "",
    "family": "gemma-cloud",
    "ctx": 262144,
    "history_budget": 110000,
    "ctx_steps": [[32768, 10000], [65536, 24000], [131072, 52000], [262144, 110000]],
    "history_messages": 2000,
    "silence_budget_s": 45,
    "remote": {
        "window": 262_144,
        "base": "https://api.deepinfra.com/v1/openai",
        "model": "google/gemma-4-31B-it-turbo",
        "key_env": "DEEPINFRA_API_KEY",
        "reasoning_effort": "low",
        "vision": True,
    },
}

LLM_MODELS["kimi-cloud"] = {
    "label": "Kimi K3.1 Pro (облако, DeepInfra)",
    "model": "",
    "mmproj": "",
    "family": "kimi",
    "ctx": 131072,
    "history_budget": 52000,
    "ctx_steps": [[65536, 24000], [131072, 52000], [262144, 110000]],
    "history_messages": 2000,
    "silence_budget_s": 90,
    "remote": {
        "window": 1_048_576,
        "base": "https://api.deepinfra.com/v1/openai",
        "model": "moonshotai/Kimi-K3.1-Pro",
        "key_env": "DEEPINFRA_API_KEY",
        "reasoning_effort": "low",
        "vision": True,
    },
}

LLM_MODELS["kimi-wafer"] = {
    "label": "Kimi K3.1 Pro (облако, Wafer)",
    "model": "",
    "mmproj": "",
    "family": "kimi",
    "ctx": 131072,
    "history_budget": 52000,
    "ctx_steps": [[65536, 24000], [131072, 52000], [262144, 110000]],
    "history_messages": 2000,
    "silence_budget_s": 90,
    "remote": {
        "window": 1_048_576,
        "base": "https://pass.wafer.ai/v1",
        "model": "Kimi-K3.1-Pro",
        "key_env": "WAFER_API_KEY",
        "reasoning_effort": "low",
        "vision": True,
        "pricing": {"input": 2.00, "cached": 0.20, "output": 10.00},
    },
}

LLM_MODELS["hy4-cloud"] = {
    "label": "Hy4-preview (облако, DeepInfra)",
    "model": "",
    "mmproj": "",
    "family": "hy4",
    "ctx": 262144,
    "history_budget": 110000,
    "ctx_steps": [[65536, 24000], [131072, 52000], [262144, 110000]],
    "history_messages": 2000,
    "silence_budget_s": 45,
    "remote": {
        "base": "https://api.deepinfra.com/v1/openai",
        "model": "tencent/Hy4-preview",
        "key_env": "DEEPINFRA_API_KEY",
        "reasoning_effort": "low",
        "vision": False,
    },
}

LLM_MODELS["deepseek-pro-cloud"] = {
    "label": "DeepSeek V4 Pro (облако, DeepInfra)",
    "model": "",
    "mmproj": "",
    "family": "deepseek-pro",
    "ctx": 131072,
    "history_budget": 52000,
    "ctx_steps": [[65536, 24000], [131072, 52000], [262144, 110000]],
    "history_messages": 2000,
    "silence_budget_s": 90,
    "remote": {
        "window": 1_048_576,
        "base": "https://api.deepinfra.com/v1/openai",
        "model": "deepseek-ai/DeepSeek-V4-Pro-0813",
        "key_env": "DEEPINFRA_API_KEY",
        "reasoning_effort": "low",
        "vision": False,
    },
}

import os as _os

DEFAULT_CLOUD_CHOICE = "gemma-cloud-turbo"


def is_remote_choice(key: str) -> bool:
    return bool((LLM_MODELS.get(key) or {}).get("remote"))


CUSTOM_CLOUD_KEY = "cloud-custom"
CLOUD_KEY_ENV_PREFIX = "MAIDLINK_CLOUD_KEY_"
CUSTOM_CLOUD_KEY_ENV = "MAIDLINK_CLOUD_API_KEY"
CLOUD_ENDPOINTS_MAX = 24

CLOUD_OFFERS: dict[str, str] = {
    "gemma-cloud-turbo": "Быстрая и недорогая — с неё удобно начать.",
    "kimi-wafer": "Тоньше держит характер и пишет живее; заметно дороже.",
    "kimi-cloud": "Тоньше держит характер и пишет живее; заметно дороже.",
}

SMALL_PROFILE, STRONG_PROFILE = "small", "strong"
_SMALL_CLOUD = {
    "ctx": 65536, "history_budget": 24000,
    "ctx_steps": [[32768, 10000], [65536, 24000], [131072, 52000], [262144, 110000]],
    "history_messages": 2000, "silence_budget_s": 60,
}
_STRONG_CLOUD = {
    "ctx": 131072, "history_budget": 52000,
    "ctx_steps": [[65536, 24000], [131072, 52000], [262144, 110000]],
    "history_messages": 2000, "silence_budget_s": 90,
}
CLOUD_PROFILES: list[dict] = [
    {"family": SMALL_PROFILE, "label": "Небольшая модель", "marks": (),
     "hint": ("Простые инструменты: память, заметки, напоминания, поиск, гардероб, "
              "снимки. Приложение само подсказывает, когда какой вызвать, и подбирает "
              "воспоминания к разговору."),
     "spec": _SMALL_CLOUD, "vision": False},
    {"family": STRONG_PROFILE, "label": "Сильная модель", "marks": (),
     "hint": ("Все инструменты: ещё чтение сайтов, файлы в комнате персонажа, свои "
              "виджеты, будильник для себя. Без подсказок: модель решает сама. Если "
              "персонаж путает инструменты или не вызывает их — выберите «Небольшая "
              "модель»."),
     "spec": _STRONG_CLOUD, "vision": False},
    {"family": "gemma-cloud", "label": "Gemma 4", "marks": ("gemma",),
     "hint": "Настроен под Gemma 4. Другим моделям лучше подойдёт один из двух первых.",
     "like": "gemma-cloud-turbo", "vision": True, "window": 131072},
    {"family": "kimi", "label": "Kimi K3.1", "marks": ("kimi",),
     "hint": ("Настроен под Kimi: свои тексты персонажей и окно на миллион токенов. "
              "Другим моделям лучше подойдёт «Сильная модель»."),
     "like": "kimi-cloud", "vision": True, "window": 1_000_000},
]
_BASE_PROFILE_OF = {"deepseek": SMALL_PROFILE, "hy4": SMALL_PROFILE,
                    "deepseek-pro": STRONG_PROFILE}

_SMALL_WORDS = frozenset(("mini", "nano", "lite", "small", "tiny", "micro", "nemo", "flash"))
STRONG_FROM_B = 300
_STRONG_LINES = ("gemini", "claude", "gpt", "chatgpt", "grok", "deepseek", "glm", "minimax")
_STRONG_PAIRS = ({"qwen", "max"}, {"qwen", "flash"}, {"mistral", "large"})
_STRONG_FLASH = _STRONG_LINES + ("qwen",)
_VISION_LINES = ("gemini", "claude", "gpt", "chatgpt", "grok")
_VISION_WORDS = frozenset(("vl", "vision", "omni"))


def normalize_cloud_base(base: str) -> str:
    b = (base or "").strip().rstrip("/")
    for tail in ("/chat/completions", "/completions", "/models"):
        if b.lower().endswith(tail):
            b = b[: -len(tail)].rstrip("/")
    return b


def cloud_host(base: str) -> str:
    from urllib.parse import urlsplit
    try:
        parts = urlsplit(normalize_cloud_base(base))
    except ValueError:
        return ""
    return parts.netloc.lower() if parts.scheme in ("http", "https") else ""


def valid_cloud_base(base: str) -> bool:
    return bool(cloud_host(base))


def registry_endpoints() -> list[tuple[str, str]]:
    seen: set[str] = set()
    out: list[tuple[str, str]] = []
    for key, spec in LLM_MODELS.items():
        remote = spec.get("remote") or {}
        if key == CUSTOM_CLOUD_KEY or not remote.get("key_env"):
            continue
        base = normalize_cloud_base(remote.get("base", ""))
        if base and base.lower() not in seen:
            seen.add(base.lower())
            out.append((base, str(remote["key_env"])))
    return out


def registry_key_env(base: str) -> str:
    host = cloud_host(base)
    for known, env in registry_endpoints():
        if host and cloud_host(known) == host:
            return env
    return ""


def _host_slug(host: str) -> str:
    import hashlib
    import re
    slug = re.sub(r"[^A-Z0-9]+", "_", host.upper()).strip("_")[:60]
    if not slug or not host.isascii():
        mark = hashlib.sha1(host.encode("utf-8")).hexdigest()[:10].upper()
        slug = f"{slug}_{mark}" if slug else mark
    return slug


def _key_env_allowed(name, host: str) -> bool:
    import re
    if not isinstance(name, str) or not re.fullmatch(r"[A-Z][A-Z0-9_]{2,120}", name):
        return False
    if name == CUSTOM_CLOUD_KEY_ENV or name.startswith(CLOUD_KEY_ENV_PREFIX):
        return True
    return any(env == name and cloud_host(base) == host
               for base, env in registry_endpoints())


def new_cloud_key_env(endpoints: list[dict], base: str) -> str:
    host = cloud_host(base)
    for e in endpoints:
        if cloud_host(e["base"]) == host:
            return e["key_env"]
    known = registry_key_env(base)
    if known:
        return known
    name = CLOUD_KEY_ENV_PREFIX + _host_slug(host)
    taken = {e["key_env"] for e in endpoints}
    out, n = name, 1
    while out in taken:
        n += 1
        out = f"{name}_{n}"
    return out


EFFORT_LEVELS = ("low", "medium", "high")
EFFORT_GROUPS = ("session", "reflection", "other")


def clean_effort(value) -> dict:
    src = value if isinstance(value, dict) else {}
    out = {}
    for g in EFFORT_GROUPS:
        v = str(src.get(g) or "").strip().lower()
        out[g] = v if v in EFFORT_LEVELS else ""
    return out


def cloud_effort(llm) -> dict:
    return clean_effort({g: getattr(llm, f"cloud_effort_{g}", "") for g in EFFORT_GROUPS})


def set_cloud_effort(llm, effort: dict) -> None:
    for g, v in clean_effort(effort).items():
        setattr(llm, f"cloud_effort_{g}", v)


def clean_cloud_profile(value) -> str:
    f = str(value or "").strip().lower()
    f = _BASE_PROFILE_OF.get(f, f)
    return f if any(p["family"] == f for p in CLOUD_PROFILES) else ""


def clean_cloud_endpoints(value) -> list[dict]:
    out: list[dict] = []
    for item in value if isinstance(value, list) else []:
        if len(out) >= CLOUD_ENDPOINTS_MAX:
            break
        if not isinstance(item, dict):
            continue
        base = normalize_cloud_base(str(item.get("base") or ""))
        if not valid_cloud_base(base) or len(base) > 500:
            continue
        if any(e["base"].lower() == base.lower() for e in out):
            continue
        host = cloud_host(base)
        env = item.get("key_env")
        if (registry_key_env(base)
                or any(cloud_host(e["base"]) == host for e in out)
                or not _key_env_allowed(env, host)
                or any(e["key_env"] == env for e in out)):
            env = new_cloud_key_env(out, base)
        model = str(item.get("model") or "").strip()
        if len(model) > 200 or any(ch.isspace() for ch in model):
            model = ""
        vision = str(item.get("vision") or "").strip().lower()
        think = str(item.get("service_thinking") or "").strip().lower()
        out.append({"base": base, "key_env": env, "model": model,
                    "family": clean_cloud_profile(item.get("family")),
                    "vision": vision if vision in ("on", "off") else "",
                    "service_thinking": think if think in ("on", "off") else "",
                    "effort": clean_effort(item.get("effort"))})
    return out


def cloud_endpoints(llm) -> list[dict]:
    return clean_cloud_endpoints(getattr(llm, "cloud_endpoints", None))


def find_cloud_endpoint(endpoints: list[dict], base: str) -> dict | None:
    b = normalize_cloud_base(base).lower()
    return next((e for e in endpoints if e["base"].lower() == b), None) if b else None


def cloud_key_env(llm, base: str) -> str:
    return new_cloud_key_env(cloud_endpoints(llm), base)


def cloud_key_saved_for(llm, base: str) -> str:
    host = cloud_host(base)
    for e in cloud_endpoints(llm):
        if host and cloud_host(e["base"]) == host:
            return e["key_env"]
    return ""


def remember_cloud_endpoint(llm, base: str, choice: dict | None = None) -> dict:
    eps = cloud_endpoints(llm)
    base = normalize_cloud_base(base)
    entry = find_cloud_endpoint(eps, base)
    if entry is None:
        if len(eps) >= CLOUD_ENDPOINTS_MAX:
            raise ValueError("список адресов полон")
        entry = {"base": base, "key_env": new_cloud_key_env(eps, base),
                 "model": "", "family": "", "vision": "", "service_thinking": "",
                 "effort": clean_effort(None)}
        eps.append(entry)
    if choice:
        entry.update(model=str(choice.get("model") or ""),
                     family=str(choice.get("family") or ""),
                     vision=str(choice.get("vision") or ""),
                     service_thinking=str(choice.get("service_thinking") or ""),
                     effort=clean_effort(choice.get("effort")))
    llm.cloud_endpoints = clean_cloud_endpoints(eps)
    return dict(find_cloud_endpoint(llm.cloud_endpoints, base) or entry)


def forget_cloud_endpoint(llm, base: str) -> tuple[dict | None, bool]:
    eps = cloud_endpoints(llm)
    entry = find_cloud_endpoint(eps, base)
    if entry is None:
        return None, False
    eps.remove(entry)
    llm.cloud_endpoints = eps
    return entry, not any(e["key_env"] == entry["key_env"] for e in eps)


def seed_cloud_endpoints(llm, has_key) -> bool:
    eps = cloud_endpoints(llm)
    before = [dict(e) for e in eps]

    def add(base: str, env: str = "") -> None:
        if len(eps) < CLOUD_ENDPOINTS_MAX and find_cloud_endpoint(eps, base) is None:
            same_host = any(cloud_host(e["base"]) == cloud_host(base) for e in eps)
            eps.append({"base": base, "model": "", "family": "", "vision": "",
                        "service_thinking": "", "effort": clean_effort(None),
                        "key_env": (env if env and not same_host
                                    else new_cloud_key_env(eps, base))})

    base = normalize_cloud_base(getattr(llm, "cloud_base", ""))
    if valid_cloud_base(base):
        old_host = (getattr(llm, "cloud_key_host", "") or "").strip().lower()
        legacy = (old_host and old_host == cloud_host(base)
                  and not registry_key_env(base)
                  and not any(e["key_env"] == CUSTOM_CLOUD_KEY_ENV for e in eps)
                  and has_key(CUSTOM_CLOUD_KEY_ENV))
        add(base, CUSTOM_CLOUD_KEY_ENV if legacy else "")
        current = find_cloud_endpoint(eps, base)
        model = (getattr(llm, "cloud_model", "") or "").strip()
        if current is not None and not current["model"] and model:
            current.update(model=model,
                           family=(getattr(llm, "cloud_family", "") or ""),
                           vision=(getattr(llm, "cloud_vision", "") or ""),
                           service_thinking=(
                               getattr(llm, "cloud_service_thinking", "") or ""),
                           effort=cloud_effort(llm))
    for known, env in registry_endpoints():
        if has_key(env):
            add(known, env)
    eps = clean_cloud_endpoints(eps)
    if eps == before:
        return False
    llm.cloud_endpoints = eps
    return True


def find_cloud_entry(base: str, model: str) -> str:
    b = normalize_cloud_base(base).lower()
    m = (model or "").strip().lower()
    if not b or not m:
        return ""
    for key, spec in LLM_MODELS.items():
        remote = spec.get("remote") or {}
        if key == CUSTOM_CLOUD_KEY or not remote:
            continue
        if (normalize_cloud_base(remote.get("base", "")).lower() == b
                and str(remote.get("model", "")).lower() == m):
            return key
    return ""


def _model_words(model: str) -> list[str]:
    import re
    return re.findall(r"[a-z]+|\d+", (model or "").lower().rsplit("/", 1)[-1])


def _model_billions(model: str) -> float:
    import re
    sizes = re.findall(r"(?<![a-z0-9.])(?:(\d+)x)?(\d+(?:\.\d+)?)b(?![a-z0-9])",
                       (model or "").lower())
    return max((float(n) * int(times or 1) for times, n in sizes), default=0.0)


def guess_cloud_family(model: str) -> str:
    name = (model or "").lower()
    for p in CLOUD_PROFILES:
        if any(mark in name for mark in p["marks"]):
            return p["family"]
    words = _model_words(model)
    small = _SMALL_WORDS.intersection(words)
    if any(line in words for line in _STRONG_FLASH):
        small = small - {"flash"}
    if small:
        return SMALL_PROFILE
    size = _model_billions(model)
    if size:
        return STRONG_PROFILE if size >= STRONG_FROM_B else SMALL_PROFILE
    strong = (any(line in words for line in _STRONG_LINES)
              or any(pair <= set(words) for pair in _STRONG_PAIRS))
    return STRONG_PROFILE if strong else SMALL_PROFILE


def guess_cloud_vision(model: str) -> bool:
    words = _model_words(model)
    if _VISION_WORDS.intersection(words):
        return True
    return "oss" not in words and any(line in words for line in _VISION_LINES)


def cloud_profile(family: str) -> dict:
    f = clean_cloud_profile(family) or SMALL_PROFILE
    return next(p for p in CLOUD_PROFILES if p["family"] == f)


def auto_cloud_profile(base: str, model: str) -> tuple[dict, bool]:
    spec = LLM_MODELS.get(find_cloud_entry(base, model))
    if spec:
        return cloud_profile(spec["family"]), bool(spec["remote"].get("vision"))
    prof = cloud_profile(guess_cloud_family(model))
    return prof, bool(prof["vision"] or guess_cloud_vision(model))


def custom_cloud_spec(base: str, model: str, family: str = "", vision: str = "",
                      key_env: str = "") -> dict:
    base = normalize_cloud_base(base)
    model = (model or "").strip()
    prof = cloud_profile(family or guess_cloud_family(model))
    like = prof.get("spec") or LLM_MODELS[prof["like"]]
    sees = (vision == "on" if vision in ("on", "off")
            else prof["vision"] or guess_cloud_vision(model))
    return {
        "label": f"{model} (облако, {cloud_host(base)})",
        "model": "",
        "mmproj": "",
        "family": prof["family"],
        "ctx": like["ctx"],
        "history_budget": like["history_budget"],
        "ctx_steps": [list(p) for p in like["ctx_steps"]],
        "history_messages": like["history_messages"],
        "silence_budget_s": like["silence_budget_s"],
        "remote": {
            "base": base,
            "model": model,
            "key_env": key_env or new_cloud_key_env([], base),
            "reasoning_effort": "low",
            "vision": bool(sees),
            "window": int(prof.get("window") or 0),
        },
    }


def resolve_cloud_choice(config: "AppConfig") -> str:
    llm = config.llm
    base = normalize_cloud_base(getattr(llm, "cloud_base", ""))
    model = (getattr(llm, "cloud_model", "") or "").strip()
    family = clean_cloud_profile(getattr(llm, "cloud_family", ""))
    vision = (getattr(llm, "cloud_vision", "") or "").strip().lower()
    if not valid_cloud_base(base) or not model:
        LLM_MODELS.pop(CUSTOM_CLOUD_KEY, None)
        return ""
    known = find_cloud_entry(base, model)
    if known and not family and vision not in ("on", "off"):
        LLM_MODELS.pop(CUSTOM_CLOUD_KEY, None)
        return known
    LLM_MODELS[CUSTOM_CLOUD_KEY] = custom_cloud_spec(base, model, family, vision,
                                                     cloud_key_env(llm, base))
    return CUSTOM_CLOUD_KEY


def remember_model_choice(config: "AppConfig", choice: str) -> None:
    config.llm.cloud_choice = choice if is_remote_choice(choice) else "off"


def persisted_model_choice(config: "AppConfig") -> str:
    live = config.llm.model_choice
    if not is_remote_choice(live):
        return live
    local = config.llm.local_model_choice
    return local if local in LLM_MODELS and not is_remote_choice(local) else "gemma"


def boot_model_choice(config: "AppConfig") -> str:
    resolve_cloud_choice(config)
    saved = config.llm.model_choice
    if saved in LLM_MODELS and not is_remote_choice(saved):
        config.llm.local_model_choice = saved
    local = persisted_model_choice(config) if is_remote_choice(saved) else saved
    env = _os.environ.get("MAIDLINK_MODEL")
    if env is not None:
        env = env.strip().lower()
        return env if env in LLM_MODELS else local
    cc = (config.llm.cloud_choice or "").strip().lower()
    return cc if is_remote_choice(cc) else local


def model_label(key: str) -> str:
    spec = LLM_MODELS.get(key) or {}
    label = spec.get("label") or key
    vram = spec.get("vram_gb")
    return f"{label} ({vram:g} ГБ)" if vram else label


def resolve_ctx_step(spec: dict, override: int | None) -> tuple[int, int]:
    ctx = int(spec.get("ctx") or 0)
    hist = int(spec.get("history_budget", 12000))
    if override:
        for pair in spec.get("ctx_steps") or []:
            if int(pair[0]) == int(override):
                return int(pair[0]), int(pair[1])
    return ctx, hist


LLM_PRESETS: dict[str, dict] = {
    "standard": {
        "label": "Стандартный",
        "model": "gemma",
        "reasoning_mode": "fast",
        "summary": "Быстрые ответы, видит картинки. Хватает для повседневного общения.",
        "speed": 3,
    },
    "balanced": {
        "label": "Сбалансированный",
        "model": "gemma-strong-fast",
        "reasoning_mode": "fast",
        "summary": "Умнее стандартного и заметно быстрее рассудительного. Без vision.",
        "speed": 2,
    },
    "reasoning": {
        "label": "Рассудительный",
        "model": "gemma-strong",
        "reasoning_mode": "fast",
        "summary": "Умнее и тоньше в прозе и психологии, но заметно медленнее. Без vision.",
        "speed": 1,
    },
    "custom": {
        "label": "Пользовательский",
        "summary": "Модель, окно контекста и режим рассуждений — вручную.",
    },
}
PRESET_ORDER = ["standard", "balanced", "reasoning", "custom"]


def preset_matches(config: "AppConfig", key: str) -> bool:
    p = LLM_PRESETS.get(key) or {}
    model = p.get("model")
    if not model:
        return False
    llm = config.llm
    if llm.model_choice != model:
        return False
    if (getattr(llm, "ctx_overrides", None) or {}).get(model):
        return False
    return llm.reasoning_mode == p.get("reasoning_mode")


def resolve_preset(config: "AppConfig") -> str:
    saved = getattr(config.llm, "preset", "") or ""
    if saved == "custom":
        return "custom"
    if saved in LLM_PRESETS and preset_matches(config, saved):
        return saved
    for key in PRESET_ORDER:
        if preset_matches(config, key):
            return key
    return "custom"


def apply_preset_choice(config: "AppConfig", key: str) -> bool:
    p = LLM_PRESETS.get(key)
    if p is None:
        return False
    config.llm.preset = key
    model = p.get("model")
    if not model:
        return True
    over = dict(getattr(config.llm, "ctx_overrides", None) or {})
    over.pop(model, None)
    config.llm.ctx_overrides = over
    config.llm.reasoning_mode = p["reasoning_mode"]
    return apply_model_choice(config, model)


def apply_model_choice(config: "AppConfig", choice: str) -> bool:
    spec = LLM_MODELS.get(choice)
    if spec is None:
        return False
    config.llm.model = spec["model"]
    config.llm.server_mmproj = spec["mmproj"]
    config.llm.family = spec["family"]
    config.llm.model_choice = choice
    _remote = spec.get("remote") or {}
    config.llm.remote_base = str(_remote.get("base") or "")
    config.llm.remote_model = str(_remote.get("model") or "")
    config.llm.remote_key_env = str(_remote.get("key_env") or "")
    config.llm.remote_reasoning_effort = str(_remote.get("reasoning_effort") or "low")
    config.llm.remote_vision = bool(_remote.get("vision", False))
    config.llm.remote_pricing = dict(_remote.get("pricing") or {})
    if not _remote:
        config.llm.local_model_choice = choice
    _ov = (getattr(config.llm, "ctx_overrides", None) or {}).get(choice)
    ctx, hist = resolve_ctx_step(spec, _ov)
    if ctx:
        args = config.llm.server_launch_args
        for i, a in enumerate(args[:-1]):
            if a == "-c":
                args[i + 1] = str(ctx)
                break
        else:
            config.llm.server_launch_args = list(args) + ["-c", str(ctx)]
    config.llm.max_history_tokens = hist
    config.llm.remote_window = int(_remote.get("window") or ctx) if _remote else 0
    config.llm.max_history_messages = int(spec.get("history_messages", 300))
    config.llm.server_mtp_draft = spec.get("mtp", "")
    args = config.llm.server_launch_args
    for i, a in enumerate(args[:-1]):
        if a == "-ngl":
            args[i + 1] = "auto"
            break
    else:
        config.llm.server_launch_args = list(args) + ["-ngl", "auto"]
    rb = int(spec.get("reasoning_budget", 8192))
    args = config.llm.server_launch_args
    for i, a in enumerate(args[:-1]):
        if a == "--reasoning-budget":
            args[i + 1] = str(rb)
            break
    else:
        config.llm.server_launch_args = list(args) + ["--reasoning-budget", str(rb)]
    config.llm.server_extra_args = list(spec.get("extra_args", []))
    return True
