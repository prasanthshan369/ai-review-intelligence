import type { ResponseItem } from '@/shared/api/types'

/** Test-only builder for a Success, Pending, Passed response item. */
export function makeResponse(overrides: Partial<ResponseItem> = {}): ResponseItem {
  const reviewId = overrides.review_id ?? 'R201'
  return {
    id: 'resp-1',
    review_id: reviewId,
    business_name: 'ABC Cafe - Anna Nagar',
    review_sentiment: 'Positive',
    status: 'Success',
    response_id: overrides.id ?? 'resp-1',
    reply: {
      generated_response: 'Our team loved hearing that the staff made your evening special.',
      response_language: 'en',
      contextual_relevance: 0.9,
      approval_required: false,
      manual_review_reason: null,
    },
    uniqueness: {
      max_similarity: 0.2,
      store_max_similarity: 0.1,
      uniqueness_score: 0.8,
      threshold: 0.85,
      most_similar_response_id: null,
    },
    store_check_skipped: false,
    attempts: 1,
    guardrail_status: 'Passed',
    guardrail_findings: [],
    approval_required: false,
    manual_review_reasons: [],
    approval_status: 'Pending',
    auto_approved: false,
    low_uniqueness: false,
    publishing_status: 'Pending',
    published_at: null,
    published_reply_id: null,
    error_details: null,
    edited: false,
    reviewed_at: null,
    rejection_reason: null,
    processing_date: '2026-12-08T09:00:00Z',
    review: {
      review_id: reviewId,
      business_name: 'ABC Cafe - Anna Nagar',
      star_rating: 5,
      review_text: 'Good Staff',
      reviewer_name: 'Divya',
      review_date: null,
    },
    ...overrides,
    version: overrides.version ?? 1,
    is_current: overrides.is_current ?? true,
  }
}
