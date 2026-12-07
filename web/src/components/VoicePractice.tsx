import { useEffect, useRef, useState } from 'react'
import { Mic } from 'lucide-react'
import type { Language } from '../lib/contracts'
import type { ComparisonMessages } from '../i18n/en-comparison'
import { DetailSheet } from './DetailSheet'
import './VoiceOverlay.css'

export default function VoicePractice({ language, crop, t, close, manual }: {
  language: Language; crop: string; t: ComparisonMessages; close: () => void; manual: () => void
}) {
  const [phase, setPhase] = useState<'start' | 'listening' | 'ready'>('start')
  const hi = language === 'hi'
  const next = useRef<HTMLButtonElement>(null)
  useEffect(() => { if (phase !== 'start') next.current?.focus() }, [phase])
  return <DetailSheet title={t.speak} onClose={close} t={t}>
    <div className="voice-practice stack compact">
      <Mic size={36} aria-hidden="true" />
      <p>{hi ? 'यह अभ्यास है। माइक्रोफ़ोन बंद है।' : 'This is practice. The microphone is off.'}</p>
      {phase === 'start' && <button className="button primary" onClick={() => setPhase('listening')}>
        {hi ? 'अभ्यास शुरू करें' : 'Start practice'}
      </button>}
      {phase === 'listening' && <>
        <p role="status">{hi ? 'जी, बोलिए · सुनने का अभ्यास' : 'Go ahead, I’m listening · practice'}</p>
        <svg className="practice-wave" width="128" height="32" viewBox="0 0 128 32" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" aria-hidden="true">
          <path d="M8 14v4m8-7v10m8-15v20m8-12v4m8-9v14m8-20v26m8-23v20m8-23v26m8-17v8m8-15v22m8-17v12m8-9v6m8-12v18m8-13v8m8-6v4" />
        </svg>
        <button className="button primary" ref={next} onClick={() => setPhase('ready')}>
          {hi ? 'नमूने का सवाल देखें' : 'Show sample phrase'}
        </button>
      </>}
      {phase === 'ready' && <>
        <p role="status"><q>{hi ? `${crop} का भाव कहाँ अच्छा है?` : `Where is the price for ${crop} higher?`}</q></p>
        <button className="button primary" ref={next} onClick={close}>{hi ? 'तुलना देखें' : 'See comparison'}</button>
      </>}
      <button className="button" onClick={manual}>{t.chooseCrop}</button>
      <button className="button" onClick={close}>{hi ? 'रद्द करें' : 'Cancel'}</button>
    </div>
  </DetailSheet>
}
