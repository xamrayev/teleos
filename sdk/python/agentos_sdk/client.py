"""Sinxron va asinxron mijozlar. Metodlar REST API bilan bir xil (docs/09-api.md)."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any, AsyncIterator, Iterator

import httpx

from .errors import raise_for
from .types import Event, parse_sse

DEFAULT_URL = "http://127.0.0.1:8710"
TERMINAL = {"done", "failed", "cancelled", "rejected"}


def _default_token() -> str | None:
    tok = os.environ.get("AGENTOS_TOKEN")
    if tok:
        return tok
    p = Path(os.environ.get("AGENTOS_HOME", "~/.agentos")).expanduser() / "token"
    return p.read_text().strip() if p.exists() else None


def _clean(d: dict[str, Any]) -> dict[str, Any]:
    return {k: v for k, v in d.items() if v is not None}


def _detail(r: httpx.Response) -> Any:
    try:
        body = r.json()
    except ValueError:
        return r.text
    return body.get("detail", body) if isinstance(body, dict) else body


# ============================================================== sinxron
class _Section:
    def __init__(self, c: "AgentOS"):
        self._c = c


class Runs(_Section):
    def create(self, prompt: str, mode: str = "work", context: list[str] | None = None,
               profile: str | None = None) -> dict[str, Any]:
        return self._c._req("POST", "/v1/runs", json=_clean({"prompt": prompt, "mode": mode,
                                                              "context": context or [], "profile": profile}))

    def get(self, run_id: str) -> dict[str, Any]:
        return self._c._req("GET", f"/v1/runs/{run_id}")

    def list(self, status: str | None = None, limit: int = 50) -> list[dict[str, Any]]:
        return self._c._req("GET", "/v1/runs", params=_clean({"status": status, "limit": limit}))

    def stream(self, run_id: str, after: int = 0) -> Iterator[Event]:
        headers = {"Last-Event-ID": str(after)} if after else {}
        with self._c._http.stream("GET", f"/v1/runs/{run_id}/events", headers=headers, timeout=None) as r:
            if r.status_code >= 400:
                r.read()
                raise_for(r.status_code, _detail(r))
            yield from parse_sse(r.iter_lines())

    def wait(self, run_id: str, on_approval=None) -> dict[str, Any]:
        """Run tugaguncha kutadi. on_approval(event) -> bool berilsa, tasdiqlarni shu funksiya hal qiladi."""
        while True:
            for ev in self.stream(run_id):
                if ev.type == "approval.requested" and on_approval is not None:
                    (self._c.approvals.approve if on_approval(ev) else self._c.approvals.reject)(ev.data["id"])
            run = self.get(run_id)
            if run["status"] in TERMINAL or (run["status"] == "awaiting_approval" and on_approval is None):
                return run

    def run(self, prompt: str, mode: str = "ask", context: list[str] | None = None, on_approval=None) -> dict[str, Any]:
        return self.wait(self.create(prompt, mode, context)["id"], on_approval)

    def pause(self, run_id: str) -> dict[str, Any]:
        return self._c._req("POST", f"/v1/runs/{run_id}/pause")

    def resume(self, run_id: str) -> dict[str, Any]:
        return self._c._req("POST", f"/v1/runs/{run_id}/resume")

    def cancel(self, run_id: str) -> dict[str, Any]:
        return self._c._req("POST", f"/v1/runs/{run_id}/cancel")


class Approvals(_Section):
    def list(self, status: str = "pending") -> list[dict[str, Any]]:
        return self._c._req("GET", "/v1/approvals", params={"status": status})

    def approve(self, approval_id: str, note: str | None = None) -> dict[str, Any]:
        return self._c._req("POST", f"/v1/approvals/{approval_id}/approve", json=_clean({"note": note}))

    def reject(self, approval_id: str, note: str | None = None) -> dict[str, Any]:
        return self._c._req("POST", f"/v1/approvals/{approval_id}/reject", json=_clean({"note": note}))


class Chats(_Section):
    def list(self) -> list[dict[str, Any]]:
        return self._c._req("GET", "/v1/chats")

    def get(self, chat_id: str) -> dict[str, Any]:
        return self._c._req("GET", f"/v1/chats/{chat_id}")

    def messages(self, chat_id: str, limit: int = 50, before: str | None = None) -> list[dict[str, Any]]:
        return self._c._req("GET", f"/v1/chats/{chat_id}/messages", params=_clean({"limit": limit, "before": before}))

    def send(self, chat_id: str, text: str) -> dict[str, Any]:
        """Foydalanuvchi nomidan xabar (UI composer kabi)."""
        return self._c._req("POST", f"/v1/chats/{chat_id}/messages", json={"text": text})

    def send_file(self, chat_id: str, path: str, caption: str | None = None) -> dict[str, Any]:
        from pathlib import Path

        p = Path(path)
        return self._c._req("POST", f"/v1/chats/{chat_id}/files", files={"file": (p.name, p.read_bytes())},
                            data=_clean({"caption": caption}))

    def read(self, chat_id: str) -> dict[str, Any]:
        """Chatni o'qilgan deb belgilash."""
        return self._c._req("POST", f"/v1/chats/{chat_id}/read")

    def update(self, chat_id: str, indexed: bool | None = None, muted: bool | None = None) -> dict[str, Any]:
        return self._c._req("PATCH", f"/v1/chats/{chat_id}", json=_clean({"indexed": indexed, "muted": muted}))

    def download(self, message_id: str) -> dict[str, Any]:
        """Xabar ilovasini workspace'ning Inbox/ papkasiga oladi."""
        return self._c._req("POST", f"/v1/messages/{message_id}/download")


class Telegram(_Section):
    def status(self) -> dict[str, Any]:
        return self._c._req("GET", "/v1/telegram/status")

    def login_start(self, phone: str, api_id: str | None = None, api_hash: str | None = None) -> dict[str, Any]:
        return self._c._req("POST", "/v1/telegram/login/start",
                            json=_clean({"phone": phone, "api_id": api_id, "api_hash": api_hash}))

    def login_code(self, code: str) -> dict[str, Any]:
        return self._c._req("POST", "/v1/telegram/login/code", json={"code": code})

    def login_password(self, password: str) -> dict[str, Any]:
        return self._c._req("POST", "/v1/telegram/login/password", json={"password": password})

    def login_email(self, email: str) -> dict[str, Any]:
        return self._c._req("POST", "/v1/telegram/login/email", json={"email": email})

    def login_email_code(self, code: str) -> dict[str, Any]:
        return self._c._req("POST", "/v1/telegram/login/email-code", json={"code": code})

    def login_email_reset(self) -> dict[str, Any]:
        return self._c._req("POST", "/v1/telegram/login/email-reset")

    def register(self, first_name: str, last_name: str = "") -> dict[str, Any]:
        return self._c._req("POST", "/v1/telegram/register", json={"first_name": first_name, "last_name": last_name})

    def logout(self) -> dict[str, Any]:
        return self._c._req("POST", "/v1/telegram/logout")


class Files(_Section):
    def list(self, folder: str | None = None, q: str | None = None, tag: str | None = None) -> list[dict[str, Any]]:
        return self._c._req("GET", "/v1/files", params=_clean({"folder": folder, "q": q, "tag": tag}))

    def folders(self) -> list[dict[str, Any]]:
        return self._c._req("GET", "/v1/folders")

    def search(self, q: str, folder: str | None = None) -> list[dict[str, Any]]:
        """Fayl nomi va hujjat ichidagi matn bo'yicha qidiruv (snippet bilan)."""
        return self._c._req("GET", "/v1/files/search", params=_clean({"q": q, "folder": folder}))

    def related(self, file_id: str) -> dict[str, Any]:
        """Shu hujjatning boshqa versiyalari bo'lishi mumkin bo'lgan fayllar."""
        return self._c._req("GET", f"/v1/files/{file_id}/related")

    def compare(self, old_id: str, new_id: str) -> dict[str, Any]:
        return self._c._req("GET", "/v1/files/compare", params={"old": old_id, "new": new_id})

    def sort_plan(self, folder: str = "Inbox") -> list[dict[str, Any]]:
        return self._c._req("GET", "/v1/files/sort-plan", params={"folder": folder})

    def get(self, file_id: str) -> dict[str, Any]:
        return self._c._req("GET", f"/v1/files/{file_id}")

    def text(self, file_id: str) -> str:
        return self._c._req("GET", f"/v1/files/{file_id}/text")["text"]

    def versions(self, file_id: str) -> list[dict[str, Any]]:
        return self._c._req("GET", f"/v1/files/{file_id}/versions")

    def download(self, file_id: str, dest: str | Path) -> Path:
        r = self._c._http.get(f"/v1/files/{file_id}/content")
        raise_for(r.status_code, _detail(r) if r.status_code >= 400 else None)
        p = Path(dest)
        if p.is_dir():
            p = p / self.get(file_id)["name"]
        p.write_bytes(r.content)
        return p

    def upload(self, path: str | Path, folder: str = "Inbox") -> dict[str, Any]:
        p = Path(path)
        with p.open("rb") as fh:
            return self._c._req("POST", "/v1/files", files={"file": (p.name, fh)}, data={"folder": folder})

    def move(self, file_id: str, folder: str, name: str | None = None) -> dict[str, Any]:
        return self._c._req("POST", f"/v1/files/{file_id}/move", json=_clean({"folder": folder, "name": name}))


class Tasks(_Section):
    def list(self, status: str | None = None) -> list[dict[str, Any]]:
        return self._c._req("GET", "/v1/tasks", params=_clean({"status": status}))

    def create(self, title: str, due: str | None = None, urgency: int = 0, **kw: Any) -> dict[str, Any]:
        return self._c._req("POST", "/v1/tasks", json=_clean({"title": title, "due": due, "urgency": urgency, **kw}))

    def update(self, task_id: str, **fields: Any) -> dict[str, Any]:
        return self._c._req("PATCH", f"/v1/tasks/{task_id}", json=_clean(fields))

    def delete(self, task_id: str) -> None:
        self._c._req("DELETE", f"/v1/tasks/{task_id}")


class Rules(_Section):
    def list(self) -> list[dict[str, Any]]:
        return self._c._req("GET", "/v1/rules")

    def create(self, text: str, trigger: dict[str, Any] | None = None, actions: list[str] | None = None,
               title: str | None = None) -> dict[str, Any]:
        """trigger/actions berilmasa, agent qoidani gapdan tuzadi ({"run": ...} qaytadi)."""
        return self._c._req("POST", "/v1/rules", json=_clean({"text": text, "trigger": trigger, "actions": actions,
                                                                "title": title}))

    def update(self, rule_id: str, **fields: Any) -> dict[str, Any]:
        return self._c._req("PATCH", f"/v1/rules/{rule_id}", json=_clean(fields))

    def toggle(self, rule_id: str, enabled: bool) -> dict[str, Any]:
        return self.update(rule_id, enabled=enabled)

    def delete(self, rule_id: str) -> None:
        self._c._req("DELETE", f"/v1/rules/{rule_id}")


class Skills(_Section):
    def list(self) -> list[dict[str, Any]]:
        return self._c._req("GET", "/v1/skills")["skills"]

    def get(self, name: str) -> dict[str, Any]:
        return self._c._req("GET", f"/v1/skills/{name}")

    def reload(self) -> dict[str, Any]:
        return self._c._req("POST", "/v1/skills/reload")


class Tools(_Section):
    def list(self) -> list[dict[str, Any]]:
        return self._c._req("GET", "/v1/tools")

    def call(self, name: str, arguments: dict[str, Any] | None = None, wait_approval: bool = False) -> Any:
        return self._c._req("POST", f"/v1/tools/{name}/call", json={"arguments": arguments or {}},
                            params={"wait_approval": "true"} if wait_approval else None,
                            timeout=None if wait_approval else self._c.timeout)["result"]


class MCP(_Section):
    def servers(self) -> list[dict[str, Any]]:
        return self._c._req("GET", "/v1/mcp/servers")

    def tools(self, name: str) -> list[dict[str, Any]]:
        return self._c._req("GET", f"/v1/mcp/servers/{name}/tools")

    def enable(self, name: str) -> dict[str, Any]:
        return self._c._req("POST", f"/v1/mcp/servers/{name}/enable")

    def disable(self, name: str) -> dict[str, Any]:
        return self._c._req("POST", f"/v1/mcp/servers/{name}/disable")


class Providers(_Section):
    def list(self) -> dict[str, Any]:
        return self._c._req("GET", "/v1/providers")

    def test(self, name: str) -> dict[str, Any]:
        return self._c._req("POST", f"/v1/providers/{name}/test", timeout=None)


class Stats(_Section):
    def overview(self) -> dict[str, Any]:
        return self._c._req("GET", "/v1/stats/overview")

    def usage(self, days: int = 30) -> list[dict[str, Any]]:
        return self._c._req("GET", "/v1/stats/usage", params={"days": days})

    def audit(self, limit: int = 100) -> list[dict[str, Any]]:
        return self._c._req("GET", "/v1/audit", params={"limit": limit})


class AgentOS:
    """Sinxron mijoz.

    >>> client = AgentOS()                      # token ~/.agentos/token dan olinadi
    >>> client.runs.run("Kimga va'da berganman?").get("output")
    """

    def __init__(self, base_url: str = DEFAULT_URL, token: str | None = None, timeout: float = 60.0,
                 http_client: httpx.Client | None = None):
        self.timeout = timeout
        tok = token or _default_token()
        self._http = http_client or httpx.Client(base_url=base_url, timeout=timeout)
        if tok:
            self._http.headers["Authorization"] = f"Bearer {tok}"
        self.runs, self.approvals, self.chats, self.files = Runs(self), Approvals(self), Chats(self), Files(self)
        self.tasks, self.rules, self.skills, self.tools = Tasks(self), Rules(self), Skills(self), Tools(self)
        self.mcp, self.providers, self.stats = MCP(self), Providers(self), Stats(self)
        self.telegram = Telegram(self)

    def _req(self, method: str, path: str, **kw: Any) -> Any:
        r = self._http.request(method, path, **kw)
        raise_for(r.status_code, _detail(r) if r.status_code >= 400 else None)
        return None if r.status_code == 204 else r.json()

    def health(self) -> dict[str, Any]:
        return self._req("GET", "/health")

    def events(self, after: int = 0) -> Iterator[Event]:
        """Umumiy hodisalar oqimi (run, tasdiq, Telegram). Cheksiz: kerakli joyda `break` qiling."""
        headers = {"Last-Event-ID": str(after)} if after else {}
        with self._http.stream("GET", "/v1/events", headers=headers, timeout=None) as r:
            if r.status_code >= 400:
                r.read()
                raise_for(r.status_code, _detail(r))
            yield from parse_sse(r.iter_lines())

    def close(self) -> None:
        self._http.close()

    def __enter__(self) -> "AgentOS":
        return self

    def __exit__(self, *exc: Any) -> None:
        self.close()


# ============================================================ asinxron
class AsyncAgentOS:
    """Asinxron mijoz: `AgentOS` bilan bir xil bo'limlar, metodlar `await` bilan.

    Har bir bo'lim sinxron bo'lim ustidagi yupqa proksi: so'rovlar `httpx.AsyncClient` orqali ketadi.
    """

    def __init__(self, base_url: str = DEFAULT_URL, token: str | None = None, timeout: float = 60.0,
                 http_client: httpx.AsyncClient | None = None):
        self.timeout = timeout
        tok = token or _default_token()
        self._http = http_client or httpx.AsyncClient(base_url=base_url, timeout=timeout)
        if tok:
            self._http.headers["Authorization"] = f"Bearer {tok}"
        for name, cls in (("runs", Runs), ("approvals", Approvals), ("chats", Chats), ("files", Files),
                          ("tasks", Tasks), ("rules", Rules), ("skills", Skills), ("tools", Tools), ("mcp", MCP),
                          ("providers", Providers), ("stats", Stats), ("telegram", Telegram)):
            setattr(self, name, _AsyncSection(self, cls))

    async def _req(self, method: str, path: str, **kw: Any) -> Any:
        r = await self._http.request(method, path, **kw)
        raise_for(r.status_code, _detail(r) if r.status_code >= 400 else None)
        return None if r.status_code == 204 else r.json()

    async def stream(self, run_id: str, after: int = 0) -> AsyncIterator[Event]:
        async for ev in self._sse(f"/v1/runs/{run_id}/events", after):
            yield ev

    async def events(self, after: int = 0) -> AsyncIterator[Event]:
        """Umumiy hodisalar oqimi (run, tasdiq, Telegram)."""
        async for ev in self._sse("/v1/events", after):
            yield ev

    async def _sse(self, path: str, after: int) -> AsyncIterator[Event]:
        headers = {"Last-Event-ID": str(after)} if after else {}
        async with self._http.stream("GET", path, headers=headers, timeout=None) as r:
            if r.status_code >= 400:
                await r.aread()
                raise_for(r.status_code, _detail(r))
            buf: list[str] = []
            async for line in r.aiter_lines():
                buf.append(line)
                if line == "":
                    for ev in parse_sse(buf):
                        yield ev
                    buf = []

    async def health(self) -> dict[str, Any]:
        return await self._req("GET", "/health")

    async def aclose(self) -> None:
        await self._http.aclose()

    async def __aenter__(self) -> "AsyncAgentOS":
        return self

    async def __aexit__(self, *exc: Any) -> None:
        await self.aclose()


class _Recorder:
    """Sinxron bo'lim metodini ishga tushirib, u qiladigan `_req` chaqiruvini yozib oladi."""

    def __init__(self, timeout: float):
        self.timeout = timeout
        self.call: tuple[str, str, dict[str, Any]] | None = None

    def _req(self, method: str, path: str, **kw: Any) -> Any:
        self.call = (method, path, kw)
        return _Placeholder()


class _Placeholder(dict):
    def __getitem__(self, key: Any) -> Any:
        return _Placeholder()


class _AsyncSection:
    def __init__(self, client: AsyncAgentOS, cls: type[_Section]):
        self._client, self._cls = client, cls

    def __getattr__(self, name: str) -> Any:
        if self._cls is Runs and name == "stream":
            return self._client.stream
        if name in ("wait", "run", "download", "upload"):
            raise AttributeError(f"{name}: asinxron mijozda stream() va oddiy metodlardan foydalaning")
        method = getattr(self._cls, name)

        async def call(*args: Any, **kw: Any) -> Any:
            rec = _Recorder(self._client.timeout)
            method(self._cls(rec), *args, **kw)  # type: ignore[arg-type]
            assert rec.call is not None
            m, path, req_kw = rec.call
            result = await self._client._req(m, path, **req_kw)
            if self._cls is Skills and name == "list":
                return result["skills"]
            if self._cls is Tools and name == "call":
                return result["result"]
            if self._cls is Files and name == "text":
                return result["text"]
            return result

        return call
