from __future__ import annotations

from tools.registry import TIER_CONTEXTUAL, Tool, ToolContext

ADDON_CAPABILITY = "addon"


def _state_of(ctx: ToolContext) -> dict | None:
    return getattr(ctx.memory, "_session_state_ref", None)


def _make_handler(addon_id: str, tool_name: str):
    def handler(args: dict, ctx: ToolContext) -> str:
        from app_paths import PROJECT_ROOT
        from services import addon_runtime as rt
        from services import addons
        addon = addons.enabled_addon(PROJECT_ROOT, addon_id)
        if addon is None:
            return f"Аддон с инструментом {tool_name} сейчас выключен."
        state = _state_of(ctx)
        res = rt.call(PROJECT_ROOT, addon, "tool", tool_name, state=state,
                      extra={"args": args if isinstance(args, dict) else {}})
        if res is None:
            return f"Инструмент {tool_name} аддона «{addon.name}» сейчас не отвечает."
        if not res.ok:
            return (f"Инструмент {tool_name} аддона «{addon.name}» не сработал. "
                    "Скажи собеседнику, что игра или функция аддона сейчас недоступна.")
        out = rt.apply_effects(PROJECT_ROOT, addon, res.effects, state)
        if out["notice"]:
            ctx.pending_actions.append({"kind": "addon_notice", "addon_id": addon.id,
                                        "name": addon.name, "text": out["notice"]})
        if out["panel"]:
            ctx.pending_actions.append({"kind": "addon_panel", "addon_id": addon.id,
                                        "open": bool(out.get("open"))})
        if out.get("sound"):
            ctx.pending_actions.append({"kind": "addon_sound", "addon_id": addon.id,
                                        "src": out["sound"]})
        return f"[аддон «{addon.name}»]\n{res.effects.result}"
    return handler


def register_addon_tools(registry) -> list[str]:
    try:
        from app_paths import PROJECT_ROOT
        from services import addon_api as api
        from services import addon_runtime as rt
        from services import addons
    except Exception as e:
        print(f"[addons] инструменты аддонов не подключены: {e}")
        return []
    if not rt.available():
        return []
    added: list[str] = []
    for addon in addons.enabled_addons(PROJECT_ROOT):
        if api.PERM_TOOLS not in addons.granted_permissions(PROJECT_ROOT, addon):
            continue
        for t in addon.api.tools:
            if registry.get(t["name"]) is not None:
                addons._warn_once(f"{addon.id}: инструмент {t['name']} уже есть — "
                                  f"аддонный не подключён")
                continue
            schema = {"name": t["name"], "description": t["description"],
                      "parameters": t["parameters"]}
            registry.register(Tool(
                name=t["name"],
                schema=schema,
                handler=_make_handler(addon.id, t["name"]),
                summary=f"{t['description'][:120]} (аддон «{addon.name}»)",
                help=f"Инструмент аддона «{addon.name}».\n{t['description']}",
                tier=TIER_CONTEXTUAL,
                capability=ADDON_CAPABILITY,
            ))
            added.append(t["name"])
    return added
