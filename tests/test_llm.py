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
    """ask(groq=[...], gemini=[...]) plays these answers in order. Returns (reply, texts, who was asked, waits)."""
    models = [llm.Groq("groq-key", "g"), llm.Gemini("gemini-key", "m")]
    monkeypatch.setattr(llm, "MODELS", models)
    real_client = httpx2.AsyncClient
    now = [1000.0]  # a clock that only moves when somebody waits
    monkeypatch.setattr(llm.time, "monotonic", lambda: now[0])

    def _ask(**answers):
        asked, texts, waits = [], [], []

        def provider(request):
            name = "groq" if "groq" in request.url.host else "gemini"
            asked.append(name)
            _ask.sent[name] = json.loads(request.content)
            answer = answers[name].pop(0)
            if isinstance(answer, Exception):
                raise answer
            return answer

        async def sleep(seconds):
            waits.append(round(seconds))
            now[0] += seconds + 0.01

        monkeypatch.setattr(llm.httpx2, "AsyncClient",
                            lambda **kw: real_client(transport=httpx2.MockTransport(provider), **kw))
        monkeypatch.setattr(llm.asyncio, "sleep", sleep)
        try:
            reply = asyncio.run(llm.ask(HISTORY, [], texts.append, lambda: texts.append("<reset>")))
        except llm.ModelError as error:
            reply = error
        return reply, texts, asked, waits
    _ask.models = models
    _ask.sent = {}
    return _ask


def limited(seconds):
    return httpx2.Response(429, headers={"retry-after": str(seconds)})


def test_text_arrives_in_pieces_and_tokens_are_counted(ask):
    reply, texts, asked, _ = ask(groq=[stream(says("Hel"), says("lo"), {"choices": [], "usage": {
        "prompt_tokens": 7, "completion_tokens": 2}})])
    assert (reply.text, texts) == ("Hello", ["Hel", "lo"])
    assert (reply.input_tokens, reply.output_tokens) == (7, 2)
    assert asked == ["groq"]


def test_tool_calls_are_put_together(ask):
    reply, *_ = ask(groq=[stream(
        calls(index=0, id="a", function={"name": "get_menu", "arguments": ""}),
        calls(index=0, function={"arguments": '{"restaurant_id":'}), calls(index=0, function={"arguments": '"R001"}'}),
        calls(index=1, id="b", function={"name": "view_cart", "arguments": "{}"}))])
    assert [(c.id, c.name, c.arguments) for c in reply.tool_calls] == [
        ("a", "get_menu", '{"restaurant_id":"R001"}'), ("b", "view_cart", "{}")]


@pytest.mark.parametrize("problem", [limited(60), httpx2.Response(500), httpx2.ConnectError("down"),
                                     httpx2.ReadTimeout("slow"), stream(), stream({"error": {"message": "bad call"}})])
def test_the_next_model_steps_in(ask, problem):
    reply, _, asked, waits = ask(groq=[problem], gemini=[stream(says("Hello from Gemini"))])
    assert reply.text == "Hello from Gemini"
    assert asked == ["groq", "gemini"] and waits == []


def test_a_limited_model_is_left_alone_until_it_is_back(ask):
    ask(groq=[limited(60)], gemini=[stream(says("Hello"))])
    assert ask(gemini=[stream(says("Hello"))])[2] == ["gemini"]


def test_a_short_breakdown_of_gemini_does_not_reach_the_user(ask):
    """The live failure of 23 December: Gemini had a hiccup, was then ignored for 30 seconds without a word in the
    log, and meanwhile Groq reached its limit."""
    ask(groq=[limited(20)], gemini=[httpx2.Response(503), stream(says("Hello"))])  # rests 5 s, then answers
    reply, _, asked, waits = ask(groq=[limited(20)], gemini=[httpx2.Response(503), stream(says("Hello again"))])
    assert reply.text == "Hello again"
    assert waits and sum(waits) <= llm.LONGEST_WAIT_SECONDS


def test_it_gives_up_when_everybody_rests_for_long(ask):
    error, _, asked, waits = ask(groq=[limited(9999)], gemini=[limited(9999)])
    assert isinstance(error, llm.ModelError)
    assert asked == ["groq", "gemini"] and waits == []  # no pointless waiting


def test_it_never_tries_for_ever(ask):
    error, _, asked, waits = ask(groq=[httpx2.Response(500)] * 50, gemini=[httpx2.Response(500)] * 50)
    assert isinstance(error, llm.ModelError)
    assert sum(waits) <= llm.LONGEST_WAIT_SECONDS


def test_every_attempt_and_every_skip_is_logged(ask, caplog):
    caplog.set_level("INFO", logger="genie")
    ask(groq=[limited(60)], gemini=[stream(says("Hello"))])
    ask(gemini=[stream(says("Hello"))])
    assert "g: failed after 0.0 s: HTTP 429, too many requests. It rests for 60 s" in caplog.text
    assert "g: skipped, it rests for another 60 s" in caplog.text
    assert "m: answered" in caplog.text


def test_after_half_an_answer_the_next_model_starts_over(ask):
    broken = httpx2.Response(200, text=f"data: {json.dumps(says('Half an'))}\n\ndata: {{broken\n\n")
    reply, texts, *_ = ask(groq=[broken], gemini=[stream(says("Whole"))])
    assert reply.text == "Whole"
    assert texts == ["Half an", "<reset>", "Whole"]


def test_errors_never_contain_the_providers_text_or_the_key(ask, caplog):
    secret = httpx2.Response(401, text="bad key groq-key for org_123")
    error, *_ = ask(groq=[secret], gemini=[httpx2.Response(403, text="gemini-key")])
    for text in ("groq-key", "gemini-key", "org_123"):
        assert text not in str(error) + caplog.text


def test_each_provider_gets_its_own_format(ask):
    ask(groq=[httpx2.Response(500)], gemini=[stream(says("Hello"))])
    groq_call = ask.sent["groq"]["messages"][1]["tool_calls"][0]
    gemini_call = ask.sent["gemini"]["messages"][1]["tool_calls"][0]
    assert "extra_content" not in groq_call
    assert gemini_call["extra_content"]["google"]["thought_signature"]
    assert "ordered" not in ask.sent["groq"]["messages"][1]  # our own notes stay with us


def test_geminis_signature_is_kept(ask):
    ask.models.pop(0)
    signed = calls(id="a", function={"name": "view_cart", "arguments": "{}"},
                   extra_content={"google": {"thought_signature": "SIGNED"}})
    reply, *_ = ask(gemini=[stream(signed)])
    assert reply.tool_calls[0].signature == "SIGNED"
    sent = ask.models[0].write_tool_call(vars(reply.tool_calls[0]))
    assert sent["extra_content"]["google"]["thought_signature"] == "SIGNED"
