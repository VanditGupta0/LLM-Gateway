import asyncio

from app.providers.base import (
    Provider,
    ProviderError,
    ProviderRateLimited,
    ProviderReply,
    ProviderTimeout,
)
from app.schemas import Message, Usage


class FakeProvider(Provider):
    """A provider for tests. It never uses the network.

    mode is "success", "slow", "timeout", "rate_limited" or "server_error".
    """

    name = "fake"

    def __init__(self, mode: str = "success", delay_seconds: float = 0):
        self.mode = mode
        self.delay_seconds = delay_seconds

    async def generate(
        self, messages: list[Message], temperature: float | None
    ) -> ProviderReply:
        if self.mode == "timeout":
            raise ProviderTimeout("Fake timed out")
        if self.mode == "rate_limited":
            raise ProviderRateLimited("Fake rate limit reached")
        if self.mode == "server_error":
            raise ProviderError("Fake returned an error")
        if self.mode == "slow":
            # Not time.sleep: that would block every other request too.
            await asyncio.sleep(self.delay_seconds)
        elif self.mode != "success":
            raise ValueError(f"Unknown fake mode: {self.mode!r}")

        usage = Usage(input_tokens=3, output_tokens=5, total_tokens=8)
        return ProviderReply(answer="Hello from the fake", usage=usage)
