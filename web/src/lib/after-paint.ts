/** Start optional work in a task after the comparison has had two rendering opportunities. */
export function afterPaint(start: () => void) {
  let second = 0
  let task = 0
  const first = requestAnimationFrame(() => {
    second = requestAnimationFrame(() => { task = window.setTimeout(start, 0) })
  })
  return () => {
    cancelAnimationFrame(first)
    cancelAnimationFrame(second)
    window.clearTimeout(task)
  }
}

/** A mounted card may still be hidden while its surrounding view settles. */
export function afterComparisonPaint(card: HTMLElement, ready: () => void) {
  let cancel = afterPaint(check)
  function check() {
    if (!card.isConnected) return
    if (card.getClientRects().length) ready()
    else cancel = afterPaint(check)
  }
  return () => cancel()
}

/** Give visible optional work an idle turn, with a bounded fallback on older browsers. */
export function whenIdle(start: () => void) {
  if (window.requestIdleCallback) {
    const handle = window.requestIdleCallback(start)
    return () => window.cancelIdleCallback(handle)
  }
  const timer = window.setTimeout(start, 120)
  return () => window.clearTimeout(timer)
}
