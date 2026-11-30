import './VoiceOverlay.css'
import { Sep, SeparatedText } from './Sep'
import { useEffect, useRef } from 'react'
import type { CSSProperties } from 'react'
import { Mic, X } from 'lucide-react'
import type { Messages } from '../i18n/en'
import type { Language } from '../lib/contracts'

export type VoiceState = { transcript: string; phase: 'starting' | 'listening' | 'ready' }

export function VoiceOverlay({ state, match, terms, language, t, close, choose, fallback }: {
  state: VoiceState; match: string; terms: string[]; language: Language; t: Messages
  close: () => void; choose: () => void; fallback: () => void
}) {
  const dialog = useRef<HTMLDialogElement>(null)
  const confirm = useRef<HTMLButtonElement>(null)
  useEffect(() => { dialog.current?.showModal() }, [])
  useEffect(() => { if (state.phase === 'ready') confirm.current?.focus() }, [state.phase])
  const status = state.phase === 'starting' ? t.voiceStarting : state.phase === 'ready' ? t.voiceReady : t.voiceListening
  const normalized = terms.map((term) => term.normalize('NFC').toLowerCase())
  const transcript = state.transcript.normalize('NFC')
  const phrases = transcript.match(/[^\p{L}\p{M}\p{N}]+|[\p{L}\p{M}\p{N}]+/gu) ?? []
  const termWords = new Set(normalized.flatMap((term) => term.split(/\s+/)))
  return <dialog className="voice-overlay" ref={dialog} aria-labelledby="voice-title" onCancel={(event) => { event.preventDefault(); close() }}>
    <div className="voice-content" data-phase={state.phase}>
      <button className="icon-button voice-close" onClick={close} autoFocus aria-label={t.close}><X size={22} aria-hidden="true" /></button>
      <h2 id="voice-title" className="sr-only">{t.voiceTitle}</h2>
      <p className="voice-status" role="status"><i aria-hidden="true" /><span>{status}<Sep />{language === 'hi' ? t.hindi : t.english}</span></p>
      <p className="voice-transcript">{state.transcript ? <q>{phrases.map((part, index) =>
        termWords.has(part.toLowerCase()) ? <em key={index}>{part}</em> : part)}</q> : t.voiceHint}</p>
      <div className="voice-orb" aria-hidden="true"><i /><i /><i /><span><Mic size={42} /></span></div>
      <div className="voice-wave" aria-hidden="true">{[15, 33, 46, 32, 46, 50, 36, 23, 39, 20, 14].map((height, index) =>
        <i key={index} style={{ '--wave-height': `${height}px`, '--delay': `${index * 80}ms` } as CSSProperties} />)}</div>
      {state.phase === 'ready' ? <div className="voice-answer">
        <p><SeparatedText text={match} /></p>
        <button ref={confirm} className="button primary" onClick={choose}>{t.voiceConfirm}</button>
        <button className="button" onClick={fallback}>{t.voiceChooseCrop}</button>
      </div> : <div className="voice-help">
        <p>{t.voicePrivacy}</p>
        <button className="button" onClick={fallback}>{t.voiceChooseCrop}</button>
      </div>}
    </div>
  </dialog>
}
