from __future__ import annotations

import json

from tools.registry import ToolContext, ToolRegistry


def make_get_help_handler(registry: ToolRegistry):
    def handle(args: dict, ctx: ToolContext) -> str:
        name = (args.get("tool") or args.get("name") or "").strip()
        if ctx.debug:
            print(f"[MEM] get_help({name!r})")
        view = getattr(getattr(ctx, "memory", None), "family_tools", None)
        hidden, overrides = view() if callable(view) else (frozenset(), {})

        if not name:
            lines = ["=== Доступные инструменты ===\n"]
            lines_of = getattr(getattr(ctx, "memory", None), "family_summaries", None)
            own = lines_of() if callable(lines_of) else {}
            for t in registry.all():
                if t.name in hidden:
                    continue
                marker = "…" if t.tier == "rare" else " "
                lines.append(f"{marker} {own.get(t.name, t.summary)}")
            lines.append(
                "\n… — редкий инструмент: в твоём наборе вызова его нет, "
                "сначала уточни детали через get_help(tool=...)."
            )
            lines.append("Для подробностей: get_help(tool=\"имя_инструмента\")")
            return "\n".join(lines)

        tool = registry.get(name)
        if not tool or name in hidden:
            return (f"Инструмент «{name}» не найден. "
                    "Вызови get_help() без аргумента чтобы увидеть список.")

        schema = overrides.get(name, tool.schema)
        own_help = tool.help
        if tool.help_male:
            from services.self_styling import body_of
            if (body_of(getattr(ctx, "identity", None)) or {}).get("gender") == "male":
                own_help = tool.help_male
        body = schema.get("description", own_help) if name in overrides else own_help
        schema_json = json.dumps(schema, ensure_ascii=False, indent=2)
        return (
            f"=== {tool.name} ===\n"
            f"Категория: {tool.capability} · тир: {tool.tier}\n\n"
            f"{body}\n\n"
            f"--- JSON-схема параметров ---\n{schema_json}"
        )

    return handle
