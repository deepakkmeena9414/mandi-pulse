import type { Messages } from '../i18n/en'

export function Logo({ t, splash = false }: { t: Messages; splash?: boolean }) {
  return (
    <div className={splash ? 'logo splash-logo' : 'logo'}>
      <svg width={splash ? 104 : 42} height={splash ? 104 : 42} viewBox="0 0 64 64" aria-hidden="true">
        {!splash && <rect width="64" height="64" rx="18" fill="#00A859" />}
        <path className="arch" d="M14 47V30c0-9.9 8.1-18 18-18s18 8.1 18 18v17" fill="none" stroke="#fff" strokeWidth="4.6" strokeLinecap="round" />
        <path className="pulse" d="M8 37h11.5l4.2-8 6.3 14 5.2-10.5 3.3 4.5H54" fill="none" stroke="#FFC93D" strokeWidth="4.6" strokeLinecap="round" strokeLinejoin="round" />
        <circle className="logo-dot" cx="55" cy="37" r="3.8" fill="#FFC93D" />
      </svg>
      <div><b>{t.brand}</b><small>{t.tagline}</small></div>
    </div>
  )
}
