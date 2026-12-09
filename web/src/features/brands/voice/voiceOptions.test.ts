import { describe, expect, it } from 'vitest'
import {
  appendGuideline,
  buildExampleReply,
  similarityPresetFor,
  similaritySliderIndex,
} from '@/features/brands/voice/voiceOptions'

describe('similarity presets', () => {
  it('maps empty (backend default) and 0.85 to Balanced', () => {
    expect(similarityPresetFor('')?.label).toBe('Balanced')
    expect(similarityPresetFor('0.85')?.label).toBe('Balanced')
  })

  it('maps lower values to Strict and higher to Relaxed', () => {
    expect(similarityPresetFor('0.8')?.label).toBe('Strict')
    expect(similarityPresetFor('0.9')?.label).toBe('Relaxed')
  })

  it('treats other saved values as custom and places them on the nearest step', () => {
    expect(similarityPresetFor('0.78')).toBeNull()
    expect(similaritySliderIndex('0.78')).toBe(0)
    expect(similaritySliderIndex('0.95')).toBe(2)
    expect(similaritySliderIndex('')).toBe(1)
  })
})

describe('appendGuideline', () => {
  it('adds a suggestion on its own line once', () => {
    expect(appendGuideline('', 'Be brief.')).toBe('Be brief.')
    expect(appendGuideline('Be kind.\n', 'Be brief.')).toBe('Be kind.\nBe brief.')
    expect(appendGuideline('Be brief.', 'Be brief.')).toBe('Be brief.')
  })
})

describe('buildExampleReply', () => {
  it('uses the tone opener and first preferred word', () => {
    const reply = buildExampleReply('formal and courteous', ['hospitality'])
    expect(reply).toMatch(/^We sincerely appreciate your feedback!/)
    expect(reply).toContain('Our hospitality team')
  })

  it('falls back to the default opener for custom tones', () => {
    expect(buildExampleReply('pirate', [])).toMatch(/^Thank you so much/)
  })
})
