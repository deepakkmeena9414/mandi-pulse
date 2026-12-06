import { Fragment } from 'react'

export function Sep() {
  return <><span className="sep sep-mark" aria-hidden="true" />{' '}</>
}

export function TextSep() {
  return <span className="sep sep-text" aria-hidden="true">{' · '}</span>
}

export function SeparatedText({ text, literal = false }: { text: string; literal?: boolean }) {
  const Separator = literal ? TextSep : Sep
  return text.split(/\s*·\s*/).map((part, index) =>
    <Fragment key={index}>{index > 0 && <Separator />}{part}</Fragment>)
}
