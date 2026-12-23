"""The two model adapters, against a pretend provider. Nothing here goes to the internet."""
import asyncio
import json

import httpx2
import pytest

from app import llm

HISTORY = [
    {"role": "user", "content": "hi"},
    {"role": "assistant", "content": "", "ordered": False,
     "tool_calls": [{"id": "1", "name": "view_cart", "arguments": "{}", "signature": None}]},
    {"role": "tool", "tool_call_id": "1", "content": "empty"},
]


def stream(*chunks):
    return httpx2.Response(200, text="".join(f"data: {json.dumps(c)}\n\n" for c in chunks) + "data: [DONE]\n\n")


def says(text):
    return {"choices": [{"delta": {"content": text}}]}


def calls(**piece):
    return {"choices": [{"delta": {"tool_calls": [piece]}}]}


@pytest.fixture
def ask(monkeypatch):
    """ask({"groq": response, "gemini": response}) returns (reply, texts, what each provider received)."""
    models = [llm.Groq("groq-key", "g"), llm.Gemini("gemini-key", "m")]
    monkeypatch.setattr(llm, "MODELS", models)
    real_client = httpx2.AsyncClient

    def _ask(answers):
        received, texts = {}, []

        def provider(request):
            name = "groq" if "groq" in request.url.host else "gemini"
            received[name] = json.loads(request.content)
            if isinstance(answers[name], Exception):
                raise answers[name]
            return answers[name]

        monkeypatch.setattr(llm.httpx2, "AsyncClient",
                            lambda **kw: real_client(transport=httpx2.MockTransport(provider), **kw))
        try:
            reply = asyncio.run(llm.ask(HISTORY, [], True, texts.append))
        except llm.ModelError as error:
            reply = error
        return reply, texts, received
    _ask.models = models
    return _ask


def test_text_arrives_in_pieces_and_tokens_are_counted(ask):
    reply, texts, received = ask({"groq": stream(says("Hel"), says("lo"), {"choices": [], "usage": {
        "prompt_tokens": 7, "completion_tokens": 2}})})
    assert (reply.text, texts) == ("Hello", ["Hel", "lo"])
    assert (reply.input_tokens, reply.output_tokens) == (7, 2)
    assert list(received) == ["groq"]


def test_tool_calls_are_put_together(ask):
    reply, _, _ = ask({"groq": stream(
        calls(index=0, id="a", function={"name": "get_menu", "arguments": ""}),
        calls(index=0, function={"arguments": '{"restaurant_id":'}), calls(index=0, function={"arguments": '"R001"}'}),
        calls(index=1, id="b", function={"name": "view_cart", "arguments": "{}"}))})
    assert [(c.id, c.name, c.arguments) for c in reply.tool_calls] == [
        ("a", "get_menu", '{"restaurant_id":"R001"}'), ("b", "view_cart", "{}")]


@pytest.mark.parametrize("problem", [httpx2.Response(429, headers={"retry-after": "60"}), httpx2.Response(500),
                                     httpx2.ConnectError("down"), stream()])
def test_gemini_steps_in(ask, problem):
    reply, _, received = ask({"groq": problem, "gemini": stream(says("Hello from Gemini"))})
    assert reply.text == "Hello from Gemini"
    assert set(received) == {"groq", "gemini"}


def test_a_rate_limited_provider_is_left_alone_for_a_while(ask):
    answers = {"groq": httpx2.Response(429, headers={"retry-after": "60"}), "gemini": stream(says("Hello"))}
    ask(answers)
    _, _, received = ask({"gemini": stream(says("Hello"))})
    assert list(received) == ["gemini"]
    ask.models[0].paused_until = 0
    assert list(ask({"groq": stream(says("Hello"))})[2]) == ["groq"]


def test_when_all_are_busy_it_waits_once(ask):
    """A limit per minute that is over in a moment should not become an error for the user."""
    short = httpx2.Response(429, headers={"retry-after": "0.2"})
    long = httpx2.Response(429, headers={"retry-after": "999"})
    error, _, _ = ask({"groq": short, "gemini": long})  # still busy after waiting
    assert isinstance(error, llm.ModelError)
    ask.models[0].pause(0.2)
    reply, _, received = ask({"groq": stream(says("Hello"))})
    assert reply.text == "Hello" and list(received) == ["groq"]


def test_no_second_model_after_half_an_answer(ask):
    broken = httpx2.Response(200, text=f"data: {json.dumps(says('Half an'))}\n\ndata: {{broken\n\n")
    error, texts, received = ask({"groq": broken, "gemini": stream(says("Other"))})
    assert isinstance(error, llm.ModelError)
    assert texts == ["Half an"] and list(received) == ["groq"]


def test_errors_never_contain_the_providers_text_or_the_key(ask, caplog):
    secret = httpx2.Response(401, text="bad key groq-key for org_123")
    error, _, _ = ask({"groq": secret, "gemini": httpx2.Response(403, text="gemini-key")})
    for text in ("groq-key", "gemini-key", "org_123"):
        assert text not in str(error) + caplog.text


def test_each_provider_gets_its_own_format(ask):
    _, _, received = ask({"groq": httpx2.Response(500), "gemini": stream(says("Hello"))})
    groq_call = received["groq"]["messages"][1]["tool_calls"][0]
    gemini_call = received["gemini"]["messages"][1]["tool_calls"][0]
    assert "extra_content" not in groq_call
    assert gemini_call["extra_content"]["google"]["thought_signature"]
    assert "ordered" not in received["groq"]["messages"][1]  # our own notes stay with us


def test_geminis_signature_is_kept(ask):
    ask.models.pop(0)
    signed = calls(id="a", function={"name": "view_cart", "arguments": "{}"},
                   extra_content={"google": {"thought_signature": "SIGNED"}})
    reply, _, _ = ask({"gemini": stream(signed)})
    assert reply.tool_calls[0].signature == "SIGNED"
    sent = ask.models[0].write_tool_call(vars(reply.tool_calls[0]))
    assert sent["extra_content"]["google"]["thought_signature"] == "SIGNED"
