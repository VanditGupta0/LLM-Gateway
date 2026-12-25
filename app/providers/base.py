import logging
from abc import ABC, abstractmethod
from dataclasses import dataclass

import httpx2

from app.schemas import Message, Usage

logger = logging.getLogger(__name__)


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


class Provider(ABC):
    """What every provider must offer. Like a C++ class with a pure virtual method."""

    name: str

    @abstractmethod
    async def generate(
        self, messages: list[Message], temperature: float | None
    ) -> ProviderReply:
        """Return the reply, or raise ProviderError or one of its subclasses."""


async def post_json(
    label: str,
    url: str,
    headers: dict,
    body: dict,
    timeout: float,
    transport: httpx2.AsyncBaseTransport | None,
) -> httpx2.Response:
    """POST to a provider and turn every failure into one of our errors.

    transport=None means the real network. Tests pass a MockTransport.
    """
    try:
        async with httpx2.AsyncClient(timeout=timeout, transport=transport) as client:
            response = await client.post(url, headers=headers, json=body)
    except httpx2.TimeoutException as error:
        raise ProviderTimeout(f"{label} timed out") from error
    except httpx2.RequestError as error:
        raise ProviderError(f"Could not reach {label}") from error

    if response.status_code == 429:
        raise ProviderRateLimited(f"{label} rate limit reached")
    if response.status_code != 200:
        # Log the status only: a provider's error text can contain the API key.
        logger.error("%s returned HTTP %s", label, response.status_code)
        raise ProviderError(f"{label} returned an error")

    return response
