import pytest
from fastapi.testclient import TestClient

from app.main import app, get_provider, require_api_key
from app.providers.fake import FakeProvider

client = TestClient(app)

USER_MESSAGE = {"role": "user", "content": "Hi"}
ASSISTANT_MESSAGE = {"role": "assistant", "content": "Hello"}


@pytest.fixture(autouse=True)
def fake_provider():
    """Every test in this file uses the fake, so none can call a real provider."""
    fake = FakeProvider()
    app.dependency_overrides[get_provider] = lambda: fake
    app.dependency_overrides[require_api_key] = lambda: None  # skip the key check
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
    "mode, expected_status",
    [
        ("rate_limited", 429),
        ("server_error", 502),
        ("timeout", 504),
    ],
)
def test_provider_errors_map_to_status_codes(fake_provider, mode, expected_status):
    fake_provider.mode = mode

    response = client.post("/v1/chat", json={"messages": [USER_MESSAGE]})

    assert response.status_code == expected_status
