import { Link, Navigate, useParams } from 'react-router-dom'
import { Icon } from '../components/Icon'
import { features } from '../data/features'

function FeaturePreview({ feature }: { feature: (typeof features)[number] }) {
  return (
    <div className={`detail-visual detail-visual--${feature.accent}`} aria-label={`${feature.title} interface preview`}>
      <div className="detail-visual-stars" aria-hidden="true" />
      <div className="preview-panel">
        <div className="preview-toolbar">
          <span className="preview-brand"><i /> RAIDFLOW <b>/</b> {feature.previewLabel}</span>
          <span className="preview-status"><i /> READY</span>
        </div>
        <div className="preview-heading">
          <span className="preview-feature-icon"><Icon name={feature.icon} size={18} /></span>
          <div><small>WORKSPACE PREVIEW</small><strong>{feature.previewTitle}</strong></div>
          <span className="preview-more">•••</span>
        </div>
        <div className="preview-items">
          {feature.previewItems.map((item, index) => (
            <div className={`preview-item preview-item--${item.state}`} key={item.title}>
              <span className="preview-item-index">
                {item.state === 'complete' ? <Icon name="check" size={12} /> : String(index + 1).padStart(2, '0')}
              </span>
              <span className="preview-item-copy"><strong>{item.title}</strong><small>{item.detail}</small></span>
              {item.state === 'active' && <span className="preview-pulse" />}
            </div>
          ))}
        </div>
        <div className="preview-footer">
          <span><i /> {feature.previewMetric}</span>
          <div className="preview-progress"><span style={{ width: `${feature.slug === 'live-execution-debugging' ? '68%' : '84%'}` }} /></div>
        </div>
      </div>
      <p className="preview-caption"><span /> {feature.previewCaption}</p>
      <span className="detail-orbit detail-orbit--one" aria-hidden="true" />
      <span className="detail-orbit detail-orbit--two" aria-hidden="true" />
    </div>
  )
}

export function FeaturePage() {
  const { slug } = useParams()
  const feature = features.find((item) => item.slug === slug)

  if (!feature) return <Navigate to="/" replace />

  const primaryHref = feature.slug === 'state-memory-recovery'
    ? '/recovery'
    : feature.slug === 'safe-script-sandbox'
      ? '/safety'
      : feature.slug === 'live-execution-debugging'
        ? '/execution-monitor'
      : '/#features'
  const primaryLabel = feature.slug === 'state-memory-recovery'
    ? 'Open Recovery Center'
    : feature.slug === 'safe-script-sandbox'
      ? 'Open Safety Center'
      : feature.slug === 'live-execution-debugging'
        ? 'Open Run Tracker'
      : 'Explore all features'

  return (
    <>
      <section className="detail-hero section-wrap">
        <div className="detail-breadcrumb">
          <Link to="/#home">Home</Link><span>/</span><Link to="/#features">Features</Link><span>/</span><span>{feature.title}</span>
        </div>
        <div className="detail-layout">
          <div className="detail-copy">
            <div className="eyebrow"><span className="eyebrow-dot" /> {feature.title.toUpperCase()}</div>
            <h1>{feature.headlineStart}<br /><span>{feature.headlineAccent}</span></h1>
            <p className="detail-description">{feature.detail}</p>
            <div className="hero-actions">
              <Link className="button button--primary" to={primaryHref}>
                {primaryLabel} <Icon name="arrow" size={17} />
              </Link>
              <Link className="button button--quiet" to="/#how-it-works"><span className="play-icon"><Icon name="play" size={14} /></span> How it works</Link>
            </div>
          </div>
          <FeaturePreview feature={feature} />
        </div>
      </section>

      <section className="detail-capabilities">
        <div className="section-wrap">
          <div className="section-heading">
            <span className="section-kicker">DESIGNED FOR YOUR WORKFLOW</span>
            <h2>{feature.capabilitiesTitle}</h2>
            <p>{feature.capabilitiesIntro}</p>
          </div>
          <div className="detail-capability-grid">
            {feature.capabilities.map((capability, index) => (
              <article className="detail-capability glass-card" key={capability.title}>
                <span className="detail-capability-number">{String(index + 1).padStart(2, '0')}</span>
                <span className={`detail-capability-icon detail-capability-icon--${feature.accent}`}><Icon name={feature.icon} size={19} /></span>
                <h2>{capability.title}</h2>
                <p>{capability.description}</p>
              </article>
            ))}
          </div>
        </div>
      </section>

      <section className="detail-cta section-wrap">
        <div className="detail-cta-panel">
          <div><span className="section-kicker">BUILD WITH RAIDFLOW</span><h2>Make your next workflow<br /><span>more dependable.</span></h2></div>
          <Link className="button button--primary" to="/#get-started">Start Building <Icon name="arrow" size={17} /></Link>
        </div>
      </section>
    </>
  )
}
