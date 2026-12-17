"""TDLib JSON interfeysi uchun yupqa asinxron mijoz.

TDLib (https://github.com/tdlib/td, Boost) — Telegram'ning rasmiy mijoz kutubxonasi.
Python'ga `tdjson` paketi orqali ulanadi (https://github.com/AYMENJD/tdjson, MIT; Linux, Windows, macOS uchun
tayyor yig'ilgan). Kutubxona to'rtta funksiya beradi: td_create_client_id, td_send, td_receive, td_execute.

- `td_receive` jarayon uchun bitta va uni bir vaqtda faqat bitta oqim chaqira oladi, shuning uchun har bir
  kutubxona uchun bitta qabul qiluvchi oqim (`_Receiver`) bor; u javoblarni `@client_id` bo'yicha mijozlarga tarqatadi.
- So'rovga javob `@extra` orqali topiladi (`call`), qolganlari — yangilanishlar (`updates` navbati).
"""

from __future__ import annotations

import asyncio
import itertools
import json
import logging
import threading
from typing import Any, Protocol

log = logging.getLogger("agentos.tdlib")


class TdLib(Protocol):
    def td_create_client_id(self) -> int: ...
    def td_send(self, client_id: int, request: bytes) -> None: ...
    def td_receive(self, timeout: float) -> bytes | None: ...
    def td_execute(self, request: bytes) -> bytes | None: ...


class TdError(Exception):
    def __init__(self, code: int, message: str):
        super().__init__(f"{code}: {message}")
        self.code = code
        self.message = message


def load_tdjson(verbosity: int = 1) -> TdLib:
    try:
        import tdjson
    except ImportError as exc:  # pragma: no cover
        raise RuntimeError("TDLib topilmadi: pip install tdjson") from exc
    tdjson.td_execute(json.dumps({"@type": "setLogVerbosityLevel", "new_verbosity_level": verbosity}).encode())
    return tdjson  # type: ignore[return-value]


class _Receiver(threading.Thread):
    def __init__(self, lib: TdLib):
        super().__init__(name="tdlib-receive", daemon=True)
        self.lib = lib
        self.clients: dict[int, TdClient] = {}
        self.lock = threading.Lock()

    def run(self) -> None:
        while True:
            try:
                raw = self.lib.td_receive(1.0)
            except Exception:  # pragma: no cover
                log.exception("td_receive")
                continue
            if not raw:
                continue
            ev = json.loads(raw)
            with self.lock:
                client = self.clients.get(ev.pop("@client_id", -1))
            if client is not None:
                client._deliver(ev)


_receivers: dict[int, _Receiver] = {}
_receivers_lock = threading.Lock()


def _receiver_for(lib: TdLib) -> _Receiver:
    with _receivers_lock:
        r = _receivers.get(id(lib))
        if r is None:
            r = _receivers[id(lib)] = _Receiver(lib)
            r.start()
        return r


class TdClient:
    """Bitta TDLib nusxasi. `updates` — yangilanishlar navbati (tartib saqlanadi)."""

    def __init__(self, lib: TdLib, loop: asyncio.AbstractEventLoop | None = None):
        self.lib = lib
        self.loop = loop or asyncio.get_running_loop()
        self.updates: asyncio.Queue[dict[str, Any]] = asyncio.Queue()
        self._pending: dict[str, asyncio.Future[dict[str, Any]]] = {}
        self._seq = itertools.count(1)
        self._receiver = _receiver_for(lib)
        self.id = lib.td_create_client_id()
        with self._receiver.lock:
            self._receiver.clients[self.id] = self
        self.closed = False

    # qabul qiluvchi oqimdan
    def _deliver(self, ev: dict[str, Any]) -> None:
        try:
            self.loop.call_soon_threadsafe(self._handle, ev)
        except RuntimeError:  # pragma: no cover - loop yopilgan
            pass

    def _handle(self, ev: dict[str, Any]) -> None:
        extra = ev.pop("@extra", None)
        fut = self._pending.pop(extra, None) if extra is not None else None
        if fut is not None:
            if not fut.done():
                if ev.get("@type") == "error":
                    fut.set_exception(TdError(int(ev.get("code", 0)), str(ev.get("message", ""))))
                else:
                    fut.set_result(ev)
            return
        self.updates.put_nowait(ev)

    def send(self, request: dict[str, Any]) -> None:
        self.lib.td_send(self.id, json.dumps(request, ensure_ascii=False).encode())

    async def call(self, request: dict[str, Any], timeout: float = 60.0) -> dict[str, Any]:
        extra = f"r{next(self._seq)}"
        fut: asyncio.Future[dict[str, Any]] = self.loop.create_future()
        self._pending[extra] = fut
        self.send({**request, "@extra": extra})
        try:
            return await asyncio.wait_for(fut, timeout)
        finally:
            self._pending.pop(extra, None)

    def detach(self) -> None:
        """Mijozni qabul qiluvchidan ajratadi (TDLib `authorizationStateClosed` dan keyin)."""
        self.closed = True
        with self._receiver.lock:
            self._receiver.clients.pop(self.id, None)
        for fut in self._pending.values():
            if not fut.done():
                fut.set_exception(TdError(500, "TDLib yopildi"))
        self._pending.clear()
