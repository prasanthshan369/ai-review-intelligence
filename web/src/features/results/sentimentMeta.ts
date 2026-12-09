import type { Sentiment } from '@/shared/api/types'
import type { BadgeVariant } from '@/shared/ui/Badge'

export type SentimentColorKey = 'positive' | 'negative' | 'neutral' | 'mixed'

export const SENTIMENT_META: ReadonlyArray<{
  name: Sentiment
  colorKey: SentimentColorKey
  badgeVariant: BadgeVariant
  /** Text colour from the same theme token as the badge, readable on cards in both themes. */
  textClass: string
}> = [
  { name: 'Positive', colorKey: 'positive', badgeVariant: 'positive', textClass: 'text-positive' },
  { name: 'Negative', colorKey: 'negative', badgeVariant: 'negative', textClass: 'text-negative' },
  { name: 'Neutral', colorKey: 'neutral', badgeVariant: 'neutral', textClass: 'text-neutral' },
  { name: 'Mixed', colorKey: 'mixed', badgeVariant: 'mixed', textClass: 'text-mixed' },
]

export const SENTIMENT_BADGE_VARIANTS = Object.fromEntries(
  SENTIMENT_META.map((item) => [item.name, item.badgeVariant]),
) as Record<Sentiment, BadgeVariant>
