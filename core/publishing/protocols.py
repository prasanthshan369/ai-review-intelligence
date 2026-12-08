from typing import Protocol

from core.schemas import PublishRequest, PublishResult


class Publisher(Protocol):
    """Posts one approved reply to GBP. Failures are returned, not raised."""

    async def publish(self, request: PublishRequest) -> PublishResult: ...
