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
from .telegram import TelegramGateway
from .tools import ToolRegistry, ToolSpec
from .workspace import Workspace

log = logging.getLogger("agentos")

BUILTIN_SKILLS = Path(__file__).resolve().parents[2] / "skills"


class AgentOS:
    def __init__(self, settings: Settings, *, db: Database | None = None, model_provider: ModelProvider | None = None,
                 telegram: TelegramGateway | None = None):
        self.settings = settings
        settings.home.mkdir(parents=True, exist_ok=True)
        settings.home.chmod(0o700)  # baza, sessiya va kesh — faqat egasi uchun
        self.db = db or Database(settings.db_path)
        self.workspace = Workspace(settings.workspace_path, self.db, settings.home,
                                   background_index=settings.workspace.background_index)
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
        self.runtime.recover()
        self.workspace.reindex_missing()  # eski bazalar: hujjatlar ichidan qidirish uchun indeks

    @classmethod
    def from_config(cls, path: str | Path | None = None, home: str | Path | None = None, **kw: Any) -> "AgentOS":
        return cls(load_settings(path, home), **kw)

    def _make_telegram(self) -> TelegramGateway:
        """Faqat haqiqiy Telegram: TDLib (asosiy) yoki Telethon (zaxira). Demo rejim yo'q.

        api_id/api_hash bo'lmasa ham ishga tushadi: ilovadagi kirish oynasi ularni so'raydi.
        """
        tg = self.settings.telegram
        if tg.adapter == "telethon":
            from .telegram.telethon_adapter import TelethonTelegram

            return TelethonTelegram(self.db, tg.api_id, tg.api_hash, self.settings.home / "telegram",
                                    sync_dialogs=tg.sync_dialogs, sync_messages=tg.sync_messages,
                                    auto_download_mb=tg.auto_download_mb)
        from .telegram.tdlib_adapter import TDLibTelegram

        return TDLibTelegram(self.db, tg.api_id, tg.api_hash, self.settings.home / "telegram",
                             sync_dialogs=tg.sync_dialogs, sync_messages=tg.sync_messages,
                             sync_history_chats=tg.sync_history_chats,
                             auto_download_mb=tg.auto_download_mb)

    async def fetch_attachment(self, message_id: str) -> dict[str, Any]:
        """Xabar ilovasini workspace'ning Inbox/ papkasiga yuklab oladi (bir marta)."""
        return await self.telegram.fetch_to_workspace(self.workspace, message_id)

    # ------------------------------------------------------------ hayot tsikli
    async def start(self) -> None:
        await self.telegram.start()
        await self.mcp.start()
        resumed = self.runtime.resume_orphans()
        if resumed:
            log.info("Davom ettirilgan run'lar: %s", resumed)
        # Bog'langan papkalarni fonda qayta skanerlash (ishga tushganda va har 10 daqiqada).
        self._rescan_task = asyncio.create_task(self._rescan_loop())

    async def _rescan_loop(self) -> None:
        while True:
            try:
                await asyncio.to_thread(self.workspace.linked.scan_all)
            except Exception:  # noqa: BLE001
                log.warning("Workspace papkalarini skanerlab bo'lmadi", exc_info=True)
            await asyncio.sleep(600)

    async def stop(self) -> None:
        if getattr(self, "_rescan_task", None):
            self._rescan_task.cancel()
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
