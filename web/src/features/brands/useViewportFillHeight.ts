import { useLayoutEffect, useRef, useState } from 'react'

const DESKTOP_QUERY = '(min-width: 1024px)'

/**
 * Desktop only: height that makes the element end exactly at the viewport bottom minus
 * `bottomGapPx`, so the page itself never scrolls and inner panels scroll instead. Measured
 * from the element's real top offset because the header height varies with its contents.
 */
export function useViewportFillHeight<T extends HTMLElement>(bottomGapPx: number) {
  const ref = useRef<T>(null)
  const [height, setHeight] = useState<number | undefined>(undefined)

  useLayoutEffect(() => {
    const media = window.matchMedia?.(DESKTOP_QUERY)
    function update() {
      const element = ref.current
      if (!element || !media?.matches) {
        setHeight(undefined)
        return
      }
      const top = element.getBoundingClientRect().top + window.scrollY
      setHeight(Math.max(0, window.innerHeight - top - bottomGapPx))
    }
    update()
    window.addEventListener('resize', update)
    media?.addEventListener('change', update)
    return () => {
      window.removeEventListener('resize', update)
      media?.removeEventListener('change', update)
    }
  }, [bottomGapPx])

  return { ref, height }
}
