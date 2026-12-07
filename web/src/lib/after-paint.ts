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
