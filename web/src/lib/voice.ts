import type { Catalogue, Language, Market } from './contracts'

function words(text: string) {
  return text.normalize('NFC').toLowerCase().match(/[\p{L}\p{M}\p{N}]+/gu) ?? []
}

export function matchTranscript(text: string, crops: Catalogue['crops'], markets: readonly Market[]) {
  const utterance = words(text)
  const includesName = (name: string) => {
    const tokens = words(name)
    return tokens.length > 0 && utterance.some((_, start) =>
      tokens.every((token, offset) => token === utterance[start + offset]))
  }
  function matches<T>(choices: readonly T[], labels: (choice: T) => string[]) {
    const ranked = choices.flatMap((choice) => {
      const exact = labels(choice).filter(includesName)
      return exact.length ? [{ choice, length: Math.max(...exact.map((name) => words(name).length)) }] : []
    }).sort((a, b) => b.length - a.length)
    return { choice: ranked[0]?.length === ranked[1]?.length ? undefined : ranked[0]?.choice, ambiguous: ranked.length > 1 && ranked[0]?.length === ranked[1]?.length }
  }
  const crop = matches(crops, ({ names, sourceLabel }) => [...Object.values(names), sourceLabel])
  const market = matches(markets, ({ names, sourceTuple, searchAliases = [] }) => [...Object.values(names), sourceTuple[2], ...searchAliases])
  return crop.ambiguous ? {} : { crop: crop.choice, market: market.choice }
}

type SpeechResult = { isFinal: boolean; 0: { transcript: string } }
type SpeechRecognizer = {
  lang: string
  interimResults: boolean
  onstart: (() => void) | null
  onresult: ((event: { results: ArrayLike<SpeechResult> }) => void) | null
  onerror: ((event: { error: string }) => void) | null
  onend: (() => void) | null
  start: () => void
  abort: () => void
}
type SpeechWindow = Window & { SpeechRecognition?: new () => SpeechRecognizer; webkitSpeechRecognition?: new () => SpeechRecognizer }
export type VoiceFailure = 'voiceUnsupported' | 'voiceDenied' | 'voiceFailed' | 'voiceNoMatch'

export function startRecognition(language: Language, callbacks: {
  listening: () => void
  result: (transcript: string, final: boolean) => void
  fallback: (reason: VoiceFailure) => void
}) {
  const speech = window as SpeechWindow
  const Constructor = speech.SpeechRecognition ?? speech.webkitSpeechRecognition
  if (!Constructor) {
    callbacks.fallback('voiceUnsupported')
    return
  }

  try {
    const recognition = new Constructor()
    let finished = false
    const fail = (reason: VoiceFailure) => {
      if (finished) return
      finished = true
      callbacks.fallback(reason)
    }
    recognition.lang = language === 'hi' ? 'hi-IN' : 'en-IN'
    recognition.interimResults = true
    recognition.onstart = callbacks.listening
    recognition.onresult = ({ results }) => {
      if (finished) return
      const parts = Array.from(results)
      const transcript = parts.map((part) => part[0].transcript).join(' ').trim()
      if (!transcript) return
      finished = parts.every(({ isFinal }) => isFinal)
      callbacks.result(transcript, finished)
    }
    recognition.onerror = ({ error }) => fail(['not-allowed', 'service-not-allowed', 'audio-capture'].includes(error) ? 'voiceDenied' : 'voiceFailed')
    recognition.onend = () => fail('voiceFailed')
    recognition.start()
    return () => {
      recognition.onstart = recognition.onresult = recognition.onerror = recognition.onend = null
      recognition.abort()
    }
  } catch {
    callbacks.fallback('voiceDenied')
    return undefined
  }
}
