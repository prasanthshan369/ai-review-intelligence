"""Response uniqueness engine (PDF Agent 4 sections A and B, decision M1).

Three comparison scopes feed one `UniquenessResult`:
- brand: Qdrant history of the brand across all stores, excluding Rejected responses;
- store: the same history limited to the review's GBP Location ID, reported separately;
- batch: drafts accepted earlier in the current run (`BatchMemory`).

The attempt loop is not here: the Step 7 graph calls `check` -> `build_regeneration_feedback`
-> regenerate, up to RESPONSE_MAX_ATTEMPTS, then `pick_best` / `low_uniqueness_reason`.
"""

import logging
import math
from collections.abc import Iterable, Sequence

from pydantic import BaseModel, ConfigDict, Field

from core.agents.response_generator.vector_store import ResponseVectorStore
from core.embeddings import Embedder
from core.llm.errors import LLMResponseError
from core.schemas import (
    ApprovalStatus,
    BrandVoice,
    SimilarityHit,
    StoredResponse,
    UniquenessCheck,
    UniquenessResult,
)
from core.validation.evidence import normalize_for_match

logger = logging.getLogger(__name__)

# PDF Agent 4 section A ("conventional AI" replies) and B.7. Matched case/space-insensitively.
DEFAULT_GENERIC_PHRASES: tuple[str, ...] = (
    "thank you for your valuable feedback",
    "thank you for your wonderful feedback",
    "thank you for sharing your experience",
    "thank you for your feedback",
    "we appreciate your feedback",
)


class SimilarityMatch(BaseModel):
    """Best match in one scope, normalised across Qdrant hits and batch entries."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    response_id: str
    text: str
    similarity: float = Field(..., ge=0.0, le=1.0)


def cosine_similarity(a: Sequence[float], b: Sequence[float]) -> float:
    """Cosine similarity clamped to [0, 1], matching how Qdrant scores are reported."""
    if len(a) != len(b):
        raise ValueError(f"Vector lengths differ: {len(a)} vs {len(b)}")
    norm_a = math.sqrt(sum(x * x for x in a))
    norm_b = math.sqrt(sum(y * y for y in b))
    if norm_a == 0.0 or norm_b == 0.0:
        return 0.0
    dot = sum(x * y for x, y in zip(a, b, strict=True))
    return min(1.0, max(0.0, dot / (norm_a * norm_b)))


def find_generic_phrases(text: str, extra_phrases: Iterable[str] = ()) -> list[str]:
    """Return generic or brand-avoided phrases contained in `text` (PDF B.7).

    Matching is lexical after NFC + casefold + collapsed whitespace, so "Thank  YOU for your
    valuable feedback!" matches. `extra_phrases` is normally `BrandVoice.avoid_phrases`.
    """
    normalized_text = normalize_for_match(text)
    found: list[str] = []
    for phrase in (*DEFAULT_GENERIC_PHRASES, *extra_phrases):
        normalized_phrase = normalize_for_match(phrase)
        if normalized_phrase and normalized_phrase in normalized_text and phrase not in found:
            found.append(phrase)
    return found


class _BatchEntry(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    response_id: str
    review_id: str
    brand_name: str
    gbp_location_id: str | None
    vector: list[float]
    text: str


class BatchMemory:
    """Drafts accepted in the current run, compared in-process (the batch scope).

    Not concurrency-safe: a draft only sees drafts remembered before its check. The runner
    (Step 7) must process same-brand reviews sequentially, or two near-identical replies
    generated in parallel can both pass.
    """

    def __init__(self) -> None:
        self._entries: list[_BatchEntry] = []

    def __len__(self) -> int:
        return len(self._entries)

    def add(
        self,
        *,
        response_id: str,
        review_id: str,
        brand_name: str,
        gbp_location_id: str | None,
        vector: Sequence[float],
        text: str,
    ) -> None:
        self._entries.append(
            _BatchEntry(
                response_id=response_id,
                review_id=review_id,
                brand_name=brand_name,
                gbp_location_id=gbp_location_id,
                vector=list(vector),
                text=text,
            )
        )

    def max_similarity(
        self,
        vector: Sequence[float],
        *,
        brand_name: str,
        gbp_location_id: str | None,
        exclude_review_id: str | None = None,
    ) -> tuple[SimilarityMatch | None, SimilarityMatch | None]:
        """Return the best (brand-level, store-level) batch matches."""
        brand_best: SimilarityMatch | None = None
        store_best: SimilarityMatch | None = None
        for entry in self._entries:
            if entry.brand_name != brand_name or entry.review_id == exclude_review_id:
                continue
            match = SimilarityMatch(
                response_id=entry.response_id,
                text=entry.text,
                similarity=cosine_similarity(vector, entry.vector),
            )
            brand_best = _best(brand_best, match)
            if gbp_location_id and entry.gbp_location_id == gbp_location_id:
                store_best = _best(store_best, match)
        return brand_best, store_best


def build_uniqueness_result(
    brand_match: SimilarityMatch | None,
    store_match: SimilarityMatch | None,
    *,
    threshold: float,
) -> UniquenessResult:
    """Pure: turn the best brand and store matches into a `UniquenessResult`."""
    max_similarity = brand_match.similarity if brand_match else 0.0
    return UniquenessResult(
        max_similarity=max_similarity,
        store_max_similarity=store_match.similarity if store_match else 0.0,
        uniqueness_score=round(1.0 - max_similarity, 4),
        threshold=threshold,
        most_similar_response_id=brand_match.response_id if brand_match else None,
    )


class UniquenessChecker:
    """Embeds a draft once and scores it against brand, store and batch history."""

    def __init__(
        self, embedder: Embedder, store: ResponseVectorStore, default_threshold: float
    ) -> None:
        if embedder.dimensions != store.dimensions:
            raise ValueError(
                f"Embedder dimensions {embedder.dimensions} do not match "
                f"vector store dimensions {store.dimensions}"
            )
        if not 0.0 < default_threshold <= 1.0:
            raise ValueError("default_threshold must be in (0, 1]")
        self._embedder = embedder
        self._store = store
        self._default_threshold = default_threshold

    async def check(
        self,
        draft_text: str,
        *,
        review_id: str,
        brand_voice: BrandVoice,
        brand_name: str,
        gbp_location_id: str | None,
        batch: BatchMemory,
    ) -> UniquenessCheck:
        """Score `draft_text`. `LLMError` and `VectorStoreError` propagate to the caller."""
        vectors = await self._embedder.embed([draft_text])
        if len(vectors) != 1:
            raise LLMResponseError(f"Expected 1 embedding, got {len(vectors)}")
        vector = vectors[0]

        location = (gbp_location_id or "").strip()
        store_check_skipped = not location
        # The review's own earlier reply (re-run) must not count as its own history.
        brand_hits = await self._store.search_brand_history(
            vector, brand_name=brand_name, exclude_review_id=review_id
        )
        store_hits: list[SimilarityHit] = []
        if not store_check_skipped:
            store_hits = await self._store.search_store_history(
                vector, brand_name=brand_name, gbp_location_id=location, exclude_review_id=review_id
            )
        batch_brand, batch_store = batch.max_similarity(
            vector,
            brand_name=brand_name,
            gbp_location_id=location or None,
            exclude_review_id=review_id,
        )

        store_match = _best(_from_hit(store_hits), batch_store)
        # Store history is a subset of brand history, so including the store match keeps
        # store max <= brand max even if approximate (HNSW) server search missed a point.
        brand_match = _best(_from_hit(brand_hits), batch_brand, store_match)
        threshold = brand_voice.resolve_similarity_threshold(self._default_threshold)
        result = build_uniqueness_result(brand_match, store_match, threshold=threshold)

        check = UniquenessCheck(
            result=result,
            vector=vector,
            most_similar_text=brand_match.text if brand_match else None,
            generic_phrases=find_generic_phrases(draft_text, brand_voice.avoid_phrases),
            store_check_skipped=store_check_skipped,
        )
        logger.info(
            "Uniqueness check brand=%s max_similarity=%.4f store_max_similarity=%.4f "
            "store_check_skipped=%s threshold=%.2f generic_phrases=%d needs_regeneration=%s",
            brand_name,
            result.max_similarity,
            result.store_max_similarity,
            store_check_skipped,
            threshold,
            len(check.generic_phrases),
            check.needs_regeneration,
        )
        return check

    async def remember(
        self, stored: StoredResponse, vector: Sequence[float], batch: BatchMemory
    ) -> None:
        """Save an accepted draft as history at generation time (D4): Qdrant + batch memory."""
        if stored.approval_status != ApprovalStatus.Pending:
            raise ValueError("Responses are remembered at generation time, as Pending")
        await self._store.upsert(stored, vector)
        batch.add(
            response_id=str(stored.response_id),
            review_id=stored.review_id,
            brand_name=stored.brand_name,
            gbp_location_id=stored.gbp_location_id,
            vector=vector,
            text=stored.generated_response,
        )


def build_regeneration_feedback(check: UniquenessCheck) -> str:
    """Pure: tell the generator what to change (PDF B.6, B.8). Empty when nothing to fix."""
    if not check.needs_regeneration:
        return ""
    problems: list[str] = []
    if not check.result.is_unique and check.most_similar_text:
        problems.append(
            f'Your draft is too similar (similarity {check.result.max_similarity:.2f}, '
            f"limit {check.result.threshold:.2f}) to this earlier reply: "
            f'"{check.most_similar_text}".'
        )
    if check.generic_phrases:
        quoted = ", ".join(f'"{phrase}"' for phrase in check.generic_phrases)
        problems.append(f"Your draft uses generic phrasing that must be avoided: {quoted}.")
    problems.append(
        "Rewrite it with a different opening, a different sentence structure and different "
        "vocabulary. Respond to what this customer actually said, keep the brand's tone, and "
        "keep it natural, relevant and concise."
    )
    return " ".join(problems)


def pick_best(checks: Sequence[UniquenessCheck]) -> int:
    """Index of the attempt to keep: lowest max_similarity, then fewest generic phrases,
    then the earliest attempt."""
    if not checks:
        raise ValueError("pick_best needs at least one check")
    return min(
        range(len(checks)),
        key=lambda i: (checks[i].result.max_similarity, len(checks[i].generic_phrases), i),
    )


def low_uniqueness_reason(check: UniquenessCheck, *, attempts: int) -> str:
    """Manual-review reason for a kept draft that still fails after max attempts."""
    if attempts < 1:
        raise ValueError("attempts must be at least 1")
    if not check.needs_regeneration:
        raise ValueError("check does not have low uniqueness")
    reasons: list[str] = []
    if not check.result.is_unique:
        reasons.append(
            f"similarity {check.result.max_similarity:.2f} exceeds threshold "
            f"{check.result.threshold:.2f}"
        )
    if check.generic_phrases:
        reasons.append(f"generic phrasing ({', '.join(check.generic_phrases)})")
    return f"Low uniqueness: {' and '.join(reasons)} after {attempts} attempts"


def _from_hit(hits: Sequence[SimilarityHit]) -> SimilarityMatch | None:
    if not hits:
        return None
    hit = hits[0]
    return SimilarityMatch(
        response_id=str(hit.response.response_id),
        text=hit.response.generated_response,
        similarity=hit.similarity,
    )


def _best(*matches: SimilarityMatch | None) -> SimilarityMatch | None:
    """Most similar match; on ties the earliest argument wins."""
    best: SimilarityMatch | None = None
    for match in matches:
        if match is not None and (best is None or match.similarity > best.similarity):
            best = match
    return best
