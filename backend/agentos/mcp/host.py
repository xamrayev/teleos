"""MCP Host: tashqi MCP serverlarga ulanish (docs/07-mcp.md).

Har bir server tool'i reyestrga `mcp__<server>__<tool>` nomi bilan qo'shiladi va
sozlamadagi ruxsat darajasini oladi (standart: external — tasdiq bilan).
Kutubxona: modelcontextprotocol/python-sdk (`mcp` 2.x `Client`).
"""

from __future__ import annotations

import contextlib
import logging
import re
from dataclasses import dataclass, field
from typing import Any

from ..config import MCPServerEntry, Settings
from ..tools import Permission, ToolContext, ToolError, ToolRegistry, ToolSpec

log = logging.getLogger("agentos.mcp")


def _safe(name: str) -> str:
    return re.sub(r"[^a-zA-Z0-9_-]", "_", name)[:40]


@dataclass
class ServerState:
    name: str
    entry: MCPServerEntry
    status: str = "stopped"   # stopped | connected | error | disabled
    error: str | None = None
    tools: list[dict[str, Any]] = field(default_factory=list)
    client: Any = None
    stack: contextlib.AsyncExitStack | None = None


def _client_for(entry: MCPServerEntry) -> Any:
    from mcp import Client
    from mcp.client.stdio import StdioServerParameters

    if entry.transport == "stdio":
        if not entry.command:
            raise ValueError("stdio server uchun 'command' kerak")
        return Client(StdioServerParameters(command=entry.command, args=entry.args, env=entry.env or None),
                      read_timeout_seconds=60)
    if not entry.url:
        raise ValueError("http server uchun 'url' kerak")
    if entry.headers:
        import httpx2
        from mcp.client.streamable_http import streamable_http_client

        return Client(streamable_http_client(entry.url, http_client=httpx2.AsyncClient(headers=entry.headers)),
                      read_timeout_seconds=60)
    return Client(entry.url, read_timeout_seconds=60)


def _result_to_json(result: Any) -> Any:
    parts: list[Any] = []
    for c in getattr(result, "content", None) or []:
        text = getattr(c, "text", None)
        parts.append(text if text is not None else c.model_dump(exclude_none=True))
    out: Any = getattr(result, "structured_content", None) or (parts[0] if len(parts) == 1 else parts)
    if getattr(result, "is_error", False):
        raise ToolError(str(out))
    return out


class MCPHost:
    def __init__(self, settings: Settings, registry: ToolRegistry):
        self.settings = settings
        self.registry = registry
        self.servers: dict[str, ServerState] = {
            name: ServerState(name, entry, status="stopped" if entry.enabled else "disabled")
            for name, entry in settings.mcp.servers.items()
        }

    async def start(self) -> None:
        for state in self.servers.values():
            if state.entry.enabled:
                await self.connect(state.name)

    async def connect(self, name: str, client: Any = None) -> ServerState:
        """`client` — testlarda in-process server uchun tayyor `mcp.Client`."""
        state = self.servers[name]
        await self.disconnect(name)
        stack = contextlib.AsyncExitStack()
        try:
            cl = await stack.enter_async_context(client or _client_for(state.entry))
            listed = await cl.list_tools()
        except Exception as exc:  # noqa: BLE001
            await stack.aclose()
            state.status, state.error = "error", f"{type(exc).__name__}: {exc}"[:500]
            log.warning("MCP %s ulanmadi: %s", name, state.error)
            return state
        state.client, state.stack, state.status, state.error = cl, stack, "connected", None
        state.tools = []
        for t in listed.tools:
            perm = Permission(state.entry.tools.get(t.name, state.entry.permission))
            full = f"mcp__{_safe(name)}__{_safe(t.name)}"
            state.tools.append({"name": t.name, "registered_as": full, "permission": perm.value,
                                "description": t.description or ""})
            self.registry.add(ToolSpec(
                name=full, description=f"[MCP: {name}] {t.description or t.name}", permission=perm,
                fn=self._caller(name, t.name), params_schema=dict(t.input_schema or {"type": "object", "properties": {}}),
                tags=["mcp"], source=f"mcp:{name}"))
        return state

    def _caller(self, server: str, tool: str):
        async def call(ctx: ToolContext, **arguments: Any) -> Any:
            st = self.servers.get(server)
            if not st or st.status != "connected":
                raise ToolError(f"MCP server ulanmagan: {server}")
            ctx.db.audit(ctx.actor, "mcp.call", f"{server}/{tool}", {"run_id": ctx.run_id})
            return _result_to_json(await st.client.call_tool(tool, arguments))

        return call

    async def disconnect(self, name: str) -> None:
        state = self.servers[name]
        self.registry.remove_source(f"mcp:{name}")
        if state.stack:
            try:
                await state.stack.aclose()
            except Exception:  # noqa: BLE001
                pass
        state.client = state.stack = None
        state.tools = []
        if state.status == "connected":
            state.status = "stopped"

    async def enable(self, name: str) -> ServerState:
        self.servers[name].entry.enabled = True
        return await self.connect(name)

    async def disable(self, name: str) -> ServerState:
        await self.disconnect(name)
        st = self.servers[name]
        st.entry.enabled, st.status = False, "disabled"
        return st

    async def stop(self) -> None:
        for name in list(self.servers):
            await self.disconnect(name)

    def describe(self) -> list[dict[str, Any]]:
        return [{"name": s.name, "transport": s.entry.transport, "status": s.status, "error": s.error,
                 "permission": s.entry.permission, "tools": s.tools} for s in self.servers.values()]
