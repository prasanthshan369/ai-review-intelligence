import { describe, expect, it } from 'vitest'
import {
  buildReviewRows,
  filterRecurringByBusiness,
  sentimentCounts,
  topAttributes,
} from '@/features/results/selectors'
import type { Agent3Output, AttributeImportance, ReviewContext } from '@/shared/api/types'

function makeAnalysis(sentiment: 'Positive' | 'Negative' | 'Neutral' | 'Mixed') {
  return {
    overall_sentiment: sentiment,
    overall_confidence: 0.9,
    customer_experience: 'Experience summary',
    key_topics: ['food'],
    positive_aspects: [],
    negative_aspects: [],
    complaint_categories: [],
    customer_intent: 'Feedback',
    ai_analysis: 'Analysis summary',
  }
}

describe('sentimentCounts', () => {
  it('counts sentiments only across Success rows with non-null analysis', () => {
    const results: Agent3Output[] = [
      { review_id: 'R1', status: 'Success', analysis: makeAnalysis('Positive'), processing_date: '2026-12-07T00:00:00Z' },
      { review_id: 'R2', status: 'Success', analysis: makeAnalysis('Negative'), processing_date: '2026-12-07T00:00:00Z' },
      { review_id: 'R3', status: 'Success', analysis: makeAnalysis('Mixed'), processing_date: '2026-12-07T00:00:00Z' },
      { review_id: 'R4', status: 'Failed', analysis: null, error: 'Timeout', processing_date: '2026-12-07T00:00:00Z' },
    ]

    expect(sentimentCounts(results)).toEqual({
      Positive: 1,
      Negative: 1,
      Neutral: 0,
      Mixed: 1,
      succeeded: 3,
    })
    expect(sentimentCounts(null)).toEqual({
      Positive: 0,
      Negative: 0,
      Neutral: 0,
      Mixed: 0,
      succeeded: 0,
    })
  })
})

describe('topAttributes and filterRecurringByBusiness', () => {
  const items: AttributeImportance[] = [
    {
      business_name: 'Cafe North',
      attribute_id: 'ambience',
      attribute: 'Ambience',
      mention_count: 2,
      positive_count: 2,
      negative_count: 0,
      neutral_count: 0,
      mixed_count: 0,
      importance: 0.5,
    },
    {
      business_name: 'Cafe North',
      attribute_id: 'wait_time',
      attribute: 'Wait Time',
      mention_count: 4,
      positive_count: 0,
      negative_count: 4,
      neutral_count: 0,
      mixed_count: 0,
      importance: 0.5,
    },
    {
      business_name: 'Cafe South',
      attribute_id: 'coffee',
      attribute: 'Coffee Quality',
      mention_count: 3,
      positive_count: 3,
      negative_count: 0,
      neutral_count: 0,
      mixed_count: 0,
      importance: 0.9,
    },
  ]

  it('sorts by importance desc then mention_count desc and filters by business', () => {
    expect(topAttributes(items).map((item) => item.attribute)).toEqual([
      'Coffee Quality',
      'Wait Time',
      'Ambience',
    ])
    expect(topAttributes(items, 'Cafe North', 1).map((item) => item.attribute)).toEqual([
      'Wait Time',
    ])
    expect(topAttributes(items, 'Unknown Store')).toEqual([])
  })

  it('filters recurring lists safely by business', () => {
    expect(filterRecurringByBusiness(items, 'Cafe North').map((i) => i.attribute_id)).toEqual([
      'wait_time',
      'ambience',
    ])
    expect(filterRecurringByBusiness(items, 'Missing')).toEqual([])
  })
})

describe('buildReviewRows', () => {
  it('joins results and review contexts by review_id with safe fallbacks for missing context', () => {
    const results: Agent3Output[] = [
      {
        review_id: 'R1',
        status: 'Success',
        analysis: makeAnalysis('Positive'),
        attributes: [
          {
            attribute_id: 'food',
            attribute: 'Food',
            attribute_category: 'Restaurant / Hotel',
            sentiment: 'Positive',
            confidence: 0.95,
            customer_feedback: 'Tasty',
            evidence: 'Great food',
            is_new: false,
          },
        ],
        processing_date: '2026-12-07T00:00:00Z',
      },
      {
        review_id: 'R2',
        status: 'Failed',
        analysis: null,
        error: 'LLMServerError',
        processing_date: '2026-12-07T00:00:00Z',
      },
    ]
    const reviews: ReviewContext[] = [
      {
        review_id: 'R1',
        business_name: 'Cafe North',
        star_rating: 5,
        review_text: 'Great food!',
      },
    ]

    const rows = buildReviewRows(results, reviews)
    expect(rows).toHaveLength(2)
    expect(rows[0]).toMatchObject({
      review_id: 'R1',
      business_name: 'Cafe North',
      star_rating: 5,
      review_text: 'Great food!',
      sentiment: 'Positive',
      confidence: 0.9,
      attributeCount: 1,
    })
    expect(rows[1]).toMatchObject({
      review_id: 'R2',
      business_name: 'Unknown business',
      star_rating: null,
      review_text: '',
      sentiment: null,
      confidence: null,
      error: 'LLMServerError',
    })
  })
})
