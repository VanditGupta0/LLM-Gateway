"""Tests for the provider classes. MockTransport answers instead of the network."""

import asyncio
import json
import time

import httpx2
import pytest
from fastapi.testclient import TestClient

from app import config, main
from app.main import app, create_provider
from app.providers.base import ProviderError, ProviderRateLimited, ProviderTimeout
from app.providers.fake import FakeProvider
from app.providers.gemini import GeminiProvider
from app.providers.groq import GroqProvider
from app.schemas import Message

MESSAGES = [
    Message(role="user", content="Hi"),
    Message(role="assistant", content="Hello"),
    Message(role="user", content="How are you?"),
]

GEMINI_REPLY = {
    "candidates": [{"content": {"parts": [{"text": "I am "}, {"text": "fine"}]}}],
    "usageMetadata": {
        "promptTokenCount": 10,
        "candidatesTokenCount": 4,
        "thoughtsTokenCount": 6,
        "totalTokenCount": 20,
    },
}

GROQ_REPLY = {
    "choices": [{"message": {"content": "I am fine", "reasoning": "secret thoughts"}}],
    "usage": {
        "prompt_tokens": 10,
        "completion_tokens": 9,
        "total_tokens": 19,
        "completion_tokens_details": {"reasoning_tokens": 6},
    },
}


def make_gemini(handler):
    transport = httpx2.MockTransport(handler)
    return GeminiProvider("test-key", "gemini-3.5-flash-lite", 30, transport)


def make_groq(handler):
    transport = httpx2.MockTransport(handler)
    return GroqProvider("test-key", "openai/gpt-oss-20b", 30, transport)


def generate(provider, temperature=None):
    return asyncio.run(provider.generate(MESSAGES, temperature))


def capture_request(make_provider, reply, temperature=None):
    """Call the provider and return the one HTTP request it sent."""
    requests = []

    def handler(request):
        requests.append(request)
        return httpx2.Response(200, json=reply)

    generate(make_provider(handler), temperature)
    assert len(requests) == 1
    return requests[0]


# What we send


def test_gemini_request():
    request = capture_request(make_gemini, GEMINI_REPLY)

    assert request.method == "POST"
    assert str(request.url) == (
        "https://generativelanguage.googleapis.com/v1beta/models/"
        "gemini-3.5-flash-lite:generateContent"
    )
    assert request.headers["x-goog-api-key"] == "test-key"
    assert json.loads(request.content) == {
        "contents": [
            {"role": "user", "parts": [{"text": "Hi"}]},
            {"role": "model", "parts": [{"text": "Hello"}]},
            {"role": "user", "parts": [{"text": "How are you?"}]},
        ]
    }


def test_groq_request():
    request = capture_request(make_groq, GROQ_REPLY)

    assert request.method == "POST"
    assert str(request.url) == "https://api.groq.com/openai/v1/chat/completions"
    assert request.headers["Authorization"] == "Bearer test-key"
    assert json.loads(request.content) == {
        "model": "openai/gpt-oss-20b",
        "messages": [
            {"role": "user", "content": "Hi"},
            {"role": "assistant", "content": "Hello"},
            {"role": "user", "content": "How are you?"},
        ],
        "include_reasoning": False,
    }


def test_gemini_drops_temperature():
    request = capture_request(make_gemini, GEMINI_REPLY, temperature=0.5)

    assert "generationConfig" not in json.loads(request.content)


def test_groq_sends_temperature():
    # 0 is a real temperature, so it must not be treated as "not set".
    request = capture_request(make_groq, GROQ_REPLY, temperature=0)

    assert json.loads(request.content)["temperature"] == 0


# What we read back


def test_gemini_reply():
    reply = generate(make_gemini(lambda request: httpx2.Response(200, json=GEMINI_REPLY)))

    assert reply.answer == "I am fine"
    assert reply.usage.input_tokens == 10
    assert reply.usage.output_tokens == 10  # 4 answer + 6 thinking
    assert reply.usage.total_tokens == 20


def test_groq_reply():
    reply = generate(make_groq(lambda request: httpx2.Response(200, json=GROQ_REPLY)))

    assert reply.answer == "I am fine"  # no reasoning text
    assert reply.usage.input_tokens == 10
    assert reply.usage.output_tokens == 9  # the 6 reasoning tokens are not added
    assert reply.usage.total_tokens == 19


# How failures become our errors


@pytest.mark.parametrize("make_provider", [make_gemini, make_groq])
@pytest.mark.parametrize(
    "status, expected_error", [(429, ProviderRateLimited), (500, ProviderError)]
)
def test_error_status(make_provider, status, expected_error):
    provider = make_provider(lambda request: httpx2.Response(status))

    with pytest.raises(ProviderError) as caught:
        generate(provider)

    # pytest.raises also accepts subclasses, so check the exact class.
    assert caught.type is expected_error


@pytest.mark.parametrize("make_provider", [make_gemini, make_groq])
def test_timeout(make_provider):
    def handler(request):
        raise httpx2.ReadTimeout("too slow", request=request)

    with pytest.raises(ProviderTimeout):
        generate(make_provider(handler))


@pytest.mark.parametrize("make_provider", [make_gemini, make_groq])
def test_unexpected_reply(make_provider):
    provider = make_provider(lambda request: httpx2.Response(200, json={}))

    with pytest.raises(ProviderError):
        generate(provider)


# The fake's slow mode


def test_slow_fake_does_not_block_other_requests():
    fake = FakeProvider(mode="slow", delay_seconds=0.3)

    async def three_at_once():
        await asyncio.gather(*[fake.generate(MESSAGES, None) for _ in range(3)])

    start = time.perf_counter()
    asyncio.run(three_at_once())
    elapsed = time.perf_counter() - start

    # Together they take about 0.3 s. With time.sleep it would be 0.9 s.
    assert 0.25 < elapsed < 0.8


# Choosing the provider at startup


@pytest.mark.parametrize(
    "name, gemini_key, groq_key, expected_class",
    [("gemini", "key", "", GeminiProvider), ("groq", "", "key", GroqProvider)],
)
def test_only_selected_key_is_needed(
    monkeypatch, name, gemini_key, groq_key, expected_class
):
    monkeypatch.setattr(config, "LLM_PROVIDER", name)
    monkeypatch.setattr(config, "GEMINI_API_KEY", gemini_key)
    monkeypatch.setattr(config, "GROQ_API_KEY", groq_key)

    assert isinstance(create_provider(), expected_class)


@pytest.mark.parametrize(
    "name, gemini_key, groq_key, message",
    [
        ("gemini", "", "key", "GEMINI_API_KEY is not set"),
        ("groq", "key", "", "GROQ_API_KEY is not set"),
        ("typo", "key", "key", "Unknown LLM_PROVIDER 'typo'"),
    ],
)
def test_bad_config_stops_startup(monkeypatch, name, gemini_key, groq_key, message):
    monkeypatch.setattr(config, "LLM_PROVIDER", name)
    monkeypatch.setattr(config, "GEMINI_API_KEY", gemini_key)
    monkeypatch.setattr(config, "GROQ_API_KEY", groq_key)

    with pytest.raises(RuntimeError, match=message):
        with TestClient(app):  # "with" runs the app's startup code
            pass


class FakePool:
    async def close(self):
        pass


async def open_fake_pool(url):
    return FakePool()


def test_fake_starts_without_keys(monkeypatch, caplog):
    monkeypatch.setattr(main, "open_pool", open_fake_pool)
    monkeypatch.setattr(config, "LLM_PROVIDER", "fake")
    monkeypatch.setattr(config, "GEMINI_API_KEY", "")
    monkeypatch.setattr(config, "GROQ_API_KEY", "")
    monkeypatch.setattr(config, "FAKE_MODE", "slow")
    monkeypatch.setattr(config, "FAKE_DELAY_SECONDS", "0.5")

    with TestClient(app):
        provider = app.state.provider

    assert isinstance(provider, FakeProvider)
    assert provider.mode == "slow"
    assert provider.delay_seconds == 0.5
    assert "replies are fake" in caplog.text


@pytest.mark.parametrize(
    "mode, delay, message",
    [
        ("typo", "0", "Unknown FAKE_MODE 'typo'"),
        ("slow", "abc", "Invalid FAKE_DELAY_SECONDS 'abc'"),
        ("slow", "-1", "Invalid FAKE_DELAY_SECONDS '-1'"),
        ("slow", "nan", "Invalid FAKE_DELAY_SECONDS 'nan'"),
    ],
)
def test_bad_fake_config_stops_startup(monkeypatch, mode, delay, message):
    monkeypatch.setattr(config, "LLM_PROVIDER", "fake")
    monkeypatch.setattr(config, "FAKE_MODE", mode)
    monkeypatch.setattr(config, "FAKE_DELAY_SECONDS", delay)

    with pytest.raises(RuntimeError, match=message):
        with TestClient(app):
            pass
