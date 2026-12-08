"""Mock GBP publisher (Mock): success, missing location, simulated failure."""

import asyncio
from uuid import UUID

import pytest

from core.publishing import MISSING_LOCATION_ERROR, SIMULATED_FAILURE_ERROR, MockGBPPublisher
from core.schemas import PublishRequest, PublishResult
from tests.unit.response_helpers import NOW

RESPONSE_ID = UUID("11111111-2222-3333-4444-555555555555")


def _request(review_id: str = "R201", location: str | None = "locations/anna-nagar"):
    return PublishRequest(
        response_id=RESPONSE_ID,
        review_id=review_id,
        gbp_location_id=location,
        reply_text="Thank you for visiting!",
    )


def test_success_returns_date_and_stable_reply_id() -> None:
    publisher = MockGBPPublisher(now=lambda: NOW)
    first = asyncio.run(publisher.publish(_request()))
    second = asyncio.run(publisher.publish(_request()))
    assert first.success and first.published_at == NOW and first.error is None
    assert first.published_reply_id is not None
    assert first.published_reply_id.startswith("mock-gbp-reply-")
    assert first.published_reply_id == second.published_reply_id


@pytest.mark.parametrize("location", [None, "  "])
def test_missing_location_fails(location: str | None) -> None:
    result = asyncio.run(MockGBPPublisher().publish(_request(location=location)))
    assert result == PublishResult(success=False, error=MISSING_LOCATION_ERROR)


def test_simulated_failure() -> None:
    publisher = MockGBPPublisher(fail_review_ids={"R201"})
    result = asyncio.run(publisher.publish(_request()))
    assert not result.success and result.error == SIMULATED_FAILURE_ERROR


def test_publish_result_validation() -> None:
    with pytest.raises(ValueError):
        PublishResult(success=True)
    with pytest.raises(ValueError):
        PublishResult(success=False)
    with pytest.raises(ValueError):
        PublishResult(success=False, error="x", published_at=NOW)
