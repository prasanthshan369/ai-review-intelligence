export interface HighlightSegment {
  text: string
  match: boolean
}

interface NormalizedIndex {
  source: string
  normText: string
  starts: number[]
  ends: number[]
}

interface TextRange {
  start: number
  end: number
}

function buildNormalizedIndex(text: string): NormalizedIndex {
  const source = text.normalize('NFC')
  const normChars: string[] = []
  const starts: number[] = []
  const ends: number[] = []
  let inWhitespace = false

  for (let i = 0; i < source.length; ) {
    const cp = source.codePointAt(i) ?? 0
    const charLen = cp > 0xffff ? 2 : 1
    const ch = source.slice(i, i + charLen)

    if (/\s/.test(ch)) {
      if (normChars.length > 0 && !inWhitespace) {
        normChars.push(' ')
        starts.push(i)
        ends.push(i + charLen)
        inWhitespace = true
      } else if (inWhitespace && ends.length > 0) {
        ends[ends.length - 1] = i + charLen
      }
    } else {
      inWhitespace = false
      for (const lowerChar of ch.toLowerCase()) {
        normChars.push(lowerChar)
        starts.push(i)
        ends.push(i + charLen)
      }
    }
    i += charLen
  }

  if (normChars[normChars.length - 1] === ' ') {
    normChars.pop()
    starts.pop()
    ends.pop()
  }

  return {
    source,
    normText: normChars.join(''),
    starts,
    ends,
  }
}

function normalizeQuoteForSearch(quote: string): string {
  return quote.normalize('NFC').replace(/\s+/g, ' ').trim().toLowerCase()
}

function findQuoteRanges(index: NormalizedIndex, rawQuote: string): TextRange[] {
  const primary = normalizeQuoteForSearch(rawQuote)
  const stripped = normalizeQuoteForSearch(
    rawQuote.replace(/^["'`\u201c\u201d\u2018\u2019]+|["'`\u201c\u201d\u2018\u2019]+$/g, ''),
  )
  const candidates =
    primary && stripped && stripped !== primary ? [primary, stripped] : primary ? [primary] : []

  for (const needle of candidates) {
    if (!needle || !index.normText) {
      continue
    }
    const ranges: TextRange[] = []
    let cursor = 0
    while (cursor <= index.normText.length - needle.length) {
      const hit = index.normText.indexOf(needle, cursor)
      if (hit === -1) {
        break
      }
      const start = index.starts[hit]
      const end = index.ends[hit + needle.length - 1]
      if (start !== undefined && end !== undefined) {
        ranges.push({ start, end })
      }
      cursor = hit + needle.length
    }
    if (ranges.length > 0) {
      return ranges
    }
  }
  return []
}

function mergeRanges(ranges: readonly TextRange[]): TextRange[] {
  if (ranges.length <= 1) {
    return [...ranges]
  }
  const sorted = [...ranges].sort((a, b) => a.start - b.start || a.end - b.end)
  const merged: TextRange[] = [{ ...sorted[0] }]
  for (let i = 1; i < sorted.length; i += 1) {
    const next = sorted[i]
    const last = merged[merged.length - 1]
    if (next.start <= last.end) {
      last.end = Math.max(last.end, next.end)
    } else {
      merged.push({ ...next })
    }
  }
  return merged
}

/** Split text into matched and unmatched segments for one or more evidence quotes. */
export function highlightManySegments(
  text: string,
  quotes: readonly string[],
): HighlightSegment[] {
  if (!text) {
    return []
  }
  const index = buildNormalizedIndex(text)
  const allRanges: TextRange[] = []
  for (const quote of quotes) {
    if (quote && quote.trim()) {
      allRanges.push(...findQuoteRanges(index, quote))
    }
  }

  const merged = mergeRanges(allRanges)
  if (merged.length === 0) {
    return [{ text, match: false }]
  }

  const segments: HighlightSegment[] = []
  let cursor = 0
  for (const range of merged) {
    if (range.start > cursor) {
      segments.push({ text: index.source.slice(cursor, range.start), match: false })
    }
    segments.push({ text: index.source.slice(range.start, range.end), match: true })
    cursor = range.end
  }
  if (cursor < index.source.length) {
    segments.push({ text: index.source.slice(cursor), match: false })
  }
  return segments
}

/** Split text into highlighted segments for a single evidence quote (case- and whitespace-tolerant). */
export function highlightSegments(text: string, quote: string): HighlightSegment[] {
  return highlightManySegments(text, [quote])
}
