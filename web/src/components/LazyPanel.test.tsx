// @vitest-environment jsdom
import { act, lazy } from 'react'
import { createRoot } from 'react-dom/client'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { en } from '../i18n/en'
import { LazyPanel } from './LazyPanel'

describe('lazy comparison panels', () => {
  let host: HTMLDivElement
  let root: ReturnType<typeof createRoot>

  beforeEach(() => {
    vi.stubGlobal('IS_REACT_ACT_ENVIRONMENT', true)
    host = document.createElement('div')
    document.body.append(host)
    root = createRoot(host, { onCaughtError: () => {} })
  })

  afterEach(() => {
    act(() => root.unmount())
    host.remove()
    vi.unstubAllGlobals()
  })

  it.each([false, true])('contains a rejected import and lets the farmer return (sheet=%s)', async (sheet) => {
    const Panel = lazy(() => Promise.reject(new Error('Chunk failed to download')))
    const onError = vi.fn()
    const back = vi.fn(() => root.render(<p>Saved comparison</p>))
    await act(async () => root.render(<>
      <p>Mandi Pulse</p>
      <LazyPanel t={en} sheet={sheet} back={back} onError={onError}><Panel /></LazyPanel>
    </>))
    const fallback = host.querySelector(sheet ? 'dialog[open]' : '[role=alert]')!
    expect(fallback.querySelector('h1')?.textContent).toBe(en.screenError)
    expect(document.activeElement).toBe(fallback.querySelector('h1'))
    expect(onError).toHaveBeenCalledOnce()
    expect(host.textContent).toContain('Mandi Pulse')
    const buttons = [...fallback.querySelectorAll('button')]
    expect(buttons.some((button) => button.textContent === en.reloadToRetry)).toBe(true)
    act(() => buttons.find((button) => button.textContent === en.backToSaved)!.click())
    expect(back).toHaveBeenCalledOnce()
    expect(host.textContent).toBe('Saved comparison')
  })
})
