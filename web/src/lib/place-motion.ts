const scrollRange = 360

export function observePlaceMotion(viewport: HTMLElement, band: HTMLElement) {
  if (typeof matchMedia !== 'function') return
  const reduced = matchMedia('(prefers-reduced-motion: reduce)')
  const fine = matchMedia('(hover: hover) and (pointer: fine)')
  const nativeScroll = typeof CSS !== 'undefined' && CSS.supports('animation-timeline: scroll(root block)')
    && CSS.supports('animation-range: 0px 360px')

  let frame: number | undefined
  let pointer: PointerEvent | undefined
  const clamp = (value: number) => Math.max(-1, Math.min(1, value))
  const clearTilt = () => {
    pointer = undefined
    viewport.style.removeProperty('--place-tilt-x')
    viewport.style.removeProperty('--place-tilt-y')
  }
  const update = () => {
    frame = undefined
    if (!nativeScroll) viewport.style.setProperty('--place-scroll', String(Math.max(0, clamp(window.scrollY / scrollRange))))
    if (pointer) {
      const box = band.getBoundingClientRect()
      if (!box.width || !box.height) return
      const x = clamp((pointer.clientX - box.left) / box.width * 2 - 1)
      const y = clamp((pointer.clientY - box.top) / box.height * 2 - 1)
      viewport.style.setProperty('--place-tilt-x', `${-2 * y}deg`)
      viewport.style.setProperty('--place-tilt-y', `${2 * x}deg`)
      pointer = undefined
    }
  }
  const schedule = () => { frame ??= requestAnimationFrame(update) }
  const tilt = (event: PointerEvent) => {
    if (event.pointerType === 'touch') return
    pointer = event
    schedule()
  }
  const stop = () => {
    window.removeEventListener('scroll', schedule)
    band.removeEventListener('pointermove', tilt)
    band.removeEventListener('pointerleave', clearTilt)
    band.removeEventListener('pointercancel', clearTilt)
    if (frame !== undefined) cancelAnimationFrame(frame)
    frame = undefined
    clearTilt()
    viewport.style.removeProperty('--place-scroll')
  }
  const listen = () => {
    stop()
    if (reduced.matches) return
    if (fine.matches) {
      band.addEventListener('pointermove', tilt, { passive: true })
      band.addEventListener('pointerleave', clearTilt)
      band.addEventListener('pointercancel', clearTilt)
    }
    if (!nativeScroll) {
      window.addEventListener('scroll', schedule, { passive: true })
      if (window.scrollY) schedule()
    }
  }
  listen()
  reduced.addEventListener('change', listen)
  fine.addEventListener('change', listen)
  return () => {
    stop()
    reduced.removeEventListener('change', listen)
    fine.removeEventListener('change', listen)
  }
}
