import pytest
from fastapi.testclient import TestClient

from app.main import app, get_provider
from app.providers import (
    ProviderError,
    ProviderRateLimited,
    ProviderReply,
    ProviderTimeout,
)
from app.schemas import Usage

client = TestClient(app)

USER_MESSAGE = {"role": "user", "content": "Hi"}
ASSISTANT_MESSAGE = {"role": "assistant", "content": "Hello"}


class FakeProvider:
    name = "fake"

    def __init__(self, error=None):
        self.error = error

    async def chat(self, messages, temperature):
        if self.error is not None:
            raise self.error
        usage = Usage(input_tokens=3, output_tokens=5, total_tokens=8)
        return ProviderReply(answer="Hello from the fake", usage=usage)


@pytest.fixture(autouse=True)
def fake_provider():
    """Every test in this file uses the fake, so none can call Gemini."""
    fake = FakeProvider()
    app.dependency_overrides[get_provider] = lambda: fake
    yield fake
    app.dependency_overrides.clear()


def test_chat_returns_answer():
    response = client.post(
        "/v1/chat", json={"messages": [USER_MESSAGE], "temperature": 0.5}
    )

    assert response.status_code == 200
    data = response.json()
    assert data["answer"] == "Hello from the fake"
    assert data["provider"] == "fake"
    assert data["latency_ms"] >= 0
    assert data["usage"] == {"input_tokens": 3, "output_tokens": 5, "total_tokens": 8}


@pytest.mark.parametrize(
    "body",
    [
        {"messages": []},
        {"messages": [{"role": "robot", "content": "Hi"}]},
        {"messages": [USER_MESSAGE], "temperature": 3},
        {"messages": [USER_MESSAGE, ASSISTANT_MESSAGE]},
    ],
    ids=["no messages", "unknown role", "temperature too high", "last not user"],
)
def test_invalid_input_returns_422(body):
    response = client.post("/v1/chat", json=body)

    assert response.status_code == 422


@pytest.mark.parametrize(
    "error, expected_status",
    [
        (ProviderRateLimited("slow down"), 429),
        (ProviderError("broken"), 502),
        (ProviderTimeout("too slow"), 504),
    ],
)
def test_provider_errors_map_to_status_codes(fake_provider, error, expected_status):
    fake_provider.error = error

    response = client.post("/v1/chat", json={"messages": [USER_MESSAGE]})

    assert response.status_code == expected_status
