import { useEffect, useRef, useState } from 'react'
import type { ReactNode } from 'react'
import { afterPaint } from '../lib/after-paint'

export function AfterPaint({ className, minWidth = 0, children }: {
  className?: string
  minWidth?: number
  children: ReactNode
}) {
  const slot = useRef<HTMLDivElement>(null)
  const [visible, setVisible] = useState(false)
  useEffect(() => {
    const node = slot.current!
    const wide = minWidth ? matchMedia(`(min-width: ${minWidth}px)`) : undefined
    let observer: IntersectionObserver | undefined
    const show = () => { if (!wide || wide.matches) setVisible(true) }
    const observe = () => {
      observer?.disconnect()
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
      observer?.disconnect()
      wide?.removeEventListener('change', observe)
    }
  }, [minWidth])
  return <div className={className} ref={slot}>{visible && children}</div>
}
