import { readFileSync } from 'node:fs'
import { expect, it } from 'vitest'

const css = readFileSync(new URL('../src/styles.css', import.meta.url), 'utf8')
const darkStart = css.indexOf(':root[data-theme="dark"]')
const light = css.slice(0, darkStart)
const dark = css.slice(darkStart)

function luminance(hex: string) {
  return [1, 3, 5].reduce((sum, offset, index) => {
    const channel = parseInt(hex.slice(offset, offset + 2), 16) / 255
    return sum + [0.2126, 0.7152, 0.0722][index]! *
      (channel <= 0.04045 ? channel / 12.92 : ((channel + 0.055) / 1.055) ** 2.4)
  }, 0)
}

it.each(['light', 'dark'] as const)('keeps v10 text, comparison bars and focus colours legible in %s', (theme) => {
  function token(name: string): number {
    const match = new RegExp(`--${name}: ([^;]+);`)
    const value = (theme === 'dark' ? match.exec(dark)?.[1] : undefined) ?? match.exec(light)?.[1]
    expect(value, name).toBeDefined()
    return value!.startsWith('var(--') ? token(value!.slice(6, -1)) : luminance(value!)
  }
  function contrast(foreground: string, backgrounds: string[], minimum: number) {
    const first = token(foreground)
    for (const background of backgrounds) {
      const second = token(background)
      expect((Math.max(first, second) + 0.05) / (Math.min(first, second) + 0.05), `${foreground} / ${background}`).toBeGreaterThanOrEqual(minimum)
    }
  }
  const canvas = ['bg', 'ambient-sky', 'ambient-straw', 'furrow', 'card', 'sunk', 'neutral-hero']
  const sunrise = ['sun-high', 'sun-middle', 'sun-low', 'sun-band']
  contrast('ink', canvas, 4.5)
  contrast('ink2', canvas, 4.5)
  contrast('sun-ink', sunrise, 4.5)
  contrast('sun-muted', sunrise, 4.5)
  contrast('focus', [...canvas, ...sunrise], 3)
  contrast('on-action', ['action', 'action-hover'], 4.5)
  contrast('hd', ['h50'], 4.5)
  contrast('loss', ['error-fill'], 4.5)
  contrast('voice-ink', ['voice-fill', 'voice-hover'], 4.5)
  contrast('gd', ['g50', 'sun-track'], 3)
  contrast('sun-bar', ['sun-track'], 3)
})
