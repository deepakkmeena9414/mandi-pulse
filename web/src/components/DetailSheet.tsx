import { useEffect, useId, useRef } from 'react'
import type { ReactNode } from 'react'
import { X } from 'lucide-react'
import type { WelcomeMessages as Messages } from '../i18n/welcome'

export function DetailSheet({ title, subtitle, onClose, t, children, catalogueTitle = false }: {
  title: string; catalogueTitle?: boolean; subtitle?: ReactNode; onClose: () => void; t: Messages; children: ReactNode
}) {
  const dialog = useRef<HTMLDialogElement>(null)
  const heading = useRef<HTMLHeadingElement>(null)
  const titleId = useId()
  useEffect(() => {
    const sheet = dialog.current
    if (!sheet) return
    const previous = document.activeElement
    if (sheet.showModal) sheet.showModal()
    else sheet.open = true
    heading.current?.focus({ preventScroll: true })
    return () => {
      if (sheet.close) sheet.close()
      else sheet.open = false
      const restoreFocus = previous instanceof HTMLElement && previous !== document.body && previous.isConnected
        ? previous : document.querySelector<HTMLElement>('#content h1')
      restoreFocus?.focus({ preventScroll: true })
    }
  }, [])
  return <dialog ref={dialog} className="detail-sheet" aria-labelledby={titleId}
    onCancel={(event) => { event.preventDefault(); onClose() }}
    onClick={(event) => {
      if (event.target !== event.currentTarget) return
      const rect = event.currentTarget.getBoundingClientRect()
      if (event.clientY < rect.top || event.clientY > rect.bottom || event.clientX < rect.left || event.clientX > rect.right) onClose()
    }}>
    <article className="detail-content">
      <div className="sheet-grab" aria-hidden="true" />
      <header className="detail-heading">
        <button className="icon-button detail-close" onClick={onClose} aria-label={t.close}><X size={21} aria-hidden="true" /></button>
        <h1 className={catalogueTitle ? "catalogue-heading" : undefined} ref={heading} tabIndex={-1} id={titleId}>{title}</h1>
        {subtitle && <p className="meta">{subtitle}</p>}
      </header>
      {children}
    </article>
  </dialog>
}

