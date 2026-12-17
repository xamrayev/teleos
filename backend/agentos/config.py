"""Sozlamalar: ~/.agentos/agentos.yaml + muhit o'zgaruvchilari (docs/03-llm-ulash.md)."""

from __future__ import annotations

import os
import re
from pathlib import Path
from typing import Any, Literal

import yaml
from pydantic import BaseModel, Field

HOME = Path(os.environ.get("AGENTOS_HOME", "~/.agentos")).expanduser()

_ENV_RE = re.compile(r"\$\{([A-Za-z_][A-Za-z0-9_]*)(?::-([^}]*))?\}")


def expand_env(value: Any) -> Any:
    """`${VAR}` va `${VAR:-standart}` qiymatlarini muhitdan to'ldiradi."""
    if isinstance(value, str):
        return _ENV_RE.sub(lambda m: os.environ.get(m.group(1), m.group(2) or ""), value)
    if isinstance(value, dict):
        return {k: expand_env(v) for k, v in value.items()}
    if isinstance(value, list):
        return [expand_env(v) for v in value]
    return value


class LLMProfile(BaseModel):
    base_url: str
    api_key: str = "none"
    model: str
    temperature: float = 0.2
    max_tokens: int | None = None
    context_window: int = 32000
    supports_tools: bool = True
    headers: dict[str, str] = Field(default_factory=dict)
    timeout: float = 120.0


class LLMConfig(BaseModel):
    default: str = "main"
    profiles: dict[str, LLMProfile] = Field(default_factory=dict)
    roles: dict[str, str] = Field(default_factory=dict)

    def profile_for(self, role_or_name: str | None = None) -> tuple[str, LLMProfile]:
        name = role_or_name or self.default
        name = self.roles.get(name, name)
        if name not in self.profiles:
            name = self.default
        if name not in self.profiles:
            raise LookupError(
                "LLM profili sozlanmagan. AGENTOS_LLM_BASE_URL / AGENTOS_LLM_MODEL ni bering "
                "yoki agentos.yaml da llm.profiles yozing."
            )
        return name, self.profiles[name]


class EmbeddingsConfig(BaseModel):
    base_url: str
    api_key: str = "none"
    model: str


class ServerConfig(BaseModel):
    host: str = "127.0.0.1"
    port: int = 8710


class AgentConfig(BaseModel):
    max_steps: int = 25
    max_tool_calls_per_step: int = 8
    tool_result_max_chars: int = 6000
    language: str = "uz"


class PermissionsConfig(BaseModel):
    modify: Literal["auto", "ask"] = "auto"
    overrides: dict[str, Literal["auto", "ask"]] = Field(default_factory=dict)


class TelegramConfig(BaseModel):
    adapter: Literal["tdlib", "telethon"] = "tdlib"
    api_id: str | None = None
    api_hash: str | None = None
    sync_dialogs: int = 5000         # chatlar ro'yxati (asosiy + arxiv) — amalda hammasi
    sync_history_chats: int = 100    # shuncha eng faol chatning tarixi oldindan olinadi (qolgani ochilganda)
    sync_messages: int = 200         # har bir chatdan nechta oxirgi xabar
    auto_download_mb: float = 0      # >0 bo'lsa, shu hajmgacha hujjatlar avtomatik Inbox/ ga tushadi. Standart: o'chiq —
                                     # fayllar faqat foydalanuvchi yoki agent so'raganda yuklanadi


class SkillsConfig(BaseModel):
    paths: list[str] = Field(default_factory=list)


class MCPServerEntry(BaseModel):
    transport: Literal["stdio", "http"] = "stdio"
    command: str | None = None
    args: list[str] = Field(default_factory=list)
    env: dict[str, str] = Field(default_factory=dict)
    url: str | None = None
    headers: dict[str, str] = Field(default_factory=dict)
    permission: Literal["read", "prepare", "modify", "external"] = "external"
    tools: dict[str, Literal["read", "prepare", "modify", "external"]] = Field(default_factory=dict)
    enabled: bool = True


class MCPConfig(BaseModel):
    servers: dict[str, MCPServerEntry] = Field(default_factory=dict)


class MCPExposeConfig(BaseModel):
    expose: list[Literal["read", "prepare", "modify", "external"]] = Field(
        default_factory=lambda: ["read", "prepare"]
    )
    allow_external: bool = False
    token: str | None = None


class WorkspaceConfig(BaseModel):
    path: str = str(HOME / "workspace")
    # Hujjat matnini fonda indekslash. false — faqat qidiruv paytida (kerakli fayllar).
    background_index: bool = True


class Settings(BaseModel):
    home: Path = HOME
    server: ServerConfig = Field(default_factory=ServerConfig)
    workspace: WorkspaceConfig = Field(default_factory=WorkspaceConfig)
    llm: LLMConfig = Field(default_factory=LLMConfig)
    embeddings: EmbeddingsConfig | None = None
    agent: AgentConfig = Field(default_factory=AgentConfig)
    permissions: PermissionsConfig = Field(default_factory=PermissionsConfig)
    telegram: TelegramConfig = Field(default_factory=TelegramConfig)
    skills: SkillsConfig = Field(default_factory=SkillsConfig)
    mcp: MCPConfig = Field(default_factory=MCPConfig)
    mcp_server: MCPExposeConfig = Field(default_factory=MCPExposeConfig)

    @property
    def db_path(self) -> Path:
        return self.home / "agentos.db"

    @property
    def workspace_path(self) -> Path:
        return Path(self.workspace.path).expanduser()


def load_settings(path: str | Path | None = None, home: str | Path | None = None) -> Settings:
    home_dir = Path(home).expanduser() if home else HOME
    cfg_path = Path(path).expanduser() if path else home_dir / "agentos.yaml"
    raw: dict[str, Any] = {}
    if cfg_path.exists():
        raw = yaml.safe_load(cfg_path.read_text(encoding="utf-8")) or {}
    raw = expand_env(raw)
    raw.setdefault("home", str(home_dir))
    raw.setdefault("workspace", {}).setdefault("path", str(home_dir / "workspace"))

    # Telegram adapterini muhit o'zgaruvchisi bilan almashtirish (tdlib | telethon).
    if adapter := os.environ.get("AGENTOS_TELEGRAM_ADAPTER"):
        raw.setdefault("telegram", {})["adapter"] = adapter
    # Eski sozlamalardagi `mock` (demo rejim olib tashlangan) — haqiqiy TDLib'ga o'tadi.
    if (raw.get("telegram") or {}).get("adapter") == "mock":
        raw["telegram"]["adapter"] = "tdlib"

    # Tezkor sozlash: AGENTOS_LLM_* bitta `main` profilini yaratadi/ustidan yozadi.
    base = os.environ.get("AGENTOS_LLM_BASE_URL")
    model = os.environ.get("AGENTOS_LLM_MODEL")
    if base and model:
        llm = raw.setdefault("llm", {})
        llm.setdefault("profiles", {})["main"] = {
            "base_url": base,
            "api_key": os.environ.get("AGENTOS_LLM_API_KEY", "none"),
            "model": model,
        }
        llm.setdefault("default", "main")
    settings = Settings.model_validate(raw)
    # `api_key: secret:NOM` — kalit konfiguratsiya faylida emas, OS kalit saqlagichida.
    from .secrets_store import resolve

    for prof in [*settings.llm.profiles.values(), *([settings.embeddings] if settings.embeddings else [])]:
        prof.api_key = resolve(prof.api_key, Path(settings.home).expanduser())
    return settings
