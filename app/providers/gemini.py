import logging

import httpx2

from app import config
from app.providers.base import Provider, ProviderError, ProviderReply, post_json
from app.schemas import Message, Usage

logger = logging.getLogger(__name__)

GEMINI_BASE_URL = "https://generativelanguage.googleapis.com/v1beta/models"


class GeminiProvider(Provider):
    name = "gemini"

    def __init__(
        self,
        api_key: str,
        model: str,
        timeout: float,
        transport: httpx2.AsyncBaseTransport | None = None,
    ):
        self.api_key = api_key
        self.model = model
        self.timeout = timeout
        self.transport = transport

    async def generate(
        self, messages: list[Message], temperature: float | None
    ) -> ProviderReply:
        response = await post_json(
            label="Gemini",
            url=f"{GEMINI_BASE_URL}/{self.model}:generateContent",
            headers={"x-goog-api-key": self.api_key},
            body=self._build_body(messages, temperature),
            timeout=self.timeout,
            transport=self.transport,
        )
        return self._parse_reply(response)

    def _build_body(self, messages: list[Message], temperature: float | None) -> dict:
        contents = []
        for message in messages:
            # Gemini calls the assistant "model".
            role = "model" if message.role == "assistant" else "user"
            contents.append({"role": role, "parts": [{"text": message.content}]})
        body = {"contents": contents}

        if temperature is not None:
            if self.model.startswith(config.MODELS_IGNORING_TEMPERATURE):
                logger.warning(
                    "Dropped temperature=%s: %s ignores it", temperature, self.model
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
