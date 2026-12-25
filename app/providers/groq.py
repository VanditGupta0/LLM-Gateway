import httpx2

from app.providers.base import Provider, ProviderError, ProviderReply, post_json
from app.schemas import Message, Usage

GROQ_URL = "https://api.groq.com/openai/v1/chat/completions"


class GroqProvider(Provider):
    name = "groq"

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
            label="Groq",
            url=GROQ_URL,
            headers={"Authorization": f"Bearer {self.api_key}"},
            body=self._build_body(messages, temperature),
            timeout=self.timeout,
            transport=self.transport,
        )
        return self._parse_reply(response)

    def _build_body(self, messages: list[Message], temperature: float | None) -> dict:
        body = {
            "model": self.model,
            # Groq uses the same role names as our API: "user" and "assistant".
            "messages": [
                {"role": message.role, "content": message.content}
                for message in messages
            ],
            # Ask Groq not to send the model's reasoning text.
            "include_reasoning": False,
        }
        if temperature is not None:
            body["temperature"] = temperature
        return body

    def _parse_reply(self, response: httpx2.Response) -> ProviderReply:
        try:
            data = response.json()
            # Reasoning, if sent, is in message["reasoning"]. We never read it.
            answer = data["choices"][0]["message"]["content"]
            tokens = data["usage"]
            usage = Usage(
                input_tokens=tokens["prompt_tokens"],
                # Groq's total is prompt + completion, so reasoning tokens are
                # already in here. Adding reasoning_tokens would count them twice.
                output_tokens=tokens["completion_tokens"],
                total_tokens=tokens["total_tokens"],
            )
        except (KeyError, IndexError, TypeError, ValueError) as error:
            raise ProviderError("Groq sent an unexpected reply") from error

        if answer is None:
            raise ProviderError("Groq sent no answer text")

        return ProviderReply(answer=answer, usage=usage)
