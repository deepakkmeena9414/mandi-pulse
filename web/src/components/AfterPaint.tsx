import { useEffect, useRef, useState } from 'react'
import type { ReactNode } from 'react'
import { afterPaint, whenIdle } from '../lib/after-paint'

export function AfterPaint({ className, minWidth = 0, idle = false, enabled = true, children }: {
  className?: string
  minWidth?: number
  idle?: boolean
  enabled?: boolean
  children: ReactNode
}) {
  const slot = useRef<HTMLDivElement>(null)
  const [visible, setVisible] = useState(false)
  useEffect(() => {
    if (!enabled) return
    const node = slot.current!
    const wide = minWidth ? matchMedia(`(min-width: ${minWidth}px)`) : undefined
    let observer: IntersectionObserver | undefined
    let cancelIdle: (() => void) | undefined
    const reveal = () => { if (!wide || wide.matches) setVisible(true) }
    const show = () => {
      cancelIdle?.()
      if (idle) cancelIdle = whenIdle(reveal)
      else reveal()
    }
    const observe = () => {
      observer?.disconnect()
      cancelIdle?.()
      if (wide && !wide.matches) { setVisible(false); return }
      if (typeof IntersectionObserver === 'undefined') { show(); return }
      observer = new IntersectionObserver(([entry]) => {
        if (!entry?.isIntersecting) return
        observer?.disconnect()
        show()
      }, { rootMargin: '96px' })
      observer.observe(node)
    }
    const cancel = afterPaint(() => {
      observe()
      wide?.addEventListener('change', observe)
    })
    return () => {
      cancel()
      cancelIdle?.()
      observer?.disconnect()
      wide?.removeEventListener('change', observe)
    }
  }, [enabled, minWidth, idle])
  return <div className={className} ref={slot}>{enabled && visible && children}</div>
}
