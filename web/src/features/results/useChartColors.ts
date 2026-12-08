import { useEffect, useState } from 'react'
import { useTheme } from '@/app/theme/useTheme'

export interface ChartColors {
  positive: string
  negative: string
  neutral: string
  mixed: string
  border: string
  textMuted: string
}

const FALLBACK_COLORS: ChartColors = {
  positive: 'currentColor',
  negative: 'currentColor',
  neutral: 'currentColor',
  mixed: 'currentColor',
  border: 'currentColor',
  textMuted: 'currentColor',
}

function readCssVar(styles: CSSStyleDeclaration, name: string, fallback: string): string {
  const value = styles.getPropertyValue(name).trim()
  return value || fallback
}

function readChartColors(): ChartColors {
  if (typeof window === 'undefined' || typeof document === 'undefined') {
    return FALLBACK_COLORS
  }
  const styles = window.getComputedStyle(document.documentElement)
  return {
    positive: readCssVar(
      styles,
      '--chart-positive',
      readCssVar(styles, '--positive', FALLBACK_COLORS.positive),
    ),
    negative: readCssVar(
      styles,
      '--chart-negative',
      readCssVar(styles, '--negative', FALLBACK_COLORS.negative),
    ),
    neutral: readCssVar(
      styles,
      '--chart-neutral',
      readCssVar(styles, '--neutral', FALLBACK_COLORS.neutral),
    ),
    mixed: readCssVar(
      styles,
      '--chart-mixed',
      readCssVar(styles, '--mixed', FALLBACK_COLORS.mixed),
    ),
    // Charts render inside Card (.bg-surface), so prefer surface-scoped border and muted text tokens.
    border: readCssVar(
      styles,
      '--surface-border',
      readCssVar(styles, '--border', FALLBACK_COLORS.border),
    ),
    textMuted: readCssVar(
      styles,
      '--surface-text-muted',
      readCssVar(styles, '--text-muted', FALLBACK_COLORS.textMuted),
    ),
  }
}

export function useChartColors(): ChartColors {
  const { resolvedTheme } = useTheme()
  const [colors, setColors] = useState<ChartColors>(readChartColors)

  useEffect(() => {
    const frameId = window.requestAnimationFrame(() => {
      setColors(readChartColors())
    })
    return () => window.cancelAnimationFrame(frameId)
  }, [resolvedTheme])

  return colors
}
