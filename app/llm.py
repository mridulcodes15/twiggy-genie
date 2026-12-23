"""Talks to the language models: one small adapter for Groq, one for Gemini.

Both offer the same "chat completions" format, so the shared work is in ChatModel and each adapter only
holds what is different. agent.py knows nothing about providers: it calls ask() and gets a Reply.

Our own message format, which is also what we store:
    {"role": "user", "content": "..."}
    {"role": "assistant", "content": "...", "tool_calls": [{"id", "name", "arguments", "signature"}]}
    {"role": "tool", "tool_call_id": "...", "content": "..."}
"""
import asyncio
import json
import logging
import time
from collections.abc import Callable
from dataclasses import dataclass, field

import httpx2

from .settings import GEMINI_API_KEY, GEMINI_MODEL, GROQ_API_KEY, GROQ_MODEL, GROQ_SPARE_MODEL

log = logging.getLogger("genie")

MAX_REPLY_TOKENS = 1024  # the model's thinking counts too. Groq also counts this against the limit per minute.
REPLY_SECONDS = 20  # for one complete answer
PAUSE_SECONDS = 30  # how long we leave a provider alone when it is down, slow, or does not say how long to wait
LONGEST_WAIT_SECONDS = 15  # if every model is paused, a user may wait this long for the first one


class ModelError(Exception):
    """A provider could not answer. The text is for our log; users never see it."""


@dataclass
class ToolCall:
    id: str
    name: str
    arguments: str  # JSON, as the model wrote it. It can be wrong.
    signature: str | None = None  # Gemini only


@dataclass
class Reply:
    text: str = ""
    tool_calls: list[ToolCall] = field(default_factory=list)
    input_tokens: int = 0
    output_tokens: int = 0
    model: str = ""


class ChatModel:
    url: str
    settings: dict = {}  # extra fields that only this provider understands

    def __init__(self, key: str, model: str):
        self.key = key
        self.model = model
        self.paused_until = 0.0  # after a rate limit or a breakdown, so that we do not ask in vain

    def write_tool_call(self, call: dict) -> dict:
        """Our stored tool call, in the provider's format."""
        return {"id": call["id"], "type": "function",
                "function": {"name": call["name"], "arguments": call["arguments"]}}

    def write_message(self, message: dict) -> dict:
        sent = {key: message[key] for key in ("role", "content", "tool_call_id") if key in message}
        if message.get("tool_calls"):
            sent["tool_calls"] = [self.write_tool_call(call) for call in message["tool_calls"]]
        return sent

    async def reply(self, messages: list[dict], tools: list[dict], may_use_tools: bool,
                    on_text: Callable[[str], None]) -> Reply:
        """Asks once. Text is passed on as it arrives; tool calls are complete in the Reply."""
        body = {
            "model": self.model,
            "messages": [self.write_message(m) for m in messages],
            "tools": [{"type": "function", "function": tool} for tool in tools],
            "tool_choice": "auto" if may_use_tools else "none",
            "max_completion_tokens": MAX_REPLY_TOKENS,
            "stream": True,
            "stream_options": {"include_usage": True},
            **self.settings,
        }
        reply = Reply(model=self.model)
        try:
            async with asyncio.timeout(REPLY_SECONDS), httpx2.AsyncClient(timeout=REPLY_SECONDS) as http:
                async with http.stream("POST", self.url, json=body,
                                       headers={"Authorization": f"Bearer {self.key}"}) as response:
                    if response.status_code != 200:
                        self._refused(response)
                    async for line in response.aiter_lines():
                        if line.startswith("data:") and line != "data: [DONE]":
                            self._read_chunk(json.loads(line.removeprefix("data:")), reply, on_text)
        except (httpx2.HTTPError, TimeoutError) as error:  # down, or too slow
            self.pause(PAUSE_SECONDS)
            raise ModelError(type(error).__name__)
        except ValueError as error:  # not JSON
            raise ModelError(type(error).__name__)
        if not reply.text and not reply.tool_calls:
            raise ModelError("empty answer")
        return reply

    def pause(self, seconds: float) -> None:
        self.paused_until = time.monotonic() + seconds

    def _refused(self, response: httpx2.Response) -> None:
        if response.status_code == 429 or response.status_code >= 500:  # too many requests, or down
            try:
                self.pause(float(response.headers.get("retry-after", "")))
            except ValueError:
                self.pause(PAUSE_SECONDS)
        # Only the number. The provider's own text can hold account details.
        raise ModelError(f"HTTP {response.status_code}")

    @staticmethod
    def _read_chunk(chunk: dict, reply: Reply, on_text: Callable[[str], None]) -> None:
        if "error" in chunk:  # the provider noticed a problem halfway
            raise ModelError("error while answering")
        if usage := chunk.get("usage"):
            reply.input_tokens = usage.get("prompt_tokens") or 0
            reply.output_tokens = usage.get("completion_tokens") or 0
        for choice in chunk.get("choices") or []:
            delta = choice.get("delta") or {}
            if text := delta.get("content"):
                reply.text += text
                on_text(text)
            for piece in delta.get("tool_calls") or []:
                function = piece.get("function") or {}
                if function.get("name"):  # a name starts a new call, later pieces only add arguments
                    google = (piece.get("extra_content") or {}).get("google") or {}
                    reply.tool_calls.append(ToolCall(
                        id=piece.get("id") or f"call_{len(reply.tool_calls)}", name=function["name"],
                        arguments="", signature=google.get("thought_signature")))
                if reply.tool_calls:
                    reply.tool_calls[-1].arguments += function.get("arguments") or ""


class Groq(ChatModel):
    url = "https://api.groq.com/openai/v1/chat/completions"
    settings = {"reasoning_effort": "low", "include_reasoning": False, "temperature": 0.3}


class Gemini(ChatModel):
    url = "https://generativelanguage.googleapis.com/v1beta/openai/chat/completions"
    settings = {"reasoning_effort": "low"}

    def write_tool_call(self, call: dict) -> dict:
        """Gemini signs its tool calls and refuses unsigned ones. A call that Groq made has no signature:
        for that case Google documents this fixed text."""
        signature = call.get("signature") or "skip_thought_signature_validator"
        return super().write_tool_call(call) | {"extra_content": {"google": {"thought_signature": signature}}}


# In the order we try them.
MODELS: list[ChatModel] = []
if GROQ_API_KEY:
    MODELS.append(Groq(GROQ_API_KEY, GROQ_MODEL))
if GEMINI_API_KEY:
    MODELS.append(Gemini(GEMINI_API_KEY, GEMINI_MODEL))
if GROQ_API_KEY:
    MODELS.append(Groq(GROQ_API_KEY, GROQ_SPARE_MODEL))


async def ask(messages: list[dict], tools: list[dict], may_use_tools: bool,
              on_text: Callable[[str], None]) -> Reply:
    """The first model that answers wins. A rate limit or an error moves us on to the next one.
    If none can answer, we wait once: limits per minute are often over within seconds."""
    spoken = False

    def pass_on(text: str) -> None:
        nonlocal spoken
        spoken = True
        on_text(text)

    for last_round in (False, True):
        for model in MODELS:
            if model.paused_until > time.monotonic():
                continue
            try:
                return await model.reply(messages, tools, may_use_tools, pass_on)
            except ModelError as error:
                log.warning("%s could not answer: %s", model.model, error)
                if spoken:  # the user has read half an answer: a second model would start all over
                    raise
        wait = min(model.paused_until for model in MODELS) - time.monotonic()
        if last_round or not 0 < wait <= LONGEST_WAIT_SECONDS:
            raise ModelError("no model could answer")
        await asyncio.sleep(wait)
