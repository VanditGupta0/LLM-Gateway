import time

from fastapi import Depends, FastAPI, HTTPException

from app.providers import (
    GeminiProvider,
    ProviderError,
    ProviderRateLimited,
    ProviderTimeout,
)
from app.schemas import ChatRequest, ChatResponse

app = FastAPI()


def get_provider() -> GeminiProvider:
    return GeminiProvider()


@app.get("/health")
def health():
    return {"status": "ok"}


@app.post("/v1/chat")
async def chat(
    request: ChatRequest, provider: GeminiProvider = Depends(get_provider)
) -> ChatResponse:
    start = time.perf_counter()
    try:
        reply = await provider.chat(request.messages, request.temperature)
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
