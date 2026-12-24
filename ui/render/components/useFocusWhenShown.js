import { useEffect } from 'react'

export function useFocusWhenShown(ref, active) {
  useEffect(() => {
    if (!active) return undefined
    let raf = 0
    let tries = 20
    const focus = () => {
      const el = ref.current
      if (!el) return
      el.focus()
      if (document.activeElement === el) el.select()
      else if (--tries > 0) raf = requestAnimationFrame(focus)
    }
    focus()
    return () => cancelAnimationFrame(raf)
  }, [active])
}
