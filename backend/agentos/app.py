"""AgentOS — barcha qismlarni bog'laydigan konteyner."""

from __future__ import annotations

import asyncio
import logging
import secrets
from pathlib import Path
from typing import Any

from .agent import Runtime
from .agent.runtime import ModelProvider
from .config import Settings, load_settings
from .llm import ModelFactory
from .mcp import MCPHost
from .skills import SkillLibrary
from .storage import Database, new_id, now
from .telegram import MockTelegram, TelegramGateway
from .tools import ToolRegistry, ToolSpec
from .workspace import Workspace

log = logging.getLogger("agentos")

BUILTIN_SKILLS = Path(__file__).resolve().parents[2] / "skills"


class AgentOS:
    def __init__(self, settings: Settings, *, db: Database | None = None, model_provider: ModelProvider | None = None,
                 telegram: TelegramGateway | None = None, seed_demo: bool | None = None):
        self.settings = settings
        settings.home.mkdir(parents=True, exist_ok=True)
        self.db = db or Database(settings.db_path)
        self.workspace = Workspace(settings.workspace_path, self.db)
        self.telegram = telegram or self._make_telegram()
        skill_paths = [settings.home / "skills", settings.workspace_path / "Templates" / "skills",
                       *map(Path, settings.skills.paths), BUILTIN_SKILLS]
        self.skills = SkillLibrary(skill_paths)
        self.registry = ToolRegistry.with_builtins()
        self.mcp = MCPHost(settings, self.registry)
        self.models = ModelFactory(settings)
        self.runtime = Runtime(self, model_provider or self.models.model)
        self.telegram.on_event = lambda type_, data: self.runtime.events.emit("_tg", type_, data)
        if hasattr(self.telegram, "on_media"):
            self.telegram.on_media = self.fetch_attachment  # type: ignore[attr-defined]
        self._direct_approvals: dict[str, asyncio.Future[bool]] = {}
        if seed_demo if seed_demo is not None else isinstance(self.telegram, MockTelegram):
            self.seed_demo()
        self.runtime.recover()

    @classmethod
    def from_config(cls, path: str | Path | None = None, home: str | Path | None = None, **kw: Any) -> "AgentOS":
        return cls(load_settings(path, home), **kw)

    def _make_telegram(self) -> TelegramGateway:
        tg = self.settings.telegram
        if tg.adapter == "tdlib":
            from .telegram.tdlib_adapter import TDLibTelegram

            return TDLibTelegram(self.db, tg.api_id, tg.api_hash, self.settings.home / "telegram",
                                 sync_dialogs=tg.sync_dialogs, sync_messages=tg.sync_messages,
                                 auto_download_mb=tg.auto_download_mb)
        if tg.adapter == "telethon":
            from .telegram.telethon_adapter import TelethonTelegram

            # api_id/api_hash bo'lmasa ham ishga tushadi: ilovadagi kirish oynasi ularni so'raydi.
            return TelethonTelegram(self.db, tg.api_id, tg.api_hash, self.settings.home / "telegram",
                                    sync_dialogs=tg.sync_dialogs, sync_messages=tg.sync_messages,
                                    auto_download_mb=tg.auto_download_mb)
        return MockTelegram(self.db)

    async def fetch_attachment(self, message_id: str) -> dict[str, Any]:
        """Xabar ilovasini workspace'ning Inbox/ papkasiga yuklab oladi (bir marta)."""
        return await self.telegram.fetch_to_workspace(self.workspace, message_id)

    def seed_demo(self) -> None:
        from .telegram.mock import seed
        from .workspace.seed import seed_files

        ids = seed_files(self.workspace)
        seed(self.db, ids)
        if not self.db.one("SELECT 1 AS x FROM tasks LIMIT 1"):
            for t in [
                ("Yuklama hujjatini Rahimova D. ga yuborish", "Siz bergan va'da", "Juma", 1, "kafedra"),
                ("Sprint hisobotini tayyorlash", "Javobsiz savol", "2 kundan beri", 2, "lms"),
                ("Dekabr majlisiga ma'ruza tayyorlash", "Topshiriq", "20-dekabr", 1, "rektorat"),
                ("Sobirova M. qo'llanmasiga taqriz yozish", "Siz bergan va'da", "23-dekabr", 0, "sobirova"),
            ]:
                self.db.insert("tasks", {"id": new_id("t"), "title": t[0], "kind": t[1], "due": t[2], "urgency": t[3],
                                         "status": "open", "source_chat": t[4], "created_at": now()})

    # ------------------------------------------------------------ hayot tsikli
    async def start(self) -> None:
        await self.telegram.start()
        await self.mcp.start()

    async def stop(self) -> None:
        await self.runtime.shutdown()
        await self.mcp.stop()
        await self.telegram.stop()

    # -------------------------------------------- run'siz tasdiq (MCP, API)
    async def request_approval(self, spec: ToolSpec, arguments: dict[str, Any], *, source: str,
                               timeout: float = 300.0) -> bool:
        from .tools import ToolContext

        ctx = ToolContext(settings=self.settings, db=self.db, telegram=self.telegram, workspace=self.workspace,
                          skills=self.skills)
        preview: dict[str, Any] = {"source": source}
        if spec.preview:
            try:
                preview.update(spec.preview(ctx, arguments))
            except Exception:  # noqa: BLE001
                pass
        ap = {"id": new_id("ap"), "run_id": None, "step_id": None, "tool": spec.name, "arguments": arguments,
              "preview": preview, "status": "pending", "created_at": now()}
        self.db.insert("approvals", ap)
        fut: asyncio.Future[bool] = asyncio.get_running_loop().create_future()
        self._direct_approvals[ap["id"]] = fut
        self.runtime.events.emit("_direct", "approval.requested", ap)
        try:
            return await asyncio.wait_for(fut, timeout)
        except asyncio.TimeoutError:
            self.db.update("approvals", ap["id"], {"status": "expired", "decided_at": now()})
            return False
        finally:
            self._direct_approvals.pop(ap["id"], None)

    async def decide_approval(self, approval_id: str, approve: bool, note: str | None = None) -> dict[str, Any]:
        ap = self.db.get("approvals", approval_id)
        if ap is None:
            raise KeyError(approval_id)
        if ap["run_id"]:
            return await self.runtime.decide(approval_id, approve, note)
        from .agent import RunError

        if ap["status"] != "pending":
            raise RunError(f"Tasdiq allaqachon hal qilingan: {ap['status']}")
        decision = "approved" if approve else "rejected"
        self.db.update("approvals", approval_id, {"status": decision, "decided_at": now()})
        self.db.audit("user", f"approval.{decision}", ap["tool"], {"note": note})
        fut = self._direct_approvals.get(approval_id)
        if fut and not fut.done():
            fut.set_result(approve)
        self.runtime.events.emit("_direct", "approval.resolved", {"id": approval_id, "decision": decision})
        return self.db.get("approvals", approval_id) or {}


def ensure_token(home: Path) -> str:
    path = home / "token"
    if not path.exists():
        home.mkdir(parents=True, exist_ok=True)
        path.write_text(secrets.token_urlsafe(32))
        path.chmod(0o600)
    return path.read_text().strip()
