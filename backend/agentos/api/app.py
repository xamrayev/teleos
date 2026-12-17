"""REST + SSE API (docs/09-api.md)."""

from __future__ import annotations

import asyncio
import hashlib
import hmac
import json
import mimetypes
import re
import secrets
import shutil
import tempfile
import time
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any, AsyncIterator, Literal

from fastapi import Depends, FastAPI, File, Form, Header, HTTPException, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, StreamingResponse
from pydantic import BaseModel, Field

from .. import __version__
from ..agent import RunError
from ..app import AgentOS
from ..llm import test_profile
from ..storage import new_id, now
from ..telegram import LoginError
from ..tools import ToolContext, ToolError
from ..workspace import FOLDERS, docs
from ..workspace.linked import LinkError
from ..workspace import opener


# ------------------------------------------------------------------ sxemalar
class RunCreate(BaseModel):
    prompt: str = Field(min_length=1)
    mode: Literal["ask", "work", "auto"] = "work"
    context: list[str] = Field(default_factory=list)
    profile: str | None = None


class Decision(BaseModel):
    note: str | None = None


class SendMessage(BaseModel):
    text: str = Field(min_length=1)
    topic_id: int | None = None  # forum guruhining mavzusi


class LoginStart(BaseModel):
    phone: str = Field(min_length=5)
    api_id: str | None = None
    api_hash: str | None = None


class LoginCode(BaseModel):
    code: str = Field(min_length=3)


class LoginPassword(BaseModel):
    password: str = Field(min_length=1)


class LoginEmail(BaseModel):
    email: str = Field(min_length=3)


class Register(BaseModel):
    first_name: str = Field(min_length=1)
    last_name: str = ""


class ChatPatch(BaseModel):
    indexed: bool | None = None
    muted: bool | None = None


class TaskCreate(BaseModel):
    title: str
    due: str | None = None
    urgency: int = 0
    kind: str | None = None
    source_chat: str | None = None


class TaskPatch(BaseModel):
    title: str | None = None
    due: str | None = None
    urgency: int | None = None
    status: Literal["open", "done"] | None = None


class RuleCreate(BaseModel):
    text: str
    title: str | None = None
    trigger: dict[str, Any] | None = None
    actions: list[str] | None = None


class RulePatch(BaseModel):
    title: str | None = None
    text: str | None = None
    enabled: bool | None = None
    trigger: dict[str, Any] | None = None
    actions: list[str] | None = None


class ToolCall(BaseModel):
    arguments: dict[str, Any] = Field(default_factory=dict)


class LinkFolder(BaseModel):
    path: str
    name: str | None = None
    writable: bool = False


class LinkPatch(BaseModel):
    name: str | None = None
    writable: bool | None = None
    enabled: bool | None = None


class SignRequest(BaseModel):
    path: str
    ttl: int = Field(600, ge=10, le=3600)


class FileMove(BaseModel):
    folder: str
    name: str | None = None


def create_app(aos: AgentOS, token: str | None) -> FastAPI:
    @asynccontextmanager
    async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
        await aos.start()
        try:
            yield
        finally:
            await aos.stop()

    app = FastAPI(title="Telegram Agent OS", version=__version__, lifespan=lifespan,
                  description="Agent, tool'lar, skill'lar, MCP va Telegram workspace API. Hujjat: docs/09-api.md")
    app.add_middleware(CORSMiddleware, allow_origin_regex=r"^(tauri://localhost|https?://(localhost|127\.0\.0\.1)(:\d+)?)$",
                       allow_methods=["*"], allow_headers=["*"])
    app.state.aos = aos

    # Imzolangan havolalar: brauzer yoki tizim ilovasi sarlavha bera olmaydigan joylar (`<img src>`, faylni ochish)
    # uchun. Asosiy token URL'ga hech qachon tushmaydi; imzo faqat bitta yo'lga va qisqa muddatga amal qiladi.
    sign_key = secrets.token_bytes(32)  # har ishga tushishda yangi — eski havolalar o'z-o'zidan bekor
    signable = re.compile(r"^/v1/(files/[^/]+/content|workspace/files/[^/]+/content|messages/[^/]+/(media|preview))$")

    def _sig(path: str, exp: int) -> str:
        return hmac.new(sign_key, f"{path}\n{exp}".encode(), hashlib.sha256).hexdigest()

    def auth(request: Request, authorization: str | None = Header(None)) -> None:
        if token is None:
            return
        supplied = (authorization or "").removeprefix("Bearer ").strip()
        if supplied and secrets.compare_digest(supplied, token):
            return
        q = request.query_params
        if request.method == "GET" and "sig" in q and signable.match(request.url.path):
            try:
                exp = int(q.get("exp", "0"))
            except ValueError:
                exp = 0
            if exp >= time.time() and hmac.compare_digest(q["sig"], _sig(request.url.path, exp)):
                return
            raise HTTPException(401, "Havola muddati o'tgan yoki imzo noto'g'ri")
        raise HTTPException(401, "Token noto'g'ri yoki yo'q")

    def nf(what: str) -> HTTPException:
        return HTTPException(404, f"{what} topilmadi")

    def ctx() -> ToolContext:
        return ToolContext(settings=aos.settings, db=aos.db, telegram=aos.telegram, workspace=aos.workspace,
                           skills=aos.skills, actor="user")

    D = [Depends(auth)]

    def sse(events: AsyncIterator[dict[str, Any]], request: Request) -> StreamingResponse:
        async def gen() -> AsyncIterator[bytes]:
            yield b": ok\n\n"
            async for ev in events:
                if await request.is_disconnected():
                    break
                payload = json.dumps(ev["data"], ensure_ascii=False, default=str)
                yield f"id: {ev['id']}\nevent: {ev['type']}\ndata: {payload}\n\n".encode()

        return StreamingResponse(gen(), media_type="text/event-stream",
                                 headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})

    @app.post("/v1/sign", dependencies=D)
    def sign(body: SignRequest) -> dict[str, Any]:
        """Bitta fayl/media yo'li uchun qisqa muddatli imzolangan havola (standart 10 daqiqa)."""
        path = body.path.split("?", 1)[0]
        if not signable.match(path):
            raise HTTPException(400, "Bu yo'lni imzolab bo'lmaydi")
        exp = int(time.time()) + body.ttl
        return {"url": f"{path}?exp={exp}&sig={_sig(path, exp)}", "expires": exp}

    @app.get("/health")
    def health() -> dict[str, Any]:
        return {"ok": True, "version": __version__, "telegram": aos.telegram.name}

    @app.get("/v1/events", dependencies=D)
    async def all_events(request: Request, last_event_id: str | None = Header(None)) -> StreamingResponse:
        """Umumiy oqim: run, qadam, tasdiq va Telegram (message.new, chat.updated, ...) hodisalari.
        Last-Event-ID berilsa — uzilishdan keyingi hodisalar qayta yuboriladi."""
        raw = last_event_id or request.query_params.get("after")
        return sse(aos.runtime.events.subscribe_all(int(raw) if raw else None), request)

    # --------------------------------------------------------- telegram: kirish
    async def _login(coro: Any) -> dict[str, Any]:
        try:
            return await coro
        except LoginError as exc:
            raise HTTPException(400, str(exc)) from exc

    @app.get("/v1/agent/info", dependencies=D)
    def agent_info() -> dict[str, Any]:
        """Interfeys uchun: qaysi model ishlaydi (kalit va manzil berilmaydi)."""
        try:
            name, prof = aos.settings.llm.profile_for(None)
            model: str | None = prof.model
        except LookupError:
            name, model = None, None
        tools = aos.registry.list()
        return {"profile": name, "model": model, "language": aos.settings.agent.language,
                "tools": len(tools), "skills": len(aos.skills.list()) if hasattr(aos.skills, "list") else None}

    @app.get("/v1/telegram/status", dependencies=D)
    async def tg_status() -> dict[str, Any]:
        return await aos.telegram.status()

    @app.post("/v1/telegram/login/start", dependencies=D)
    async def tg_login_start(body: LoginStart) -> dict[str, Any]:
        return await _login(aos.telegram.login_start(body.phone, body.api_id, body.api_hash))

    @app.post("/v1/telegram/login/code", dependencies=D)
    async def tg_login_code(body: LoginCode) -> dict[str, Any]:
        return await _login(aos.telegram.login_code(body.code))

    @app.post("/v1/telegram/login/password", dependencies=D)
    async def tg_login_password(body: LoginPassword) -> dict[str, Any]:
        return await _login(aos.telegram.login_password(body.password))

    @app.post("/v1/telegram/login/email", dependencies=D)
    async def tg_login_email(body: LoginEmail) -> dict[str, Any]:
        return await _login(aos.telegram.login_email(body.email))

    @app.post("/v1/telegram/login/email-code", dependencies=D)
    async def tg_login_email_code(body: LoginCode) -> dict[str, Any]:
        return await _login(aos.telegram.login_email_code(body.code))

    @app.post("/v1/telegram/login/email-reset", dependencies=D)
    async def tg_login_email_reset() -> dict[str, Any]:
        return await _login(aos.telegram.login_email_reset())

    @app.post("/v1/telegram/register", dependencies=D)
    async def tg_register(body: Register) -> dict[str, Any]:
        return await _login(aos.telegram.register(body.first_name, body.last_name))

    @app.post("/v1/telegram/logout", dependencies=D)
    async def tg_logout() -> dict[str, Any]:
        return await _login(aos.telegram.logout())

    # ---------------------------------------------------------------- runlar
    @app.post("/v1/runs", dependencies=D, status_code=201)
    async def create_run(body: RunCreate) -> dict[str, Any]:
        try:
            return await aos.runtime.create_run(body.prompt, body.mode, body.context, body.profile)
        except RunError as exc:
            raise HTTPException(400, str(exc)) from exc

    @app.get("/v1/runs", dependencies=D)
    def list_runs(status: str | None = None, limit: int = 50) -> list[dict[str, Any]]:
        return aos.runtime.list_runs(status, limit)

    @app.get("/v1/runs/{run_id}", dependencies=D)
    def get_run(run_id: str) -> dict[str, Any]:
        try:
            return aos.runtime.get_run(run_id)
        except KeyError:
            raise nf("Run") from None

    @app.get("/v1/runs/{run_id}/events", dependencies=D)
    async def run_events(run_id: str, request: Request, last_event_id: str | None = Header(None)) -> StreamingResponse:
        if aos.db.get("runs", run_id) is None:
            raise nf("Run")
        after = int(last_event_id or request.query_params.get("after", 0) or 0)
        return sse(aos.runtime.events.subscribe(run_id, after), request)

    for action in ("pause", "resume"):
        def make(action: str = action):
            async def handler(run_id: str) -> dict[str, Any]:
                try:
                    return getattr(aos.runtime, action)(run_id)
                except KeyError:
                    raise nf("Run") from None
                except RunError as exc:
                    raise HTTPException(409, str(exc)) from exc
            return handler
        app.post(f"/v1/runs/{{run_id}}/{action}", dependencies=D)(make())

    @app.post("/v1/runs/{run_id}/cancel", dependencies=D)
    async def cancel_run(run_id: str) -> dict[str, Any]:
        try:
            return await aos.runtime.cancel(run_id)
        except KeyError:
            raise nf("Run") from None

    # -------------------------------------------------------------- tasdiqlar
    @app.get("/v1/approvals", dependencies=D)
    def list_approvals(status: str = "pending") -> list[dict[str, Any]]:
        return aos.db.all("SELECT * FROM approvals WHERE status = ? ORDER BY created_at", [status])

    async def _decide(approval_id: str, approve: bool, body: Decision | None) -> dict[str, Any]:
        try:
            return await aos.decide_approval(approval_id, approve, body.note if body else None)
        except KeyError:
            raise nf("Tasdiq") from None
        except RunError as exc:
            raise HTTPException(409, str(exc)) from exc

    @app.post("/v1/approvals/{approval_id}/approve", dependencies=D)
    async def approve(approval_id: str, body: Decision | None = None) -> dict[str, Any]:
        return await _decide(approval_id, True, body)

    @app.post("/v1/approvals/{approval_id}/reject", dependencies=D)
    async def reject(approval_id: str, body: Decision | None = None) -> dict[str, Any]:
        return await _decide(approval_id, False, body)

    # --------------------------------------------------------------- telegram
    @app.get("/v1/chats", dependencies=D)
    def list_chats() -> list[dict[str, Any]]:
        return aos.telegram.list_chats(include_secret=True)

    @app.get("/v1/chats/{chat_id}", dependencies=D)
    def get_chat(chat_id: str) -> dict[str, Any]:
        chat = aos.telegram.get_chat(chat_id)
        if chat is None:
            raise nf("Chat")
        return chat

    @app.get("/v1/chats/{chat_id}/topics", dependencies=D)
    def chat_topics(chat_id: str) -> list[dict[str, Any]]:
        """Forum guruhining mavzulari (oxirgi xabari va o'qilmaganlar soni bilan). Oddiy chatda — []."""
        if aos.telegram.get_chat(chat_id) is None:
            raise nf("Chat")
        return aos.telegram.list_topics(chat_id)

    @app.get("/v1/chats/{chat_id}/messages", dependencies=D)
    async def chat_messages(chat_id: str, limit: int = 50, before: str | None = None,
                            topic_id: int | None = None) -> list[dict[str, Any]]:
        if aos.telegram.get_chat(chat_id) is None:
            raise nf("Chat")
        return await aos.telegram.history(chat_id, limit, before, topic_id)

    def _writable_chat(chat_id: str) -> dict[str, Any]:
        chat = aos.telegram.get_chat(chat_id)
        if chat is None:
            raise nf("Chat")
        if chat["type"] == "channel":
            raise HTTPException(403, "Kanalga yozib bo'lmaydi")
        return chat

    @app.post("/v1/chats/{chat_id}/messages", dependencies=D, status_code=201)
    async def user_send(chat_id: str, body: SendMessage) -> dict[str, Any]:
        """Foydalanuvchining o'zi yozgan xabari (UI composer) — tasdiq kerak emas."""
        _writable_chat(chat_id)
        try:
            return await aos.telegram.send_message(chat_id, body.text, body.topic_id)
        except LoginError as exc:
            raise HTTPException(409, str(exc)) from exc

    @app.post("/v1/chats/{chat_id}/files", dependencies=D, status_code=201)
    async def user_send_file(chat_id: str, file: UploadFile = File(...), caption: str | None = Form(None),
                             topic_id: int | None = Form(None)) -> dict[str, Any]:
        """Foydalanuvchi yuborgan fayl: avval workspace'ga (Documents/), keyin chatga."""
        _writable_chat(chat_id)
        tmp = Path(tempfile.mkdtemp()) / Path(file.filename or "fayl").name
        with tmp.open("wb") as fh:
            shutil.copyfileobj(file.file, fh)
        row = aos.workspace.add(tmp, "Documents", sender="Siz", source_chat=chat_id, move=True)
        shutil.rmtree(tmp.parent, ignore_errors=True)
        try:
            msg = await aos.telegram.send_file(chat_id, Path(row["path"]), caption or None, topic_id)
        except LoginError as exc:
            raise HTTPException(409, str(exc)) from exc
        aos.db.audit("user", "send_file", row["name"], {"chat": chat_id})
        return msg

    @app.post("/v1/chats/{chat_id}/read", dependencies=D)
    async def mark_read(chat_id: str, topic_id: int | None = None) -> dict[str, Any]:
        chat = await aos.telegram.mark_read(chat_id, topic_id)
        if chat is None:
            raise nf("Chat")
        return chat

    @app.patch("/v1/chats/{chat_id}", dependencies=D)
    def patch_chat(chat_id: str, body: ChatPatch) -> dict[str, Any]:
        """Chatni indeksdan chiqarish (agent ko'rmaydi) yoki ovozsiz qilish."""
        if aos.telegram.get_chat(chat_id) is None:
            raise nf("Chat")
        aos.db.update("chats", chat_id, body.model_dump(exclude_none=True))
        aos.db.audit("user", "update_chat", chat_id, body.model_dump(exclude_none=True))
        chat = aos.telegram.get_chat(chat_id) or {}
        aos.telegram.emit("chat.updated", {"chat": chat})
        return chat

    async def _media(message_id: str, preview: bool) -> FileResponse:
        try:
            path = await aos.telegram.media_file(message_id, preview)
        except LoginError as exc:
            raise HTTPException(404, str(exc)) from exc
        mime = mimetypes.guess_type(path.name)[0]
        if preview and not mime:
            mime = "image/jpeg"  # TDLib keshidagi rasm fayllari ko'pincha kengaytmasiz
        return FileResponse(path, media_type=mime or "application/octet-stream",
                            headers={"Cache-Control": "private, max-age=86400"})

    @app.get("/v1/avatars/{key}", dependencies=D)
    async def avatar(key: str) -> FileResponse:
        """Chat (c<id>) yoki foydalanuvchi (u<id>) avatari — kichik rasm, faqat so'ralganda yuklanadi."""
        if not re.fullmatch(r"[cu]-?\d{1,20}", key):
            raise HTTPException(400, "Noto'g'ri kalit")
        try:
            path = await aos.telegram.avatar(key)
        except LoginError as exc:
            raise HTTPException(404, str(exc)) from exc
        return FileResponse(path, media_type=mimetypes.guess_type(path.name)[0] or "image/jpeg",
                            headers={"Cache-Control": "private, max-age=86400"})

    @app.get("/v1/messages/{message_id}/preview", dependencies=D)
    async def message_preview(message_id: str) -> FileResponse:
        """Xabardagi rasm/video/stikerning ko'rinish rasmi (interfeys uchun, workspace'ga qo'shilmaydi)."""
        return await _media(message_id, True)

    @app.get("/v1/messages/{message_id}/media", dependencies=D)
    async def message_media(message_id: str) -> FileResponse:
        """Xabardagi to'liq media fayli (masalan, to'liq o'lchamdagi rasm)."""
        return await _media(message_id, False)

    @app.post("/v1/messages/{message_id}/download", dependencies=D)
    async def download_attachment(message_id: str) -> dict[str, Any]:
        """Xabar ilovasini workspace'ning Inbox/ papkasiga oladi va fayl qatorini qaytaradi."""
        try:
            return await aos.fetch_attachment(message_id)
        except KeyError:
            raise nf("Xabar") from None
        except LoginError as exc:
            raise HTTPException(400, str(exc)) from exc

    # ------------------------------------------- bog'langan papkalar (Workspace)
    linked = aos.workspace.linked

    def _lf(fn: Any) -> Any:
        try:
            return fn()
        except KeyError as exc:
            raise HTTPException(404, str(exc).strip("'\"")) from None
        except LinkError as exc:
            raise HTTPException(400, str(exc)) from None

    @app.get("/v1/workspace/folders", dependencies=D)
    def linked_list() -> list[dict[str, Any]]:
        """Kompyuterdan bog'langan papkalar."""
        return linked.list()

    @app.post("/v1/workspace/folders", dependencies=D)
    async def linked_add(body: LinkFolder) -> dict[str, Any]:
        """Papkani bog'laydi va skanerlaydi. Fayllar joyida qoladi; standart holatda faqat o'qish."""
        row = await asyncio.to_thread(lambda: _lf(lambda: linked.link(body.path, body.name, body.writable)))
        aos.db.audit("user", "link_folder", row["path"], {"writable": body.writable})
        return row

    @app.patch("/v1/workspace/folders/{folder_id}", dependencies=D)
    def linked_patch(folder_id: str, body: LinkPatch) -> dict[str, Any]:
        row = _lf(lambda: linked.update(folder_id, name=body.name, writable=body.writable, enabled=body.enabled))
        aos.db.audit("user", "update_linked_folder", row["path"], body.model_dump(exclude_none=True))
        return row

    @app.delete("/v1/workspace/folders/{folder_id}", dependencies=D)
    def linked_delete(folder_id: str) -> dict[str, Any]:
        """Bog'lanishni uzadi. Diskdagi fayllarga tegilmaydi."""
        row = _lf(lambda: linked.get(folder_id))
        linked.unlink(row["id"])
        aos.db.audit("user", "unlink_folder", row["path"])
        return {"ok": True}

    @app.post("/v1/workspace/folders/{folder_id}/rescan", dependencies=D)
    async def linked_rescan(folder_id: str) -> dict[str, Any]:
        return await asyncio.to_thread(lambda: _lf(lambda: linked.scan(folder_id)))

    @app.get("/v1/workspace/files/{file_id}/text", dependencies=D)
    def linked_text(file_id: str, max_chars: int = 20000) -> dict[str, Any]:
        row, path = _lf(lambda: linked.file(file_id))
        return {"id": row["id"], "name": row["name"], "text": aos.workspace.read_path(path, max_chars=max_chars)}

    @app.get("/v1/workspace/files/{file_id}/content", dependencies=D)
    def linked_content(file_id: str) -> FileResponse:
        row, path = _lf(lambda: linked.file(file_id))
        from ..workspace.linked import guess_mime
        return FileResponse(str(path), filename=row["name"], media_type=guess_mime(path))

    def _open(path: Path, name: str, reveal: bool) -> dict[str, Any]:
        try:
            opener.open_local(path, reveal)
        except FileNotFoundError as exc:
            raise HTTPException(404, str(exc)) from None
        except OSError as exc:
            raise HTTPException(500, f"Faylni ochib bo'lmadi: {exc}") from None
        return {"opened": name, "reveal": reveal}

    @app.post("/v1/workspace/files/{file_id}/open", dependencies=D)
    def linked_open(file_id: str, reveal: bool = False) -> dict[str, Any]:
        """Bog'langan papkadagi faylni joyida, tizim ilovasida ochadi (nusxa olinmaydi)."""
        row, path = _lf(lambda: linked.file(file_id))
        return _open(path, row["name"], reveal)

    @app.get("/v1/workspace/search", dependencies=D)
    def linked_search(q: str | None = None, folder: str | None = None, ext: str | None = None,
                      limit: int = 50) -> list[dict[str, Any]]:
        return _lf(lambda: linked.search(q, folder, ext, limit))

    # -------------------------------------------------------------- workspace
    @app.get("/v1/files", dependencies=D)
    def list_files(folder: str | None = None, q: str | None = None, tag: str | None = None) -> list[dict[str, Any]]:
        return aos.workspace.list(folder, q, tag)

    @app.get("/v1/files/search", dependencies=D)
    def search_files(q: str, folder: str | None = None, limit: int = 30) -> list[dict[str, Any]]:
        """Fayl nomi va hujjat ichidagi matn bo'yicha qidiruv (snippet bilan)."""
        return aos.workspace.search(q, folder, min(max(limit, 1), 100))

    @app.get("/v1/files/compare", dependencies=D)
    def compare_files(old: str, new: str) -> dict[str, Any]:
        _file(old), _file(new)
        return docs.compare(aos.workspace, old, new)

    @app.get("/v1/files/sort-plan", dependencies=D)
    def sort_plan(folder: str = "Inbox") -> list[dict[str, Any]]:
        if folder not in FOLDERS:
            raise HTTPException(400, f"Papka: {', '.join(FOLDERS)}")
        return docs.sort_plan(aos.workspace, folder)

    @app.get("/v1/folders", dependencies=D)
    def folders() -> list[dict[str, Any]]:
        counts = {r["folder"]: r["n"] for r in aos.db.all("SELECT folder, COUNT(*) AS n FROM files GROUP BY folder")}
        return [{"name": f, "count": counts.get(f, 0)} for f in FOLDERS]

    def _file(file_id: str) -> dict[str, Any]:
        try:
            return aos.workspace.get(file_id)
        except KeyError:
            raise nf("Fayl") from None

    @app.get("/v1/files/{file_id}", dependencies=D)
    def get_file(file_id: str) -> dict[str, Any]:
        return _file(file_id)

    @app.get("/v1/files/{file_id}/content", dependencies=D)
    def file_content(file_id: str) -> FileResponse:
        row = _file(file_id)
        return FileResponse(row["path"], filename=row["name"], media_type=row["mime"] or "application/octet-stream")

    @app.post("/v1/files/{file_id}/open", dependencies=D)
    def file_open(file_id: str, reveal: bool = False) -> dict[str, Any]:
        """Workspace faylini o'z papkasidan tizim ilovasida ochadi (brauzer orqali qayta yuklanmaydi)."""
        row = _file(file_id)
        return _open(Path(row["path"]), row["name"], reveal)

    @app.get("/v1/files/{file_id}/text", dependencies=D)
    def file_text(file_id: str) -> dict[str, Any]:
        _file(file_id)
        return {"file_id": file_id, "text": aos.workspace.read_text(file_id)}

    @app.get("/v1/files/{file_id}/versions", dependencies=D)
    def file_versions(file_id: str) -> list[dict[str, Any]]:
        _file(file_id)
        return aos.workspace.versions(file_id)

    @app.get("/v1/files/{file_id}/related", dependencies=D)
    def related_versions(file_id: str) -> dict[str, Any]:
        """Shu hujjatning boshqa versiyalari bo'lishi mumkin bo'lgan fayllar (nom va matn o'xshashligi)."""
        _file(file_id)
        return docs.find_versions(aos.workspace, file_id)

    @app.post("/v1/files", dependencies=D, status_code=201)
    async def upload(file: UploadFile = File(...), folder: str = Form("Inbox")) -> dict[str, Any]:
        if folder not in FOLDERS:
            raise HTTPException(400, f"Papka: {', '.join(FOLDERS)}")
        tmp = Path(tempfile.mkdtemp()) / Path(file.filename or "fayl").name
        with tmp.open("wb") as fh:
            shutil.copyfileobj(file.file, fh)
        row = aos.workspace.add(tmp, folder, sender="Siz", move=True)
        aos.db.audit("user", "upload", row["name"])
        return row

    @app.post("/v1/files/{file_id}/move", dependencies=D)
    def move_file(file_id: str, body: FileMove) -> dict[str, Any]:
        _file(file_id)
        try:
            row = aos.workspace.move(file_id, body.folder, body.name)
        except ValueError as exc:
            raise HTTPException(400, str(exc)) from exc
        aos.db.audit("user", "move_file", row["name"], {"to": body.folder})
        return row

    # ------------------------------------------------------- vazifalar, qoidalar
    @app.get("/v1/tasks", dependencies=D)
    def list_tasks(status: str | None = None) -> list[dict[str, Any]]:
        if status:
            return aos.db.all("SELECT * FROM tasks WHERE status = ? ORDER BY urgency DESC, created_at", [status])
        return aos.db.all("SELECT * FROM tasks ORDER BY status DESC, urgency DESC, created_at")

    @app.post("/v1/tasks", dependencies=D, status_code=201)
    def create_task(body: TaskCreate) -> dict[str, Any]:
        row = {"id": new_id("t"), **body.model_dump(), "status": "open", "created_at": now()}
        aos.db.insert("tasks", row)
        return row

    @app.patch("/v1/tasks/{task_id}", dependencies=D)
    def patch_task(task_id: str, body: TaskPatch) -> dict[str, Any]:
        if aos.db.get("tasks", task_id) is None:
            raise nf("Vazifa")
        aos.db.update("tasks", task_id, body.model_dump(exclude_none=True))
        return aos.db.get("tasks", task_id) or {}

    @app.delete("/v1/tasks/{task_id}", dependencies=D, status_code=204)
    def delete_task(task_id: str) -> None:
        aos.db.delete("tasks", task_id)

    @app.get("/v1/rules", dependencies=D)
    def list_rules() -> list[dict[str, Any]]:
        return aos.db.all("SELECT * FROM rules ORDER BY created_at")

    @app.post("/v1/rules", dependencies=D, status_code=201)
    async def create_rule(body: RuleCreate) -> dict[str, Any]:
        """trigger/actions berilmasa — agent `auto` rejimida qoidani gapdan tuzadi (run qaytadi)."""
        if body.trigger and body.actions:
            row = {"id": new_id("r"), "title": body.title or body.text[:40], "text": body.text,
                   "trigger": body.trigger, "actions": body.actions, "enabled": 0, "created_at": now()}
            aos.db.insert("rules", row)
            return {"rule": aos.db.get("rules", row["id"])}
        run = await aos.runtime.create_run(body.text, mode="auto")
        return {"run": run}

    @app.patch("/v1/rules/{rule_id}", dependencies=D)
    def patch_rule(rule_id: str, body: RulePatch) -> dict[str, Any]:
        if aos.db.get("rules", rule_id) is None:
            raise nf("Qoida")
        aos.db.update("rules", rule_id, body.model_dump(exclude_none=True))
        aos.db.audit("user", "update_rule", rule_id, body.model_dump(exclude_none=True))
        return aos.db.get("rules", rule_id) or {}

    @app.delete("/v1/rules/{rule_id}", dependencies=D, status_code=204)
    def delete_rule(rule_id: str) -> None:
        aos.db.delete("rules", rule_id)

    # ------------------------------------------------------------------ tizim
    @app.get("/v1/tools", dependencies=D)
    def list_tools() -> list[dict[str, Any]]:
        return [{**s.describe(), "permission": aos.registry.permission_of(s).value,
                 "needs_approval": aos.registry.needs_approval(s, aos.settings.permissions.modify,
                                                               aos.settings.permissions.overrides)}
                for s in aos.registry.list()]

    @app.post("/v1/tools/{name}/call", dependencies=D)
    async def call_tool(name: str, body: ToolCall, wait_approval: bool = False) -> dict[str, Any]:
        try:
            spec = aos.registry.get(name)
        except KeyError:
            raise nf("Tool") from None
        if aos.registry.needs_approval(spec, aos.settings.permissions.modify, aos.settings.permissions.overrides):
            if not wait_approval:
                raise HTTPException(409, {"error": "approval_required",
                                          "message": "Bu tool tasdiq talab qiladi. ?wait_approval=true bilan chaqiring "
                                                     "va /v1/approvals orqali tasdiqlang."})
            if not await aos.request_approval(spec, body.arguments, source="api"):
                raise HTTPException(403, "Rad etildi yoki muddat o'tdi")
        try:
            result = await spec.invoke(ctx(), body.arguments)
        except ToolError as exc:
            raise HTTPException(400, str(exc)) from exc
        except TypeError as exc:
            raise HTTPException(422, str(exc)) from exc
        return {"result": result}

    @app.get("/v1/skills", dependencies=D)
    def list_skills() -> dict[str, Any]:
        return {"skills": [s.summary() for s in aos.skills.list()], "errors": aos.skills.errors}

    @app.get("/v1/skills/{name}", dependencies=D)
    def get_skill(name: str) -> dict[str, Any]:
        try:
            s = aos.skills.get(name)
        except KeyError:
            raise nf("Skill") from None
        return {**s.summary(), "instructions": s.body}

    @app.post("/v1/skills/reload", dependencies=D)
    def reload_skills() -> dict[str, Any]:
        aos.skills.reload()
        return {"count": len(aos.skills.skills), "errors": aos.skills.errors}

    @app.get("/v1/mcp/servers", dependencies=D)
    def mcp_servers() -> list[dict[str, Any]]:
        return aos.mcp.describe()

    @app.get("/v1/mcp/servers/{name}/tools", dependencies=D)
    def mcp_tools(name: str) -> list[dict[str, Any]]:
        if name not in aos.mcp.servers:
            raise nf("MCP server")
        return aos.mcp.servers[name].tools

    @app.post("/v1/mcp/servers/{name}/{action}", dependencies=D)
    async def mcp_toggle(name: str, action: Literal["enable", "disable", "reconnect"]) -> dict[str, Any]:
        if name not in aos.mcp.servers:
            raise nf("MCP server")
        fn = {"enable": aos.mcp.enable, "disable": aos.mcp.disable, "reconnect": aos.mcp.connect}[action]
        await fn(name)
        return next(s for s in aos.mcp.describe() if s["name"] == name)

    @app.get("/v1/providers", dependencies=D)
    def providers() -> dict[str, Any]:
        llm = aos.settings.llm
        return {"default": llm.default, "roles": llm.roles,
                "profiles": {n: {"base_url": p.base_url, "model": p.model, "supports_tools": p.supports_tools}
                             for n, p in llm.profiles.items()}}

    @app.post("/v1/providers/{name}/test", dependencies=D)
    async def provider_test(name: str) -> dict[str, Any]:
        if name not in aos.settings.llm.profiles:
            raise nf("Profil")
        return await test_profile(aos.settings.llm.profiles[name])

    @app.get("/v1/stats/overview", dependencies=D)
    async def stats() -> dict[str, Any]:
        return await aos.registry.call("stats_overview", ctx())

    @app.get("/v1/stats/usage", dependencies=D)
    def usage(days: int = 30) -> list[dict[str, Any]]:
        return aos.db.all("SELECT substr(ts, 1, 10) AS day, profile, model, SUM(prompt_tokens) AS prompt_tokens, "
                          "SUM(completion_tokens) AS completion_tokens, COUNT(*) AS calls FROM llm_usage "
                          "WHERE ts >= date('now', ?) GROUP BY day, profile, model ORDER BY day", [f"-{days} days"])

    @app.get("/v1/audit", dependencies=D)
    def audit(limit: int = 100) -> list[dict[str, Any]]:
        return aos.db.all("SELECT * FROM audit_log ORDER BY id DESC LIMIT ?", [limit])

    return app
