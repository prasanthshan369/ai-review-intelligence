import type {
  Agent3Output,
  AttributeImportance,
  ReviewContext,
  RowStatus,
  Sentiment,
} from '@/shared/api/types'

export {
  highlightManySegments,
  highlightSegments,
  type HighlightSegment,
} from '@/features/results/evidenceHighlight'

export interface ReviewRow {
  review_id: string
  business_name: string
  star_rating: number | null
  review_text: string
  reviewer_name: string | null
  review_date: string | null
  status: RowStatus
  sentiment: Sentiment | null
  confidence: number | null
  attributeCount: number
  error: string | null
  result: Agent3Output
}

export interface SentimentCounts {
  Positive: number
  Negative: number
  Neutral: number
  Mixed: number
  succeeded: number
}

const SENTIMENT_KEYS: readonly Sentiment[] = ['Positive', 'Negative', 'Neutral', 'Mixed']

/** Count overall sentiments across rows with status "Success" and non-null analysis. */
export function sentimentCounts(
  results: readonly Agent3Output[] | null | undefined,
): SentimentCounts {
  const counts: SentimentCounts = {
    Positive: 0,
    Negative: 0,
    Neutral: 0,
    Mixed: 0,
    succeeded: 0,
  }
  if (!results?.length) {
    return counts
  }

  for (const item of results) {
    if (item.status !== 'Success' || !item.analysis) {
      continue
    }
    const sentiment = item.analysis.overall_sentiment
    if (SENTIMENT_KEYS.includes(sentiment)) {
      counts[sentiment] += 1
      counts.succeeded += 1
    }
  }
  return counts
}

/** Return sorted unique business names from attribute importance rows. */
export function businessNames(
  attributeImportance: readonly AttributeImportance[] | null | undefined,
): string[] {
  if (!attributeImportance?.length) {
    return []
  }
  const seen = new Set<string>()
  for (const item of attributeImportance) {
    const clean = item.business_name.trim()
    if (clean) {
      seen.add(clean)
    }
  }
  return Array.from(seen).sort((a, b) => a.localeCompare(b))
}

function filterByBusiness(
  items: readonly AttributeImportance[] | null | undefined,
  business?: string,
): AttributeImportance[] {
  if (!items?.length) {
    return []
  }
  const cleanBusiness = business?.trim()
  if (!cleanBusiness) {
    return [...items]
  }
  return items.filter((item) => item.business_name === cleanBusiness)
}

/** Sort attribute importance rows by importance desc, then mention_count desc, limited to N. */
export function topAttributes(
  attributeImportance: readonly AttributeImportance[] | null | undefined,
  business?: string,
  limit = 10,
): AttributeImportance[] {
  if (limit <= 0) {
    return []
  }
  const filtered = filterByBusiness(attributeImportance, business)
  if (filtered.length === 0) {
    return []
  }
  return filtered
    .sort((a, b) => {
      if (b.importance !== a.importance) {
        return b.importance - a.importance
      }
      if (b.mention_count !== a.mention_count) {
        return b.mention_count - a.mention_count
      }
      return a.attribute.localeCompare(b.attribute)
    })
    .slice(0, limit)
}

/** Filter recurring strength/issue rows by business and sort by mention_count desc, then importance desc. */
export function filterRecurringByBusiness(
  items: readonly AttributeImportance[] | null | undefined,
  business?: string,
): AttributeImportance[] {
  const filtered = filterByBusiness(items, business)
  if (filtered.length === 0) {
    return []
  }
  return filtered.sort((a, b) => {
    if (b.mention_count !== a.mention_count) {
      return b.mention_count - a.mention_count
    }
    if (b.importance !== a.importance) {
      return b.importance - a.importance
    }
    return a.attribute.localeCompare(b.attribute)
  })
}

/** Join Agent3Output results with ReviewContext metadata by review_id using safe fallbacks. */
export function buildReviewRows(
  results: readonly Agent3Output[] | null | undefined,
  reviews: readonly ReviewContext[] | null | undefined,
): ReviewRow[] {
  if (!results?.length) {
    return []
  }

  const reviewById = new Map<string, ReviewContext>()
  if (reviews?.length) {
    for (const review of reviews) {
      reviewById.set(review.review_id, review)
    }
  }

  return results.map((item) => {
    const context = reviewById.get(item.review_id)
    const analysis = item.status === 'Success' ? item.analysis : null

    return {
      review_id: item.review_id,
      business_name: context?.business_name ?? 'Unknown business',
      star_rating: context?.star_rating ?? null,
      review_text: context?.review_text ?? '',
      reviewer_name: context?.reviewer_name ?? null,
      review_date: context?.review_date ?? null,
      status: item.status,
      sentiment: analysis ? analysis.overall_sentiment : null,
      confidence: analysis ? analysis.overall_confidence : null,
      attributeCount: item.attributes?.length ?? 0,
      error: item.error ?? null,
      result: item,
    }
  })
}
