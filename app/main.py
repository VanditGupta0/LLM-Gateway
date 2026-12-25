import time
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, HTTPException, Request

from app import config
from app.providers.base import (
    Provider,
    ProviderError,
    ProviderRateLimited,
    ProviderTimeout,
)
from app.providers.gemini import GeminiProvider
from app.providers.groq import GroqProvider
from app.schemas import ChatRequest, ChatResponse


def create_provider() -> Provider:
    """Build the provider named by LLM_PROVIDER, or fail with a clear message."""
    if config.LLM_PROVIDER == "gemini":
        if not config.GEMINI_API_KEY:
            raise RuntimeError("LLM_PROVIDER is 'gemini' but GEMINI_API_KEY is not set")
        return GeminiProvider(
            config.GEMINI_API_KEY, config.GEMINI_MODEL, config.GEMINI_TIMEOUT_SECONDS
        )
    if config.LLM_PROVIDER == "groq":
        if not config.GROQ_API_KEY:
            raise RuntimeError("LLM_PROVIDER is 'groq' but GROQ_API_KEY is not set")
        return GroqProvider(
            config.GROQ_API_KEY, config.GROQ_MODEL, config.GROQ_TIMEOUT_SECONDS
        )
    raise RuntimeError(
        f"Unknown LLM_PROVIDER {config.LLM_PROVIDER!r}: use 'gemini' or 'groq'"
    )


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Runs once at startup, so a bad config stops the server before any request.
    app.state.provider = create_provider()
    yield


app = FastAPI(lifespan=lifespan)


def get_provider(request: Request) -> Provider:
    return request.app.state.provider


@app.get("/health")
def health():
    return {"status": "ok"}


@app.post("/v1/chat")
async def chat(
    request: ChatRequest, provider: Provider = Depends(get_provider)
) -> ChatResponse:
    start = time.perf_counter()
    try:
        reply = await provider.generate(request.messages, request.temperature)
    except ProviderRateLimited as error:
        raise HTTPException(status_code=429, detail=str(error))
    except ProviderTimeout as error:
        raise HTTPException(status_code=504, detail=str(error))
    except ProviderError as error:
        raise HTTPException(status_code=502, detail=str(error))
    latency_ms = round((time.perf_counter() - start) * 1000)

    return ChatResponse(
        answer=reply.answer,
        provider=provider.name,
        latency_ms=latency_ms,
        usage=reply.usage,
    )
