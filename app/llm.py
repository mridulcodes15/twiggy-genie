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

from .practice import make_practice_model
from .settings import (DATABASE_URL, FAKE_MODEL, GEMINI_API_KEY, GEMINI_MODEL, GROQ_API_KEY, GROQ_MODEL,
                       GROQ_SPARE_MODEL)

log = logging.getLogger("genie")

MAX_REPLY_TOKENS = 1024  # the model's thinking counts too
REPLY_SECONDS = 20  # for one complete answer
LONGEST_WAIT_SECONDS = 30  # how long we keep trying before the user gets an apology

# How long a model rests after a failure. Short where the next try often works.
REST_LIMITED = 30  # too many requests, and the provider does not say how long
REST_SLOW = 30
REST_DOWN = 5
REST_KEY = 300  # the key is wrong or not allowed: that does not repair itself
REST_OTHER = 2  # for example a badly formed answer


class ModelError(Exception):
    """A provider could not answer. The text is for our log; users never see it."""

    def __init__(self, reason: str, rest: float = REST_OTHER):
        super().__init__(reason)
        self.rest = rest  # seconds until it makes sense to ask this model again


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
        self.paused_until = 0.0  # after a failure, so that we do not ask in vain

    def write_tool_call(self, call: dict) -> dict:
        """Our stored tool call, in the provider's format."""
        return {"id": call["id"], "type": "function",
                "function": {"name": call["name"], "arguments": call["arguments"]}}

    def write_message(self, message: dict) -> dict:
        sent = {key: message[key] for key in ("role", "content", "tool_call_id") if key in message}
        if message.get("tool_calls"):
            sent["tool_calls"] = [self.write_tool_call(call) for call in message["tool_calls"]]
        return sent

    async def reply(self, messages: list[dict], tools: list[dict],
                    on_text: Callable[[str], None]) -> Reply:
        """Asks once. Text is passed on as it arrives; tool calls are complete in the Reply."""
        body = {
            "model": self.model,
            "messages": [self.write_message(m) for m in messages],
            "tools": [{"type": "function", "function": tool} for tool in tools],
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
        except (TimeoutError, httpx2.TimeoutException):
            raise ModelError(f"no answer in {REPLY_SECONDS} s", REST_SLOW)
        except httpx2.HTTPError as error:
            raise ModelError(type(error).__name__, REST_DOWN)
        except ValueError:
            raise ModelError("an answer that is not JSON")
        if not reply.text and not reply.tool_calls:
            raise ModelError("empty answer")
        return reply

    @staticmethod
    def _refused(response: httpx2.Response) -> None:
        """Only the number goes into our log. The provider's own text can hold account details."""
        code = response.status_code
        if code == 429:
            try:
                rest = float(response.headers.get("retry-after", ""))
            except ValueError:
                rest = REST_LIMITED
            raise ModelError("HTTP 429, too many requests", rest)
        raise ModelError(f"HTTP {code}", REST_DOWN if code >= 500 else REST_KEY if code in (401, 403) else REST_OTHER)

    @staticmethod
    def _read_chunk(chunk: dict, reply: Reply, on_text: Callable[[str], None]) -> None:
        if "error" in chunk:  # the provider noticed a problem halfway
            # Groq checks the tool calls of its models and reports a bad one like this.
            code = chunk["error"].get("code") if isinstance(chunk["error"], dict) else None
            raise ModelError(f"error while answering ({code})")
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
if FAKE_MODEL:  # no real model is asked, even if there are keys. Stops the program if this is a real server.
    MODELS = [make_practice_model(DATABASE_URL)]


async def ask(messages: list[dict], tools: list[dict], on_text: Callable[[str], None],
              on_restart: Callable[[], None]) -> Reply:
    """The first model that answers wins. If one fails, the next one is asked at once.

    If all of them are resting, we wait for the first one to come back, up to LONGEST_WAIT_SECONDS in total.
    Every attempt is logged, and also every model that was skipped. on_restart says: forget the text so far.
    """
    give_up_at = time.monotonic() + LONGEST_WAIT_SECONDS
    spoken = False

    def pass_on(text: str) -> None:
        nonlocal spoken
        spoken = True
        on_text(text)

    while True:
        for model in MODELS:
            started = time.monotonic()
            if model.paused_until > started:
                log.info("%s: skipped, it rests for another %.0f s", model.model, model.paused_until - started)
                continue
            try:
                reply = await model.reply(messages, tools, pass_on)
            except ModelError as error:
                model.paused_until = time.monotonic() + error.rest
                log.warning("%s: failed after %.1f s: %s. It rests for %.0f s", model.model,
                            time.monotonic() - started, error, error.rest)
                if spoken:  # half an answer is on the screen, and the next model starts from the beginning
                    on_restart()
                    spoken = False
                continue
            log.info("%s: answered after %.1f s, %d + %d tokens", model.model, time.monotonic() - started,
                     reply.input_tokens, reply.output_tokens)
            return reply

        back_at = min(model.paused_until for model in MODELS)
        if back_at > give_up_at:
            log.warning("gave up: every model rests for too long")
            raise ModelError("no model could answer")
        log.info("all models rest, waiting %.0f s", max(0, back_at - time.monotonic()))
        await asyncio.sleep(max(0, back_at - time.monotonic()))
