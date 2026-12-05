import { Link } from 'react-router-dom'

export function Brand({ footer = false }: { footer?: boolean }) {
  return (
    <Link className={`brand${footer ? ' brand--footer' : ''}`} to="/#home" aria-label="RaidFlow home">
      <span className="brand-mark" aria-hidden="true">
        <svg viewBox="0 0 24 24" fill="none">
          <path d="M7 7.5 16.8 16M7 16.5l9.8-9" />
          <circle cx="6" cy="6.5" r="2" />
          <circle cx="18" cy="17.5" r="2" />
          <circle cx="6" cy="17.5" r="2" />
          <circle cx="18" cy="6.5" r="2" />
        </svg>
      </span>
      <span className="brand-name">RAIDFLOW</span>
    </Link>
  )
}
