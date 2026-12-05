import { useEffect, useState, type ReactNode } from 'react'
import { Link, useLocation } from 'react-router-dom'
import { Brand } from './Brand'
import { Icon } from './Icon'

function ScrollToLocation() {
  const { pathname, hash } = useLocation()

  useEffect(() => {
    if (!hash) {
      window.scrollTo(0, 0)
      return
    }

    const frame = window.requestAnimationFrame(() => {
      document.getElementById(decodeURIComponent(hash.slice(1)))?.scrollIntoView({ behavior: 'smooth' })
    })

    return () => window.cancelAnimationFrame(frame)
  }, [pathname, hash])

  return null
}

function SiteHeader() {
  const [menuOpen, setMenuOpen] = useState(false)
  const closeMenu = () => setMenuOpen(false)

  return (
    <header className="site-header">
      <div className="nav-wrap">
        <Brand />
        <button
          className="menu-toggle"
          type="button"
          aria-label={menuOpen ? 'Close navigation menu' : 'Open navigation menu'}
          aria-expanded={menuOpen}
          aria-controls="primary-navigation"
          onClick={() => setMenuOpen((open) => !open)}
        >
          <Icon name={menuOpen ? 'close' : 'menu'} size={22} />
        </button>
        <nav id="primary-navigation" className={`main-nav${menuOpen ? ' main-nav--open' : ''}`} aria-label="Main navigation">
          <Link to="/#home" onClick={closeMenu}>Home</Link>
          <Link to="/#features" onClick={closeMenu}>Features</Link>
          <Link to="/workflow-builder" onClick={closeMenu}>Workflow Builder</Link>
          <Link to="/#how-it-works" onClick={closeMenu}>How It Works</Link>
          <Link to="/#about" onClick={closeMenu}>About</Link>
          <div className="mobile-nav-actions">
            <Link className="nav-login" to="/#footer" onClick={closeMenu}>Login</Link>
            <Link className="button button--primary button--small" to="/#get-started" onClick={closeMenu}>Get Started <Icon name="arrow" size={16} /></Link>
          </div>
        </nav>
        <div className="nav-actions">
          <Link className="nav-login" to="/#footer">Login</Link>
          <Link className="button button--primary button--small" to="/#get-started">Get Started <Icon name="arrow" size={16} /></Link>
        </div>
      </div>
    </header>
  )
}

function SiteFooter() {
  return (
    <footer className="site-footer section-wrap" id="footer">
      <div className="footer-main">
        <div className="footer-brand">
          <Brand footer />
          <p>Intelligent workflows, built for<br />clarity and continuity.</p>
        </div>
        <nav className="footer-links" aria-label="Footer navigation">
          <div>
            <span>EXPLORE</span>
            <Link to="/#home">Home</Link>
            <Link to="/#features">Features</Link>
            <Link to="/#how-it-works">How It Works</Link>
            <Link to="/#about">About</Link>
          </div>
        </nav>
      </div>
      <div className="footer-bottom">
        <span>© {new Date().getFullYear()} RaidFlow. All rights reserved.</span>
        <span><i /> Built for better runs</span>
      </div>
    </footer>
  )
}

export function SiteLayout({ children }: { children: ReactNode }) {
  return (
    <div className="site-shell">
      <div className="ambient ambient--top" aria-hidden="true" />
      <div className="cosmic-dust" aria-hidden="true" />
      <SiteHeader />
      <ScrollToLocation />
      <main className="main-content">{children}</main>
      <SiteFooter />
    </div>
  )
}
