// @vitest-environment jsdom
import { act } from 'react'
import { createRoot } from 'react-dom/client'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import { en } from '../i18n/en'
import { Splash } from './Splash'

const host = document.createElement('div')
let root: ReturnType<typeof createRoot>

beforeEach(() => {
  root = createRoot(host)
  vi.stubGlobal('IS_REACT_ACT_ENVIRONMENT', true)
  vi.useFakeTimers()
})
afterEach(() => {
  act(() => root.unmount())
  vi.useRealTimers()
  vi.unstubAllGlobals()
})

function motion(reduced: boolean) {
  vi.stubGlobal('matchMedia', () => ({ matches: reduced, addEventListener() {}, removeEventListener() {} }))
}

function render(loading: boolean) {
  act(() => root.render(<Splash t={en} loading={loading} />))
}

it('waits for a warm cache, shows on a cold load, and stops at the cap', () => {
  motion(false)
  render(true)
  act(() => vi.advanceTimersByTime(100))
  render(false)
  act(() => vi.advanceTimersByTime(500))
  expect(host.querySelector('.splash')).toBeNull()
  render(true)
  act(() => vi.advanceTimersByTime(140))
  expect(host.querySelector('.splash .arch')).toBeTruthy()
  act(() => vi.advanceTimersByTime(1460))
  expect(host.querySelector('.splash')).toBeNull()
})

it('never shows the splash with reduced motion', () => {
  motion(true)
  render(true)
  act(() => vi.advanceTimersByTime(700))
  expect(host.querySelector('.splash')).toBeNull()
})
