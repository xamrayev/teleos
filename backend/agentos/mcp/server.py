"""O'z MCP serverimiz: Agent OS tool'lari, resurslari va skill'larini boshqa agentlarga ochadi.

Claude Desktop / Claude Code / Cursor:  {"command": "agentos", "args": ["mcp", "serve"]}
`external` tool'lar bu yerda ham Agent OS tasdiq navbatidan o'tadi.
"""

from __future__ import annotations

import inspect
import json
from typing import TYPE_CHECKING, Any, get_type_hints

from ..tools import Permission, ToolContext, ToolError, ToolSpec

if TYPE_CHECKING:
    from ..app import AgentOS

APPROVAL_TIMEOUT = 300.0


def build_mcp_server(os_: "AgentOS") -> Any:
    from mcp.server.mcpserver import MCPServer

    cfg = os_.settings.mcp_server
    exposed = {Permission(p) for p in cfg.expose}
    if cfg.allow_external:
        exposed.add(Permission.EXTERNAL)

    server = MCPServer(name="agentos", title="Telegram Agent OS", version="0.1.0",
                       instructions=("Foydalanuvchining Telegram chatlari, workspace fayllari va vazifalari. "
                                     "Yuborish tool'lari foydalanuvchi tasdig'ini kutadi."))

    def ctx() -> ToolContext:
        return ToolContext(settings=os_.settings, db=os_.db, telegram=os_.telegram, workspace=os_.workspace,
                           skills=os_.skills, mode="work", actor="mcp-client")

    def make_fn(spec: ToolSpec):
        async def fn(**kwargs: Any) -> str:
            c = ctx()
            perm = os_.registry.permission_of(spec)
            if perm is Permission.EXTERNAL or os_.registry.needs_approval(spec, os_.settings.permissions.modify,
                                                                           os_.settings.permissions.overrides):
                approved = await os_.request_approval(spec, kwargs, source="mcp", timeout=APPROVAL_TIMEOUT)
                if not approved:
                    raise ToolError("Foydalanuvchi rad etdi yoki tasdiq muddati o'tdi")
            result = await spec.invoke(c, kwargs)
            return result if isinstance(result, str) else json.dumps(result, ensure_ascii=False, default=str)

        # MCPServer argument sxemasini imzodan yasaydi: asl funksiya imzosini ctx'siz beramiz.
        sig = inspect.signature(spec.fn)
        hints = get_type_hints(spec.fn)
        params = [p.replace(annotation=hints.get(p.name, Any)) for p in list(sig.parameters.values())[1:]]
        fn.__signature__ = sig.replace(parameters=params, return_annotation=str)  # type: ignore[attr-defined]
        fn.__annotations__ = {p.name: hints.get(p.name, Any) for p in params} | {"return": str}
        fn.__name__ = spec.name
        return fn

    for spec in os_.registry.list():
        if spec.source != "builtin" or os_.registry.permission_of(spec) not in exposed:
            continue
        server.add_tool(make_fn(spec), name=spec.name, description=spec.description)

    @server.tool(name="run_agent", description="Agent OS ichidagi agentga topshiriq beradi va natijani qaytaradi. "
                                               "mode: ask (faqat o'qish) yoki work.")
    async def run_agent(prompt: str, mode: str = "ask", context: list[str] | None = None) -> str:
        run = await os_.runtime.create_run(prompt, mode=mode, context=context, wait=True)
        if run["status"] == "awaiting_approval":
            return f"Run {run['id']} foydalanuvchi tasdig'ini kutmoqda (Agent OS ilovasida)."
        return run.get("output") or run.get("error") or run["status"]

    @server.resource("agentos://chats", name="chats", mime_type="application/json")
    def chats() -> str:
        return json.dumps(os_.telegram.list_chats(), ensure_ascii=False)

    @server.resource("agentos://chats/{chat_id}/messages", name="chat_messages", mime_type="application/json")
    def chat_messages(chat_id: str) -> str:
        chat = os_.db.get("chats", chat_id)
        if not chat or chat["secret"]:
            raise ValueError("Chat topilmadi")
        return json.dumps(os_.telegram.messages(chat_id, limit=100), ensure_ascii=False)

    @server.resource("agentos://tasks", name="tasks", mime_type="application/json")
    def tasks() -> str:
        return json.dumps(os_.db.all("SELECT * FROM tasks ORDER BY status, created_at"), ensure_ascii=False)

    def skill_prompt(skill: Any):
        def prompt() -> str:
            return skill.body

        return prompt

    for skill in os_.skills.list():
        server.prompt(name=f"skill-{skill.name}", description=skill.description)(skill_prompt(skill))

    return server


async def serve_stdio(os_: "AgentOS") -> None:
    server = build_mcp_server(os_)
    await server.run_stdio_async()


async def serve_http(os_: "AgentOS", host: str, port: int) -> None:
    server = build_mcp_server(os_)
    await server.run_streamable_http_async(host=host, port=port)


__all__ = ["build_mcp_server", "serve_stdio", "serve_http"]
