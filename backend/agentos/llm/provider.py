"""OpenAI-mos LLM ulanishi (docs/03-llm-ulash.md).

`openai-agents` ning `OpenAIChatCompletionsModel` sinfi `AsyncOpenAI(base_url=...)` bilan
ishlatiladi — Chat Completions API'ni qo'llaydigan har qanday provayder ulanadi.
"""

from __future__ import annotations

import time
from typing import Any

from agents import ModelSettings, OpenAIChatCompletionsModel, set_tracing_disabled
from agents.models.interface import Model
from openai import AsyncOpenAI

from ..config import LLMProfile, Settings

# Trace'lar OpenAI serveriga ketmasin: ma'lumot faqat tanlangan provayderga boradi.
set_tracing_disabled(True)

PROVIDER_PRESETS: dict[str, str] = {
    "openai": "https://api.openai.com/v1",
    "openrouter": "https://openrouter.ai/api/v1",
    "ollama": "http://localhost:11434/v1",
    "lmstudio": "http://localhost:1234/v1",
    "vllm": "http://localhost:8000/v1",
    "deepseek": "https://api.deepseek.com/v1",
    "groq": "https://api.groq.com/openai/v1",
    "gemini": "https://generativelanguage.googleapis.com/v1beta/openai",
    "anthropic": "https://api.anthropic.com/v1",
    "mistral": "https://api.mistral.ai/v1",
    "together": "https://api.together.xyz/v1",
}


def make_client(profile: LLMProfile) -> AsyncOpenAI:
    return AsyncOpenAI(base_url=profile.base_url, api_key=profile.api_key or "none",
                       default_headers=profile.headers or None, timeout=profile.timeout, max_retries=3)


def build_model(profile: LLMProfile) -> Model:
    return OpenAIChatCompletionsModel(model=profile.model, openai_client=make_client(profile))


def model_settings(profile: LLMProfile) -> ModelSettings:
    return ModelSettings(temperature=profile.temperature, max_tokens=profile.max_tokens)


class ModelFactory:
    """Rol yoki profil nomi bo'yicha model beradi. Testlarda almashtiriladi."""

    def __init__(self, settings: Settings):
        self.settings = settings

    def resolve(self, role_or_name: str | None) -> tuple[str, LLMProfile]:
        return self.settings.llm.profile_for(role_or_name)

    def model(self, role_or_name: str | None = None) -> tuple[str, Model, ModelSettings]:
        name, profile = self.resolve(role_or_name)
        return name, build_model(profile), model_settings(profile)


async def test_profile(profile: LLMProfile) -> dict[str, Any]:
    """Oddiy so'rov va tool-calling sinovi."""
    client = make_client(profile)
    out: dict[str, Any] = {"base_url": profile.base_url, "model": profile.model}
    t0 = time.monotonic()
    try:
        r = await client.chat.completions.create(
            model=profile.model, messages=[{"role": "user", "content": "Faqat 'ok' deb javob ber."}], max_tokens=10)
        out["chat"] = {"ok": True, "reply": (r.choices[0].message.content or "").strip()[:50]}
    except Exception as exc:  # noqa: BLE001
        out["chat"] = {"ok": False, "error": f"{type(exc).__name__}: {exc}"[:300]}
        return out
    try:
        r = await client.chat.completions.create(
            model=profile.model, max_tokens=50,
            messages=[{"role": "user", "content": "Toshkentda ob-havo qanaqa? get_weather tool'ini chaqir."}],
            tools=[{"type": "function", "function": {
                "name": "get_weather", "description": "Ob-havo",
                "parameters": {"type": "object", "properties": {"city": {"type": "string"}}, "required": ["city"]}}}])
        calls = r.choices[0].message.tool_calls or []
        out["tools"] = {"ok": bool(calls), "called": [c.function.name for c in calls]}
    except Exception as exc:  # noqa: BLE001
        out["tools"] = {"ok": False, "error": f"{type(exc).__name__}: {exc}"[:300]}
    out["latency_s"] = round(time.monotonic() - t0, 2)
    return out
