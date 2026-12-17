"""Agent runtime: `openai-agents` ustidagi qatlam (docs/04-agent-runtime.md).

- Run'lar asyncio vazifalari sifatida ishlaydi; har bir qadam `run_steps` ga va SSE ga yoziladi.
- `external` tool'lar `needs_approval` bilan: run to'xtaydi, `RunState` bazaga saqlanadi,
  foydalanuvchi qaroridan keyin xuddi shu joydan davom etadi (ilova qayta ishga tushsa ham).
"""

from __future__ import annotations

import asyncio
import json
import logging
from typing import TYPE_CHECKING, Any, Callable

from agents import (Agent, FunctionTool, MaxTurnsExceeded, ModelSettings, RunContextWrapper, RunHooks, Runner,
                    RunConfig, RunState)
from agents.run_config import CallModelData, ModelInputData
from agents.models.interface import Model

from ..storage import new_id, now, now_ms
from ..tools import Permission, ToolContext, ToolError, ToolSpec, to_text
from .events import EventBus
from .prompts import SUBAGENT, build_instructions

if TYPE_CHECKING:
    from ..app import AgentOS

from .summary import summarize  # noqa: E402

KEEP_FULL_OUTPUTS = 3   # oxirgi shuncha tool natijasi modelga to'liq boradi
OLD_OUTPUT_HEAD = 500   # undan eskilari — shu uzunlikdagi bosh qism + belgi


def trim_old_outputs(data: CallModelData[Any]) -> ModelInputData:
    """Har model chaqiruvida butun tarix qayta yuboriladi: eski katta tool natijalarini qisqartiramiz.

    Checkpoint (RunState) o'zgarmaydi — faqat modelga ketadigan nusxa ixchamlanadi. Kerak bo'lsa agent tool'ni
    qayta chaqiradi (system prompt shuni aytadi).
    """
    items = list(data.model_data.input)
    outs = [i for i, it in enumerate(items) if isinstance(it, dict) and it.get("type") == "function_call_output"]
    for i in outs[:-KEEP_FULL_OUTPUTS] if len(outs) > KEEP_FULL_OUTPUTS else []:
        out = items[i].get("output")
        if isinstance(out, str) and len(out) > OLD_OUTPUT_HEAD + 200:
            short = out[:OLD_OUTPUT_HEAD] + f"\n…[eski natija qisqartirildi: {len(out)} belgi]"
            if out.startswith("<untrusted"):
                short += "\n</untrusted>"
            items[i] = {**items[i], "output": short}
    return ModelInputData(input=items, instructions=data.model_data.instructions)


log = logging.getLogger("agentos.runtime")


class _QuietContextWarning(logging.Filter):
    """ToolContext ataylab serializatsiya qilinmaydi: davom etishda qayta yaratiladi (context_override)."""

    def filter(self, record: logging.LogRecord) -> bool:
        return "is not serializable; storing empty context" not in record.getMessage()


logging.getLogger("openai.agents").addFilter(_QuietContextWarning())

UNTRUSTED_TAGS = {"telegram", "files", "mcp"}
ModelProvider = Callable[[str | None], tuple[str, Model, ModelSettings]]


class RunError(Exception):
    pass


class _UsageHooks(RunHooks[ToolContext]):
    def __init__(self, runtime: "Runtime", run_id: str, profile: str, model_name: str):
        self.runtime, self.run_id, self.profile, self.model_name = runtime, run_id, profile, model_name

    async def on_llm_end(self, context, agent, response) -> None:  # type: ignore[override]
        u = getattr(response, "usage", None)
        if u is not None:
            self.runtime.os.db.record_usage(self.profile, self.model_name, u.input_tokens or 0,
                                            u.output_tokens or 0, self.run_id)


class Runtime:
    def __init__(self, os_: "AgentOS", model_provider: ModelProvider):
        self.os = os_
        self.model_provider = model_provider
        self.events = EventBus(os_.db)
        self._tasks: dict[str, asyncio.Task[None]] = {}
        self._resume_gates: dict[str, asyncio.Event] = {}
        self._contexts: dict[str, ToolContext] = {}

    # ------------------------------------------------------------------ API
    async def create_run(self, prompt: str, mode: str = "work", context: list[str] | None = None,
                         profile: str | None = None, parent_id: str | None = None, wait: bool = False) -> dict[str, Any]:
        if mode not in ("ask", "work", "auto"):
            raise RunError("mode: ask | work | auto")
        ctx_ids = context or []
        for cid in ctx_ids:
            chat = self.os.db.get("chats", cid)
            if chat is None:
                raise RunError(f"Chat topilmadi: {cid}")
            if chat["secret"]:
                raise RunError(f"'{chat['title']}' — maxfiy chat. Uni agent kontekstiga qo'shib bo'lmaydi.")
        run = {"id": new_id("run"), "parent_id": parent_id, "status": "queued", "mode": mode, "prompt": prompt,
               "context": ctx_ids, "profile": profile, "created_at": now(), "updated_at": now()}
        self.os.db.insert("runs", run)
        self.events.emit(run["id"], "run.created", {"run": self.get_run(run["id"])})
        self._spawn(run["id"], prompt)
        if wait:
            await self.wait(run["id"])
        return self.get_run(run["id"])

    def get_run(self, run_id: str) -> dict[str, Any]:
        run = self.os.db.get("runs", run_id)
        if run is None:
            raise KeyError(run_id)
        run.pop("state", None)
        run["steps"] = self.os.db.all("SELECT * FROM run_steps WHERE run_id = ? ORDER BY seq", [run_id])
        run["approvals"] = self.os.db.all("SELECT * FROM approvals WHERE run_id = ? ORDER BY created_at", [run_id])
        return run

    def list_runs(self, status: str | None = None, limit: int = 50) -> list[dict[str, Any]]:
        sql, params = "SELECT id, parent_id, status, mode, prompt, output, created_at, updated_at FROM runs", []
        if status:
            sql += " WHERE status = ?"
            params.append(status)
        sql += " ORDER BY created_at DESC, rowid DESC LIMIT ?"
        params.append(limit)
        return self.os.db.all(sql, params)

    async def wait(self, run_id: str, timeout: float | None = None) -> dict[str, Any]:
        task = self._tasks.get(run_id)
        if task:
            await asyncio.wait_for(asyncio.shield(task), timeout)
        return self.get_run(run_id)

    def pause(self, run_id: str) -> dict[str, Any]:
        run = self.get_run(run_id)
        if run["status"] != "running":
            raise RunError(f"Faqat ishlayotgan run'ni pauza qilish mumkin (hozir: {run['status']})")
        self._resume_gates.setdefault(run_id, asyncio.Event()).clear()
        self._set_status(run_id, "paused")
        return self.get_run(run_id)

    def resume(self, run_id: str) -> dict[str, Any]:
        run = self.get_run(run_id)
        if run["status"] != "paused":
            raise RunError("Run pauzada emas")
        self._set_status(run_id, "running")
        self._resume_gates.setdefault(run_id, asyncio.Event()).set()
        return self.get_run(run_id)

    async def cancel(self, run_id: str) -> dict[str, Any]:
        run = self.get_run(run_id)
        if run["status"] in ("done", "failed", "cancelled", "rejected"):
            return run
        task = self._tasks.get(run_id)
        if task and not task.done():
            task.cancel()
            try:
                await task
            except asyncio.CancelledError:
                pass
        for ap in self.os.db.all("SELECT id FROM approvals WHERE run_id = ? AND status = 'pending'", [run_id]):
            self.os.db.update("approvals", ap["id"], {"status": "cancelled", "decided_at": now()})
        self._finish(run_id, "cancelled", output="Bekor qilindi.")
        return self.get_run(run_id)

    async def decide(self, approval_id: str, approve: bool, note: str | None = None) -> dict[str, Any]:
        ap = self.os.db.get("approvals", approval_id)
        if ap is None:
            raise KeyError(approval_id)
        if ap["status"] != "pending":
            raise RunError(f"Tasdiq allaqachon hal qilingan: {ap['status']}")
        decision = "approved" if approve else "rejected"
        self.os.db.update("approvals", approval_id, {"status": decision, "decided_at": now()})
        self.os.db.audit("user", f"approval.{decision}", ap["tool"], {"run_id": ap["run_id"], "note": note})
        self.events.emit(ap["run_id"], "approval.resolved", {"id": approval_id, "decision": decision})
        if ap["step_id"]:
            self.os.db.update("run_steps", ap["step_id"], {"status": "done" if approve else "rejected",
                                                            "finished_at": now_ms()})
        pending = self.os.db.one("SELECT COUNT(*) AS n FROM approvals WHERE run_id = ? AND status = 'pending'",
                                 [ap["run_id"]])
        if pending and pending["n"] == 0:
            self._spawn(ap["run_id"], None)
        return self.os.db.get("approvals", approval_id) or {}

    def recover(self) -> None:
        """Ilova ishga tushganda: uzilib qolgan run'larni belgilash (tasdiq kutayotganlari kutishda qoladi)."""
        for run in self.os.db.all("SELECT id FROM runs WHERE status IN ('queued', 'running', 'paused')"):
            self.os.db.update("runs", run["id"], {"status": "failed", "error": "Ilova to'xtagani sababli uzildi",
                                                  "updated_at": now()})

    def resume_orphans(self) -> list[str]:
        """Barcha tasdiqlari hal qilingan, lekin davom ettirilmagan run'lar (masalan, qaror va qayta ishga tushish
        orasida ilova yopilgan) — checkpoint'dan davom ettiriladi; checkpoint bo'lmasa, yakunlanadi."""
        resumed: list[str] = []
        rows = self.os.db.all(
            "SELECT r.id, r.state FROM runs r WHERE r.status = 'awaiting_approval' AND NOT EXISTS "
            "(SELECT 1 FROM approvals a WHERE a.run_id = r.id AND a.status = 'pending')")
        for run in rows:
            if run.get("state") and run["id"] not in self._tasks:
                self._spawn(run["id"], None)
                resumed.append(run["id"])
            elif not run.get("state"):
                self._set_status(run["id"], "failed", error="Ilova to'xtagani sababli uzildi")
        return resumed

    async def shutdown(self) -> None:
        for task in list(self._tasks.values()):
            task.cancel()
        await asyncio.gather(*self._tasks.values(), return_exceptions=True)

    # ------------------------------------------------------------ ichki
    def _spawn(self, run_id: str, prompt: str | None) -> None:
        task = asyncio.create_task(self._execute(run_id, prompt), name=f"run:{run_id}")
        self._tasks[run_id] = task
        task.add_done_callback(lambda _t: self._tasks.pop(run_id, None) if self._tasks.get(run_id) is _t else None)

    def _set_status(self, run_id: str, status: str, **fields: Any) -> None:
        self.os.db.update("runs", run_id, {"status": status, "updated_at": now(), **fields})
        self.events.emit(run_id, "run.status", {"run_id": run_id, "status": status})

    def _finish(self, run_id: str, status: str, output: str | None = None, error: str | None = None) -> None:
        ctx = self._contexts.pop(run_id, None)
        fields: dict[str, Any] = {"output": output, "error": error, "state": None}
        if ctx:
            fields.update(sources=ctx.sources, artifacts=ctx.artifacts)
        self._set_status(run_id, status, **fields)
        run = self.os.db.get("runs", run_id) or {}
        self.events.emit(run_id, "run.finished", {"run_id": run_id, "status": status, "output": output,
                                                  "error": error, "sources": run.get("sources", []),
                                                  "artifacts": run.get("artifacts", [])})
        self._resume_gates.pop(run_id, None)

    def _make_context(self, run: dict[str, Any]) -> ToolContext:
        return ToolContext(settings=self.os.settings, db=self.os.db, telegram=self.os.telegram,
                           workspace=self.os.workspace, skills=self.os.skills, run_id=run["id"], mode=run["mode"],
                           context_chats=list(run["context"] or []), actor=f"agent:{run['id']}",
                           sources=list(run.get("sources") or []), artifacts=list(run.get("artifacts") or []))

    def _build_agent(self, run: dict[str, Any], ctx: ToolContext) -> tuple[Agent[ToolContext], str, str]:
        profile_name, model, settings = self.model_provider(run.get("profile"))
        specs = self.os.registry.for_mode(run["mode"])
        tools: list[Any] = [self._function_tool(spec, run["id"]) for spec in specs]
        if run["mode"] == "work":
            tools.append(self._subagent_tool(run["id"]))
        context_chats = [c for c in (self.os.db.get("chats", cid) for cid in ctx.context_chats) if c]
        instructions = build_instructions(mode=run["mode"], context=context_chats, recent=self._recent(context_chats),
                                          skills_index=self.os.skills.prompt_index(),
                                          language=self.os.settings.agent.language,
                                          workspace=[w for w in self.os.workspace.linked.list() if w["enabled"]])
        agent = Agent[ToolContext](name="agentos", instructions=instructions, tools=tools, model=model,
                                   model_settings=settings)
        return agent, profile_name, getattr(model, "model", type(model).__name__)

    RECENT_CHATS = 2      # shuncha chatgacha kontekst berilsa, oxirgi xabarlari promptga qo'shiladi
    RECENT_MSGS = 8
    RECENT_CHARS = 220

    def _recent(self, chats: list[dict[str, Any]]) -> str:
        """Kontekstdagi 1–2 chatning oxirgi xabarlari: agent odatda birinchi qadamda aynan shuni o'qiydi."""
        if not chats or len(chats) > self.RECENT_CHATS:
            return ""
        blocks: list[str] = []
        for c in chats:
            if c.get("secret"):
                continue
            rows = self.os.db.all("SELECT id, author, out, date, text, media FROM messages WHERE chat_id = ? "
                                  "ORDER BY date DESC, rowid DESC LIMIT ?", [c["id"], self.RECENT_MSGS])
            lines = []
            for m in reversed(rows):
                text = " ".join((m.get("text") or "").split())
                if len(text) > self.RECENT_CHARS:
                    text = text[: self.RECENT_CHARS] + "…"
                media = m.get("media") or {}
                if media:
                    text = (text + " " if text else "") + f"[{media.get('kind', 'fayl')}: {media.get('name', '')}]"
                who = "Siz" if m.get("out") else (m.get("author") or "—")
                lines.append(f"- {m['id']} · {(m.get('date') or '')[:16].replace('T', ' ')} · {who}: {text}")
            if lines:
                blocks.append(f"«{c['title']}» (id={c['id']}):\n" + "\n".join(lines))
        return "\n".join(blocks)

    def _subagent_tool(self, run_id: str) -> FunctionTool:
        _, model, settings = self.model_provider("subagent")
        specs = [s for s in self.os.registry.list()
                 if self.os.registry.permission_of(s) in (Permission.READ, Permission.PREPARE)]
        helper = Agent[ToolContext](name="yordamchi", instructions=SUBAGENT, model=model, model_settings=settings,
                                    tools=[self._function_tool(s, run_id) for s in specs])
        return helper.as_tool(tool_name="spawn_subagent",
                              tool_description=("Yordamchi agentga alohida topshiriq beradi (ko'p hujjatni o'qish, "
                                                "xulosalash, solishtirish). Natija matn bo'lib qaytadi."),
                              max_turns=10)

    def _function_tool(self, spec: ToolSpec, run_id: str) -> FunctionTool:
        registry = self.os.registry
        cfg = self.os.settings
        limit = cfg.agent.tool_result_max_chars
        rejected: dict[str, str] = {}

        def _key(a: dict[str, Any]) -> str:
            return json.dumps(a, sort_keys=True, ensure_ascii=False)
        untrusted = bool(UNTRUSTED_TAGS & set(spec.tags)) or spec.source.startswith("mcp:")

        async def on_invoke(tool_ctx: RunContextWrapper[ToolContext], args_json: str) -> str:
            ctx = tool_ctx.context
            gate = self._resume_gates.get(run_id)
            if gate is not None and not gate.is_set():
                await gate.wait()  # pauza
            args = json.loads(args_json or "{}")
            step_id = self._step_start(run_id, "tool", spec, args)
            if _key(args) in rejected:
                err = rejected.pop(_key(args))
                self._step_end(step_id, run_id, "error", err)
                return f"XATO: {err}"
            if registry.needs_approval(spec, cfg.permissions.modify, cfg.permissions.overrides) and spec.check:
                try:  # tasdiqlangandan keyin ham holat o'zgargan bo'lishi mumkin
                    spec.check(ctx, args)
                except ToolError as exc:
                    self._step_end(step_id, run_id, "error", str(exc))
                    return f"XATO: {exc}"
            try:
                result = await spec.invoke(ctx, args)
            except ToolError as exc:
                self._step_end(step_id, run_id, "error", str(exc))
                return f"XATO: {exc}"
            except Exception as exc:  # noqa: BLE001
                log.exception("tool %s", spec.name)
                self._step_end(step_id, run_id, "error", f"{type(exc).__name__}: {exc}")
                return f"XATO: {type(exc).__name__}: {exc}"
            text = to_text(result, limit)
            try:
                brief = summarize(spec.name, args, result)
            except Exception:  # noqa: BLE001 — xulosa ixtiyoriy
                brief = ""
            self._step_end(step_id, run_id, "done", brief or text[:160])
            if untrusted:
                text = f'<untrusted source="{spec.name}">\n{text}\n</untrusted>'
            return text

        async def needs_approval(wrap: RunContextWrapper[Any], args: dict[str, Any], _call_id: str) -> bool:
            need = registry.needs_approval(spec, cfg.permissions.modify, cfg.permissions.overrides)
            if need and spec.check is not None:
                try:
                    spec.check(wrap.context, args)
                except ToolError as exc:
                    # Noto'g'ri chaqiruv: tasdiq kartasi chiqarilmaydi, on_invoke xatoni qaytaradi va hech narsa
                    # bajarmaydi (rejected to'plami — tekshiruvdan o'tmagan chaqiruv tasdiqsiz ishlamasligi uchun).
                    rejected[_key(args)] = str(exc)
                    return False
            return need

        return FunctionTool(name=spec.name, description=spec.description, params_json_schema=spec.params_schema,
                            on_invoke_tool=on_invoke, strict_json_schema=False, needs_approval=needs_approval)

    def _step_start(self, run_id: str, kind: str, spec: ToolSpec | None, args: dict[str, Any],
                    status: str = "running", title: str | None = None) -> str:
        seq = (self.os.db.one("SELECT COALESCE(MAX(seq), 0) + 1 AS n FROM run_steps WHERE run_id = ?",
                              [run_id]) or {"n": 1})["n"]
        step = {"id": new_id("s"), "run_id": run_id, "seq": seq, "kind": kind,
                "tool": spec.name if spec else None, "title": title or (spec.name if spec else kind),
                "permission": self.os.registry.permission_of(spec).value if spec else None,
                "status": status, "arguments": args, "started_at": now_ms()}
        self.os.db.insert("run_steps", step)
        self.events.emit(run_id, "step.started", {"run_id": run_id, "step": step})
        return step["id"]

    def _step_end(self, step_id: str, run_id: str, status: str, preview: str) -> None:
        self.os.db.update("run_steps", step_id, {"status": status, "result_preview": preview, "finished_at": now_ms()})
        self.events.emit(run_id, "step.finished", {"run_id": run_id, "step": self.os.db.get("run_steps", step_id)})

    async def _execute(self, run_id: str, prompt: str | None) -> None:
        run = self.os.db.get("runs", run_id)
        assert run is not None
        ctx = self._contexts.get(run_id) or self._make_context(run)
        self._contexts[run_id] = ctx
        try:
            agent, profile_name, model_name = self._build_agent(run, ctx)
            hooks = _UsageHooks(self, run_id, profile_name, model_name)
            self._set_status(run_id, "running", profile=profile_name)
            if prompt is not None:
                inp: Any = prompt
            else:
                state = await RunState.from_string(agent, run["state"], context_override=ctx)
                decisions = {a["call_id"]: a["status"] for a in self.os.db.all(
                    "SELECT json_extract(preview, '$.call_id') AS call_id, status FROM approvals "
                    "WHERE run_id = ? AND status IN ('approved', 'rejected')", [run_id])}
                for item in state.get_interruptions():
                    call_id = getattr(item.raw_item, "call_id", None)
                    if decisions.get(call_id) == "approved":
                        state.approve(item)
                    else:
                        state.reject(item)
                inp = state
            result = await Runner.run(agent, inp, context=ctx, hooks=hooks,
                                      max_turns=self.os.settings.agent.max_steps,
                                      run_config=RunConfig(call_model_input_filter=trim_old_outputs))
            if result.interruptions:
                self._await_approval(run_id, ctx, result)
                return
            self._finish(run_id, "done", output=str(result.final_output or ""))
        except asyncio.CancelledError:
            raise
        except MaxTurnsExceeded:
            self._finish(run_id, "failed", error=f"Qadamlar chegarasi ({self.os.settings.agent.max_steps}) oshdi")
        except Exception as exc:  # noqa: BLE001
            log.exception("run %s", run_id)
            self._finish(run_id, "failed", error=f"{type(exc).__name__}: {exc}")

    def _await_approval(self, run_id: str, ctx: ToolContext, result: Any) -> None:
        state = result.to_state()
        self.os.db.update("runs", run_id, {"state": state.to_string(), "sources": ctx.sources,
                                           "artifacts": ctx.artifacts})
        for item in result.interruptions:
            raw = item.raw_item
            name = getattr(raw, "name", None) or getattr(item, "tool_name", "?")
            args = json.loads(getattr(raw, "arguments", None) or "{}")
            try:
                spec = self.os.registry.get(name)
            except KeyError:
                spec = None
            preview: dict[str, Any] = {"call_id": getattr(raw, "call_id", None)}
            if spec and spec.preview:
                try:
                    preview.update(spec.preview(ctx, args))
                except Exception:  # noqa: BLE001
                    pass
            step_id = self._step_start(run_id, "approval", spec, args, status="awaiting",
                                       title=f"Tasdiq kutilmoqda: {name}")
            ap = {"id": new_id("ap"), "run_id": run_id, "step_id": step_id, "tool": name, "arguments": args,
                  "preview": preview, "status": "pending", "created_at": now()}
            self.os.db.insert("approvals", ap)
            self.events.emit(run_id, "approval.requested", ap)
        self._set_status(run_id, "awaiting_approval")

