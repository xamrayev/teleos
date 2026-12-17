"""Testlar uchun soxta model: oldindan yozilgan javoblarni (tool chaqiruvlari ham) qaytaradi."""

from __future__ import annotations

import json
from typing import Any

from agents import ModelResponse, ModelSettings, Usage
from agents.models.interface import Model
from openai.types.responses import ResponseFunctionToolCall, ResponseOutputMessage, ResponseOutputText


def call(name: str, args: dict[str, Any] | None = None, cid: str | None = None) -> ResponseFunctionToolCall:
    cid = cid or f"call_{name}_{abs(hash(json.dumps(args, sort_keys=True))) % 10**6}"
    return ResponseFunctionToolCall(type="function_call", name=name, arguments=json.dumps(args or {}),
                                    call_id=cid, id=f"fc_{cid}", status="completed")


def say(text: str) -> ResponseOutputMessage:
    return ResponseOutputMessage(id="msg_1", type="message", role="assistant", status="completed",
                                 content=[ResponseOutputText(type="output_text", text=text, annotations=[])])


class FakeModel(Model):
    """Har bir chaqiruvda navbatdagi qadamni qaytaradi. Qadam — bitta element yoki ro'yxat (parallel tool'lar)."""

    def __init__(self, script: list[Any]):
        self.script = list(script)
        self.inputs: list[Any] = []
        self.tools_seen: list[list[str]] = []
        self.model = "fake"

    async def get_response(self, system_instructions, input, model_settings, tools, output_schema, handoffs,
                           tracing, **kw) -> ModelResponse:
        self.inputs.append(input)
        self.tools_seen.append([t.name for t in tools])
        if not self.script:
            return ModelResponse(output=[say("(skript tugadi)")], usage=Usage(), response_id=None)
        step = self.script.pop(0)
        items = step if isinstance(step, list) else [step]
        return ModelResponse(output=items, usage=Usage(requests=1, input_tokens=10, output_tokens=5,
                                                       total_tokens=15), response_id=None)

    def stream_response(self, *a, **k):  # pragma: no cover
        raise NotImplementedError


def provider(main: FakeModel, sub: FakeModel | None = None):
    def get(role: str | None):
        if role == "subagent" and sub is not None:
            return "sub", sub, ModelSettings()
        return "fake", main, ModelSettings()

    return get
