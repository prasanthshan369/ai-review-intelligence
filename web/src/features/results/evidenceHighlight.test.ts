import { describe, expect, it } from 'vitest'
import { highlightManySegments, highlightSegments } from '@/features/results/evidenceHighlight'

describe('highlightSegments', () => {
  it('matches case-insensitively and tolerates collapsed whitespace', () => {
    const text = 'Food was fresh,  but\n  Wait   Time was 25 minutes.'
    expect(highlightSegments(text, 'wait time was 25 minutes')).toEqual([
      { text: 'Food was fresh,  but\n  ', match: false },
      { text: 'Wait   Time was 25 minutes', match: true },
      { text: '.', match: false },
    ])
  })

  it('handles quote at start, quote at end, no match, and empty quote', () => {
    expect(highlightSegments('Great staff today', 'great staff')).toEqual([
      { text: 'Great staff', match: true },
      { text: ' today', match: false },
    ])
    expect(highlightSegments('We loved the coffee', 'the coffee')).toEqual([
      { text: 'We loved ', match: false },
      { text: 'the coffee', match: true },
    ])
    expect(highlightSegments('Nice place', 'bad parking')).toEqual([
      { text: 'Nice place', match: false },
    ])
    expect(highlightSegments('Nice place', '   ')).toEqual([
      { text: 'Nice place', match: false },
    ])
  })
})

describe('highlightManySegments', () => {
  it('merges overlapping quotes and highlights multiple separate quotes', () => {
    const text = 'Great coffee and friendly staff.'
    expect(highlightManySegments(text, ['Great coffee', 'coffee and', 'friendly staff'])).toEqual([
      { text: 'Great coffee and', match: true },
      { text: ' ', match: false },
      { text: 'friendly staff', match: true },
      { text: '.', match: false },
    ])
  })

  it('strips wrapping quotation marks when matching quotes', () => {
    expect(highlightManySegments('Food was great.', ['“Food was great”'])).toEqual([
      { text: 'Food was great', match: true },
      { text: '.', match: false },
    ])
  })
})
