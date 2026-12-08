"""Mock GBP publisher (Mock): no network call, nothing is posted to Google."""

import hashlib
import logging
from collections.abc import Callable, Collection
from datetime import UTC, datetime

from core.schemas import PublishRequest, PublishResult

logger = logging.getLogger(__name__)

MISSING_LOCATION_ERROR = "Mock GBP publish failed: GBP Location ID is required to publish"
SIMULATED_FAILURE_ERROR = "Mock GBP publish failed: simulated failure"


def _utc_now() -> datetime:
    return datetime.now(UTC)


class MockGBPPublisher:
    """Simulates GBP `updateReply`: success returns a fake reply id and the publish time.

    A real reply needs the review's GBP location, so a blank GBP Location ID fails, as the
    real API would. `fail_review_ids` simulates upstream failures for demos and tests.
    """

    def __init__(
        self,
        *,
        fail_review_ids: Collection[str] = (),
        now: Callable[[], datetime] = _utc_now,
    ) -> None:
        self._fail_review_ids = frozenset(fail_review_ids)
        self._now = now

    async def publish(self, request: PublishRequest) -> PublishResult:
        location = (request.gbp_location_id or "").strip()
        if not location:
            result = PublishResult(success=False, error=MISSING_LOCATION_ERROR)
        elif request.review_id in self._fail_review_ids:
            result = PublishResult(success=False, error=SIMULATED_FAILURE_ERROR)
        else:
            digest = hashlib.sha256(str(request.response_id).encode("utf-8")).hexdigest()[:16]
            result = PublishResult(
                success=True,
                published_at=self._now(),
                published_reply_id=f"mock-gbp-reply-{digest}",
            )
        logger.info(
            "Mock GBP publish review_id=%s success=%s", request.review_id, result.success
        )
        return result
