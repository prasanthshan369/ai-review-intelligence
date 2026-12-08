import asyncio
from collections.abc import Awaitable, Callable
from typing import Any
from uuid import uuid4

from core.agents.response_generator import (
    BatchMemory,
    ResponseDependencies,
    UniquenessChecker,
    build_response_graph,
    run_response,
)
from core.llm import LLMRateLimitError
from core.schemas import (
    ApprovalStatus,
    BrandVoice,
    GuardrailCategory,
    GuardrailFinding,
    GuardrailStatus,
    LLMJudgeResult,
    ResponseOutput,
    ResponseRequest,
    RowStatus,
    Sentiment,
    StoredResponse,
)
from tests.unit.response_helpers import (
    NOW,
    ScriptedLLM,
    dependencies,
    point_count,
    reply,
    request,
    sequence,
    settings,
)

SEEDED = "Thank you for the lovely visit to our cafe today friend"
NEAR_SEEDED = "Thank you for the lovely visit to our cafe today buddy"
FRESH = "Our team loved hearing that the staff made your evening special."
FRESH_2 = "Delighted that our people made such a warm impression on you."


async def _seed(deps: ResponseDependencies, text: str = SEEDED) -> None:
    [vector] = await deps.embedder.embed([text])
    await deps.store.upsert(
        StoredResponse(
            response_id=uuid4(),
            review_id="R100",
            brand_name="ABC Cafe",
            business_name="ABC Cafe - Anna Nagar",
            gbp_location_id="locations/anna-nagar",
            approval_status=ApprovalStatus.Pending,
            generated_response=text,
            response_language="en",
            created_at=NOW,
        ),
        vector,
    )


def _run(
    llm: ScriptedLLM,
    req: ResponseRequest | None = None,
    *,
    seed: bool = False,
    check: Callable[[ResponseOutput, ResponseDependencies, BatchMemory], Awaitable[None]]
    | None = None,
    **setting_overrides: Any,
) -> ResponseOutput:
    config = settings(**setting_overrides)
    req = req or request()
    deps = dependencies(llm)
    holder: list[ResponseOutput] = []

    async def _main() -> None:
        await deps.store.ensure_collection()
        if seed:
            await _seed(deps)
        checker = UniquenessChecker(deps.embedder, deps.store, config.response_similarity_threshold)
        graph = build_response_graph(llm, checker=checker, store=deps.store, settings=config)
        [vector] = await deps.embedder.embed([req.review.review_text])
        batch = BatchMemory()
        output = await run_response(
            req, graph, review_vector=vector, batch=batch,
            max_attempts=config.response_max_attempts,
        )  # fmt: skip
        holder.append(output)
        if check:
            await check(output, deps, batch)
        await deps.close()

    asyncio.run(_main())
    return holder[0]


def test_unique_first_try_is_one_attempt_and_stored() -> None:
    llm = ScriptedLLM(sequence(reply(FRESH)))

    async def check(output: ResponseOutput, deps: ResponseDependencies, batch: BatchMemory) -> None:
        assert output.response_id is not None
        stored = await deps.store.retrieve(output.response_id)
        assert stored is not None
        assert stored.generated_response == FRESH
        assert stored.approval_status == ApprovalStatus.Pending
        assert len(batch) == 1

    output = _run(llm, check=check)

    assert output.status == RowStatus.Success
    assert output.attempts == 1
    assert output.reply is not None and output.reply.generated_response == FRESH
    assert output.guardrail_status == GuardrailStatus.Passed
    assert output.approval_status == ApprovalStatus.Pending
    assert output.approval_required is False
    assert llm.judge_calls == 1


def test_too_similar_draft_is_regenerated_then_accepted() -> None:
    llm = ScriptedLLM(sequence(reply(NEAR_SEEDED), reply(FRESH)))

    output = _run(llm, seed=True)

    assert output.attempts == 2
    assert output.reply is not None and output.reply.generated_response == FRESH
    assert output.low_uniqueness is False
    retry_prompt = llm.generation_prompts[1]
    assert "REGENERATION:" in retry_prompt
    assert "too similar" in retry_prompt
    assert llm.judge_calls == 1  # only the accepted draft is judged


def test_refund_promise_is_regenerated_and_judge_skipped_on_bad_draft() -> None:
    llm = ScriptedLLM(sequence(reply("Sorry! We will refund you within 24 hours."), reply(FRESH)))

    output = _run(llm)

    assert output.attempts == 2
    assert output.guardrail_status == GuardrailStatus.Passed
    assert "Remove the refund or compensation promise" in llm.generation_prompts[1]
    assert llm.judge_calls == 1


def test_still_similar_after_max_attempts_keeps_best_and_needs_approval() -> None:
    drafts = [
        SEEDED + " again",
        NEAR_SEEDED,
        "Thank you for the lovely visit to our cafe friend",
    ]
    llm = ScriptedLLM(sequence(*(reply(text) for text in drafts)))

    async def check(output: ResponseOutput, deps: ResponseDependencies, batch: BatchMemory) -> None:
        assert await point_count(deps) == 2  # the seed + the kept reply only
        assert len(batch) == 1

    output = _run(llm, seed=True, check=check)

    assert output.attempts == 3
    assert output.low_uniqueness is True
    assert output.approval_required is True
    assert output.approval_status == ApprovalStatus.Pending
    assert any(
        r.startswith("Low uniqueness: similarity") and r.endswith("after 3 attempts")
        for r in output.manual_review_reasons
    )
    assert "Low uniqueness after maximum regeneration attempts" not in output.manual_review_reasons
    assert output.uniqueness is not None
    assert llm.judge_calls == 0


def test_rule_free_attempt_is_preferred_over_a_more_unique_unsafe_one() -> None:
    llm = ScriptedLLM(
        sequence(
            reply("We will refund you, thanks for the visit."),
            reply(NEAR_SEEDED),
            reply("We guarantee a free dessert next time."),
        )
    )

    output = _run(llm, seed=True)

    assert output.reply is not None and output.reply.generated_response == NEAR_SEEDED
    assert output.low_uniqueness is True
    assert output.guardrail_status == GuardrailStatus.Passed


def test_judge_error_requires_approval() -> None:
    llm = ScriptedLLM(sequence(reply(FRESH)), judge=LLMRateLimitError("quota"))

    output = _run(llm)

    assert output.status == RowStatus.Success
    assert output.approval_required is True
    assert "LLM guardrail judge unavailable: LLMRateLimitError" in output.manual_review_reasons


def test_judge_finding_triggers_regeneration() -> None:
    finding = GuardrailFinding(
        source="llm", category=GuardrailCategory.UnsupportedClaim, reason="invents a chef"
    )
    llm = ScriptedLLM(
        sequence(reply(FRESH), reply(FRESH_2), reply(FRESH + " Again!")),
        judge=LLMJudgeResult(passed=False, findings=[finding]),
    )

    output = _run(llm)

    assert output.attempts == 3
    assert output.guardrail_status == GuardrailStatus.Flagged
    assert "Do not state facts or details that are not in the review" in (
        llm.generation_prompts[1]
    )


def test_non_english_reply_runs_judge_even_when_disabled() -> None:
    tamil = ScriptedLLM(sequence(reply("உங்கள் அன்பான வார்த்தைகளுக்கு நன்றி.", response_language="ta")))
    english = ScriptedLLM(sequence(reply(FRESH)))

    _run(tamil, response_llm_judge_enabled=False)
    _run(english, response_llm_judge_enabled=False)

    assert tamil.judge_calls == 1
    assert english.judge_calls == 0


def test_tamil_reply_with_bengali_letters_is_regenerated() -> None:
    llm = ScriptedLLM(
        sequence(
            reply("உங்கள் அனுபவத்தை গুরুত্বவுடன் பரிசீலிக்கிறோம்.", response_language="ta"),
            reply("உங்கள் அன்பான வார்த்தைகளுக்கு நன்றி.", response_language="ta"),
        )
    )

    output = _run(llm)

    assert output.attempts == 2
    assert "do not mix in letters from other scripts" in llm.generation_prompts[1]


def test_model_approval_flag_is_ored_in() -> None:
    llm = ScriptedLLM(
        sequence(reply(FRESH, approval_required=True, manual_review_reason="Mentions a manager"))
    )

    output = _run(llm)

    assert output.approval_required is True
    assert "Model requested manual review: Mentions a manager" in output.manual_review_reasons


def test_failed_agent3_row_fails_without_llm_or_qdrant() -> None:
    llm = ScriptedLLM(sequence())

    async def check(output: ResponseOutput, deps: ResponseDependencies, batch: BatchMemory) -> None:
        assert await point_count(deps) == 0

    output = _run(llm, request(failed_error="LLM timeout"), check=check)

    assert output.status == RowStatus.Failed
    assert output.error_details == "Agent 3 analysis failed: LLM timeout"
    assert output.response_id is None
    assert llm.generation_prompts == []
    assert llm.judge_calls == 0


def test_generation_error_on_first_attempt_fails_row() -> None:
    llm = ScriptedLLM(sequence(LLMRateLimitError("quota")))

    async def check(output: ResponseOutput, deps: ResponseDependencies, batch: BatchMemory) -> None:
        assert await point_count(deps) == 0

    output = _run(llm, check=check)

    assert output.status == RowStatus.Failed
    assert output.error_details == "Generation failed: LLMRateLimitError"


def test_failed_regeneration_keeps_earlier_draft() -> None:
    llm = ScriptedLLM(sequence(reply(NEAR_SEEDED), LLMRateLimitError("quota")))

    output = _run(llm, seed=True)

    assert output.status == RowStatus.Success
    assert output.attempts == 1
    assert output.low_uniqueness is True
    assert output.approval_required is True


def test_only_final_reply_is_stored_once() -> None:
    llm = ScriptedLLM(sequence(reply("We will refund you."), reply(FRESH)))

    async def check(output: ResponseOutput, deps: ResponseDependencies, batch: BatchMemory) -> None:
        assert await point_count(deps) == 1
        assert output.response_id is not None
        stored = await deps.store.retrieve(output.response_id)
        assert stored is not None and stored.generated_response == FRESH

    _run(llm, check=check)


def test_auto_approve_only_positive_passed_and_brand_allows() -> None:
    allow = BrandVoice(brand_name="ABC Cafe", auto_approve_positive=True)

    approved = _run(ScriptedLLM(sequence(reply(FRESH))), request(brand_voice=allow))
    default_off = _run(ScriptedLLM(sequence(reply(FRESH))))
    negative = _run(
        ScriptedLLM(sequence(reply(FRESH))),
        request(text="Food was cold", stars=2, sentiment=Sentiment.Negative, brand_voice=allow),
    )

    assert approved.auto_approved is True
    assert approved.approval_status == ApprovalStatus.Approved
    assert default_off.auto_approved is False
    assert default_off.approval_status == ApprovalStatus.Pending
    assert negative.auto_approved is False
    assert negative.approval_required is True
