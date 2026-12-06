import { Fragment } from 'react'

export function Sep() {
  return <span className="sep"><span className="sep-mark" aria-hidden="true" />{' '}</span>
}

export function TextSep() {
  return <span className="sep">{' '}<span aria-hidden="true">·</span>{' '}</span>
}

export function SeparatedText({ text, literal = false, questionSuffix = '' }: {
  text: string; literal?: boolean; questionSuffix?: string
}) {
  const Separator = literal ? TextSep : Sep
  const parts = text.split(/\s*·\s*/)
  return parts.map((part, index) => {
    const lastWordStart = questionSuffix && index === parts.length - 1
      ? part.search(/\S+\s*$/)
      : -1
    return <Fragment key={index}>{index > 0 && <Separator />}
      {lastWordStart < 0 ? part : <>{part.slice(0, lastWordStart)}
        <span className="lot-question">{part.slice(lastWordStart).trimEnd()}{questionSuffix}</span>
      </>}
    </Fragment>
  })
}
