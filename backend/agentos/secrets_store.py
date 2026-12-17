"""Maxfiy qiymatlar ombori: API kalitlari, Telegram api_hash, TDLib bazasining shifrlash kaliti.

Qiymatlar OS'ning kalit saqlagichida turadi (macOS Keychain, Windows Credential Manager, Linux Secret Service —
`keyring` paketi orqali). Kalit saqlagich bo'lmagan tizimda (masalan, ekransiz Linux server) zaxira sifatida
`~/.agentos/secrets.json` (faqat egasi o'qiy oladi, 0600) ishlatiladi.

Tanlash: `AGENTOS_SECRETS=keyring|file|memory` (standart — keyring, ishlamasa file). Testlar `memory` dan foydalanadi.
"""

from __future__ import annotations

import json
import logging
import os
from pathlib import Path
from typing import Protocol

log = logging.getLogger("agentos.secrets")


class SecretStore(Protocol):
    kind: str

    def get(self, name: str) -> str | None: ...
    def set(self, name: str, value: str) -> None: ...
    def delete(self, name: str) -> None: ...


class MemoryStore:
    kind = "memory"

    def __init__(self) -> None:
        self._d: dict[str, str] = {}

    def get(self, name: str) -> str | None:
        return self._d.get(name)

    def set(self, name: str, value: str) -> None:
        self._d[name] = value

    def delete(self, name: str) -> None:
        self._d.pop(name, None)


class FileStore:
    """Zaxira: 0600 huquqli JSON fayl (kalit saqlagich yo'q tizimlar uchun)."""

    kind = "file"

    def __init__(self, path: Path):
        self.path = path

    def _read(self) -> dict[str, str]:
        if not self.path.exists():
            return {}
        return json.loads(self.path.read_text() or "{}")

    def _write(self, data: dict[str, str]) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w") as f:
            json.dump(data, f)
        os.replace(tmp, self.path)

    def get(self, name: str) -> str | None:
        return self._read().get(name)

    def set(self, name: str, value: str) -> None:
        self._write({**self._read(), name: value})

    def delete(self, name: str) -> None:
        data = self._read()
        if data.pop(name, None) is not None:
            self._write(data)


class KeyringStore:
    kind = "keyring"

    def __init__(self, service: str):
        import keyring

        self._k = keyring
        self.service = service

    def get(self, name: str) -> str | None:
        return self._k.get_password(self.service, name)

    def set(self, name: str, value: str) -> None:
        self._k.set_password(self.service, name, value)
        if self.get(name) != value:  # ba'zi backend'lar jim xato qiladi
            raise RuntimeError("kalit saqlagichga yozib bo'lmadi")

    def delete(self, name: str) -> None:
        try:
            self._k.delete_password(self.service, name)
        except self._k.errors.PasswordDeleteError:
            pass


def _keyring_usable() -> bool:
    try:
        import keyring
        from keyring.backends import fail
    except ImportError:
        return False
    backend = keyring.get_keyring()
    if isinstance(backend, fail.Keyring):
        return False
    return backend.priority > 0


_cache: dict[str, SecretStore] = {}


def open_store(home: Path) -> SecretStore:
    """`home` (masalan, ~/.agentos) uchun ombor. Har bir home o'z nomlar fazosiga ega."""
    key = str(Path(home).expanduser().resolve())
    if key in _cache:
        return _cache[key]
    mode = os.environ.get("AGENTOS_SECRETS", "keyring")
    store: SecretStore
    if mode == "memory":
        store = MemoryStore()
    elif mode == "keyring" and _keyring_usable():
        store = KeyringStore(f"agentos:{key}")
    else:
        if mode == "keyring":
            log.warning("OS kalit saqlagichi topilmadi — maxfiy qiymatlar %s/secrets.json (0600) da saqlanadi", key)
        store = FileStore(Path(key) / "secrets.json")
    _cache[key] = store
    return store


def resolve(value: str, home: Path) -> str:
    """`secret:NOM` ko'rinishidagi qiymatni ombordan oladi; boshqa qiymat o'zgarishsiz qaytadi."""
    if isinstance(value, str) and value.startswith("secret:"):
        name = value.removeprefix("secret:")
        got = open_store(home).get(name)
        if got is None:
            raise LookupError(f"Maxfiy qiymat topilmadi: {name}. `agentos secret set {name}` bilan saqlang")
        return got
    return value
