"""Tool reyestri va ruxsat darajalari (docs/05-tools-va-ruxsatlar.md).

Tool'lar oddiy Python funksiyalari: birinchi argumenti `ToolContext`, qolganlari
JSON sxemaga aylanadi. Reyestr ulardan `openai-agents` uchun `FunctionTool`,
MCP server uchun va to'g'ridan-to'g'ri chaqiruv (API/SDK) uchun foydalanadi.
"""

from __future__ import annotations

import inspect
import json
from dataclasses import dataclass, field
from enum import Enum
from typing import TYPE_CHECKING, Any, Awaitable, Callable, get_type_hints

from pydantic import Field, create_model

if TYPE_CHECKING:
    from ..config import Settings
    from ..storage import Database
    from ..telegram.gateway import TelegramGateway
    from ..workspace.store import Workspace
    from ..skills.loader import SkillLibrary


class Permission(str, Enum):
    READ = "read"
    PREPARE = "prepare"
    MODIFY = "modify"
    EXTERNAL = "external"

    @property
    def rank(self) -> int:
        return ["read", "prepare", "modify", "external"].index(self.value)


MODE_PERMISSIONS: dict[str, set[Permission]] = {
    "ask": {Permission.READ},
    "work": {Permission.READ, Permission.PREPARE, Permission.MODIFY, Permission.EXTERNAL},
    "auto": {Permission.READ, Permission.PREPARE, Permission.MODIFY},
}


class ToolError(Exception):
    """Modelga tushunarli xato matni bilan qaytadigan xato."""


@dataclass
class ToolContext:
    """Har bir tool chaqiruviga beriladigan kontekst."""

    settings: "Settings"
    db: "Database"
    telegram: "TelegramGateway"
    workspace: "Workspace"
    skills: "SkillLibrary"
    run_id: str | None = None
    mode: str = "work"
    context_chats: list[str] = field(default_factory=list)
    actor: str = "agent"
    sources: list[dict[str, Any]] = field(default_factory=list)
    artifacts: list[dict[str, Any]] = field(default_factory=list)
    extra: dict[str, Any] = field(default_factory=dict)

    def add_source(self, **source: Any) -> None:
        def k(s: dict[str, Any]) -> tuple[Any, ...]:
            return (s.get("chat_id"), s.get("message_id"), s.get("file_id"), s.get("folder"), s.get("file_name"))

        key = k(source)
        if not any(k(s) == key for s in self.sources):
            self.sources.append(source)

    def add_artifact(self, **artifact: Any) -> None:
        self.artifacts.append(artifact)

    def allowed_chat(self, chat_id: str) -> bool:
        chat = self.db.get("chats", chat_id)
        if chat is None or chat["secret"]:
            return False
        return not self.context_chats or chat_id in self.context_chats


@dataclass
class ToolSpec:
    name: str
    description: str
    permission: Permission
    fn: Callable[..., Awaitable[Any] | Any]
    params_schema: dict[str, Any]
    tags: list[str] = field(default_factory=list)
    preview: Callable[[ToolContext, dict[str, Any]], dict[str, Any]] | None = None
    source: str = "builtin"   # builtin | mcp:<server> | skill
    # Tasdiq so'ralishidan OLDIN argumentlarni tekshiradi (ToolError). Noto'g'ri chaqiruv foydalanuvchiga
    # tasdiq kartasi sifatida chiqmaydi — agent xatoni darhol oladi.
    check: Callable[[ToolContext, dict[str, Any]], None] | None = None

    async def invoke(self, ctx: ToolContext, arguments: dict[str, Any]) -> Any:
        result = self.fn(ctx, **arguments)
        if inspect.isawaitable(result):
            result = await result
        return result

    def describe(self) -> dict[str, Any]:
        return {"name": self.name, "description": self.description, "permission": self.permission.value,
                "parameters": self.params_schema, "tags": self.tags, "source": self.source}


def _schema_from_signature(fn: Callable[..., Any]) -> dict[str, Any]:
    sig = inspect.signature(fn)
    hints = get_type_hints(fn)
    fields: dict[str, Any] = {}
    for i, (name, param) in enumerate(sig.parameters.items()):
        if i == 0:
            continue  # ctx
        annotation = hints.get(name, Any)
        default = ... if param.default is inspect.Parameter.empty else param.default
        fields[name] = (annotation, Field(default))
    model = create_model(f"{fn.__name__}_args", **fields)  # type: ignore[call-overload]
    schema = model.model_json_schema()
    schema.pop("title", None)
    for prop in schema.get("properties", {}).values():
        prop.pop("title", None)
    schema.setdefault("properties", {})
    schema["additionalProperties"] = False
    return schema


_BUILTINS: list[ToolSpec] = []


def tool(
    permission: Permission | str,
    *,
    name: str | None = None,
    tags: list[str] | None = None,
    preview: Callable[[ToolContext, dict[str, Any]], dict[str, Any]] | None = None,
    check: Callable[[ToolContext, dict[str, Any]], None] | None = None,
) -> Callable[[Callable[..., Any]], Callable[..., Any]]:
    """Funksiyani tayyor tool sifatida ro'yxatga oladi. Docstring — tavsif."""

    def deco(fn: Callable[..., Any]) -> Callable[..., Any]:
        spec = ToolSpec(
            name=name or fn.__name__,
            description=inspect.cleandoc(fn.__doc__ or fn.__name__),
            permission=Permission(permission),
            fn=fn,
            params_schema=_schema_from_signature(fn),
            tags=tags or [],
            preview=preview,
            check=check,
        )
        _BUILTINS.append(spec)
        fn.__tool_spec__ = spec  # type: ignore[attr-defined]
        return fn

    return deco


class ToolRegistry:
    def __init__(self) -> None:
        self._tools: dict[str, ToolSpec] = {}
        self.overrides: dict[str, Permission] = {}

    @classmethod
    def with_builtins(cls) -> "ToolRegistry":
        from . import builtin  # noqa: F401 — dekoratorlar ishga tushadi

        reg = cls()
        for spec in _BUILTINS:
            reg.add(spec)
        return reg

    def add(self, spec: ToolSpec) -> None:
        self._tools[spec.name] = spec

    def remove_source(self, source: str) -> None:
        for name in [n for n, s in self._tools.items() if s.source == source]:
            del self._tools[name]

    def get(self, name: str) -> ToolSpec:
        if name not in self._tools:
            raise KeyError(name)
        return self._tools[name]

    def list(self) -> list[ToolSpec]:
        return sorted(self._tools.values(), key=lambda s: (s.source != "builtin", s.name))

    def permission_of(self, spec: ToolSpec) -> Permission:
        return self.overrides.get(spec.name, spec.permission)

    def for_mode(self, mode: str) -> list[ToolSpec]:
        allowed = MODE_PERMISSIONS.get(mode, MODE_PERMISSIONS["ask"])
        return [s for s in self.list() if self.permission_of(s) in allowed]

    def needs_approval(self, spec: ToolSpec, modify_policy: str = "auto", per_tool: dict[str, str] | None = None) -> bool:
        perm = self.permission_of(spec)
        if perm is Permission.EXTERNAL:
            return True  # o'zgarmas qoida
        if per_tool and per_tool.get(spec.name) == "ask":
            return True
        return perm is Permission.MODIFY and modify_policy == "ask"

    async def call(self, name: str, ctx: ToolContext, arguments: dict[str, Any] | None = None) -> Any:
        """To'g'ridan-to'g'ri chaqiruv (API, MCP, testlar). Tasdiqni chaqiruvchi tekshiradi."""
        spec = self.get(name)
        return await spec.invoke(ctx, arguments or {})


def to_text(result: Any, limit: int) -> str:
    text = result if isinstance(result, str) else json.dumps(result, ensure_ascii=False, default=str)
    if len(text) > limit:
        text = text[:limit] + "\n...[qisqartirildi]"
    return text
