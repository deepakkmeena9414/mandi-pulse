import { Fragment } from 'react'

export function Sep() {
  return <><span className="sep" aria-hidden="true" />{' '}</>
}

export function SeparatedText({ text }: { text: string }) {
  return text.split(' · ').map((part, index) =>
    <Fragment key={index}>{index > 0 && <Sep />}{part}</Fragment>)
}
