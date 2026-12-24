import logging
from dataclasses import dataclass

import httpx2

from app import config
from app.schemas import Message, Usage

logger = logging.getLogger(__name__)

GEMINI_BASE_URL = "https://generativelanguage.googleapis.com/v1beta/models"


class ProviderError(Exception):
    """The provider failed to give us a usable answer."""


class ProviderTimeout(ProviderError):
    """The provider took too long."""


class ProviderRateLimited(ProviderError):
    """The provider said we are sending too many requests."""


@dataclass
class ProviderReply:
    answer: str
    usage: Usage


class GeminiProvider:
    name = "gemini"

    async def chat(
        self, messages: list[Message], temperature: float | None
    ) -> ProviderReply:
        url = f"{GEMINI_BASE_URL}/{config.GEMINI_MODEL}:generateContent"
        headers = {"x-goog-api-key": config.GEMINI_API_KEY}
        body = self._build_body(messages, temperature)

        try:
            async with httpx2.AsyncClient(
                timeout=config.GEMINI_TIMEOUT_SECONDS
            ) as client:
                response = await client.post(url, headers=headers, json=body)
        except httpx2.TimeoutException as error:
            raise ProviderTimeout("Gemini timed out") from error
        except httpx2.RequestError as error:
            raise ProviderError("Could not reach Gemini") from error

        if response.status_code == 429:
            raise ProviderRateLimited("Gemini rate limit reached")
        if response.status_code != 200:
            # Log the status only: Google's error text can contain the API key.
            logger.error("Gemini returned HTTP %s", response.status_code)
            raise ProviderError("Gemini returned an error")

        return self._parse_reply(response)

    def _build_body(self, messages: list[Message], temperature: float | None) -> dict:
        contents = []
        for message in messages:
            # Gemini calls the assistant "model".
            role = "model" if message.role == "assistant" else "user"
            contents.append({"role": role, "parts": [{"text": message.content}]})
        body = {"contents": contents}

        if temperature is not None:
            if config.GEMINI_MODEL.startswith(config.MODELS_IGNORING_TEMPERATURE):
                logger.warning(
                    "Dropped temperature=%s: %s ignores it",
                    temperature,
                    config.GEMINI_MODEL,
                )
            else:
                body["generationConfig"] = {"temperature": temperature}

        return body

    def _parse_reply(self, response: httpx2.Response) -> ProviderReply:
        try:
            data = response.json()
            parts = data["candidates"][0]["content"]["parts"]
            answer = "".join(part["text"] for part in parts)
            tokens = data["usageMetadata"]
            usage = Usage(
                input_tokens=tokens["promptTokenCount"],
                # Thinking tokens are output too. Gemini may leave out zero counts.
                output_tokens=tokens.get("candidatesTokenCount", 0)
                + tokens.get("thoughtsTokenCount", 0),
                total_tokens=tokens["totalTokenCount"],
            )
        except (KeyError, IndexError, TypeError, ValueError) as error:
            # For example, a blocked prompt comes back with no candidates.
            raise ProviderError("Gemini sent an unexpected reply") from error

        return ProviderReply(answer=answer, usage=usage)
