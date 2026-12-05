import { Link } from 'react-router-dom'
import { Icon } from '../components/Icon'
import { features } from '../data/features'

const steps = [
  { number: '01', title: 'Build', description: 'Design your workflow using visual nodes.', icon: 'workflow' as const },
  { number: '02', title: 'Configure', description: 'Set raid limits, conditions and safety rules.', icon: 'shield' as const },
  { number: '03', title: 'Execute', description: 'Run your automation workflow.', icon: 'play' as const },
  { number: '04', title: 'Recover', description: 'Resume from saved checkpoints after interruptions.', icon: 'refresh' as const },
  { number: '05', title: 'Monitor', description: 'Track progress, logs and raid history.', icon: 'activity' as const },
]

const benefits = [
  {
    icon: 'refresh' as const,
    title: 'Reliable Execution',
    description: 'Maintain workflow progress through unexpected interruptions.',
  },
  {
    icon: 'workflow' as const,
    title: 'Intelligent Automation',
    description: 'Configure conditions, loops and reusable deployment patterns.',
  },
  {
    icon: 'shield' as const,
    title: 'Built-in Safety',
    description: 'Protect against unintended actions with configurable guardrails.',
  },
]

function HeroVisual() {
  return (
    <div className="hero-visual" role="img" aria-label="A luminous nebula planet with a live RaidFlow workflow preview">
      <div className="space-haze space-haze--one" />
      <div className="space-haze space-haze--two" />
      <div className="star-field" />
      <div className="cosmic-drift cosmic-drift--one" />
      <div className="cosmic-drift cosmic-drift--two" />
      <div className="orbit orbit--one" />
      <div className="orbit orbit--two" />
      <div className="planet">
        <div className="planet-glow" />
        <div className="planet-surface" />
        <div className="planet-ring" />
      </div>
      <div className="orbit-satellite"><span /></div>
      <div className="execution-card glass-card">
        <div className="execution-head">
          <span className="live-label"><span /> LIVE EXECUTION</span>
          <span className="more-dots">•••</span>
        </div>
        <div className="execution-title">Crystal run <span className="run-state"><Icon name="check" size={12} /> Active</span></div>
        <div className="workflow-mini">
          <div className="mini-node mini-node--done"><Icon name="check" size={13} /><span>Start</span></div>
          <i className="mini-link mini-link--done" />
          <div className="mini-node mini-node--done"><Icon name="check" size={13} /><span>Scout</span></div>
          <i className="mini-link" />
          <div className="mini-node mini-node--active"><Icon name="bolt" size={13} /><span>Deploy</span></div>
        </div>
        <div className="execution-progress"><span><span /></span><b>68%</b></div>
        <div className="execution-foot"><span><i /> Systems ready</span><span>02:41 elapsed</span></div>
      </div>
      <div className="floating-stat glass-card">
        <div className="stat-icon"><Icon name="refresh" size={16} /></div>
        <div><small>Recovery point</small><strong>Saved and ready</strong></div>
        <span className="stat-check"><Icon name="check" size={13} /></span>
      </div>
      <div className="visual-caption"><span className="caption-line" /> A clearer view of every run</div>
    </div>
  )
}

export function LandingPage() {
  return (
    <>
      <section className="hero section-wrap" id="home">
        <div className="hero-copy">
          <div className="eyebrow"><span className="eyebrow-dot" /> INTELLIGENT WORKFLOW AUTOMATION</div>
          <h1>Automate Your Raids.<br /><span>Never Lose Progress.</span></h1>
          <p className="hero-description">
            Build, configure and execute intelligent multi-raid workflows. RaidFlow remembers every step, recovers from interruptions and keeps your automation running reliably.
          </p>
          <div className="hero-actions">
            <a className="button button--primary" href="#features">Explore Features <Icon name="arrow" size={17} /></a>
            <Link className="button button--quiet" to={`/features/${features[0].slug}`}>
              <span className="play-icon"><Icon name="play" size={14} /></span> View Workflow Builder
            </Link>
          </div>
          <ul className="hero-trust" aria-label="RaidFlow protections">
            <li><span><Icon name="check" size={13} /></span> Smart Automation</li>
            <li><span><Icon name="check" size={13} /></span> Crash Recovery</li>
            <li><span><Icon name="check" size={13} /></span> Zero Gem Protection</li>
          </ul>
        </div>
        <HeroVisual />
        <a className="scroll-hint" href="#features" aria-label="Scroll to features"><span /> SCROLL TO EXPLORE</a>
      </section>

      <section className="section section-wrap features-section" id="features">
        <div className="section-heading">
          <span className="section-kicker">BUILT FOR BETTER RUNS</span>
          <h2>Everything You Need for<br /><span>Smarter Automation</span></h2>
          <p>One intelligent platform to design, protect, execute and monitor your automation workflows.</p>
        </div>
        <div className="feature-grid">
          {features.map((feature, index) => (
            <Link className={`feature-card feature-card--${feature.accent}`} key={feature.slug} to={`/features/${feature.slug}`} aria-label={`Learn about ${feature.title}`}>
              <div className="feature-topline">
                <span className="feature-icon"><Icon name={feature.icon} size={22} /></span>
                <span className="feature-number">{String(index + 1).padStart(2, '0')}</span>
              </div>
              <h3>{feature.title}</h3>
              <p>{feature.description}</p>
              <span className="feature-card-link">Explore feature <Icon name="arrow" size={15} /></span>
              <span className="feature-card-glow" aria-hidden="true" />
            </Link>
          ))}
        </div>
      </section>

      <section className="section how-section" id="how-it-works">
        <div className="section-wrap">
          <div className="how-heading">
            <div className="section-heading section-heading--left">
              <span className="section-kicker">A CLEAR PATH TO EVERY RUN</span>
              <h2>From Workflow Design<br /><span>to Reliable Execution</span></h2>
              <p>Build with intention, run with confidence, and keep every step in view.</p>
            </div>
            <div className="how-note"><span className="note-spark"><Icon name="spark" size={17} /></span><p>Designed for clarity.<br /><strong>Built for continuity.</strong></p></div>
          </div>
          <div className="steps-grid">
            {steps.map((step, index) => (
              <article className="step-card" key={step.number}>
                <div className="step-top"><span className="step-icon"><Icon name={step.icon} size={19} /></span><span>{step.number}</span></div>
                {index < steps.length - 1 && <div className="step-connector" aria-hidden="true"><span /></div>}
                <h3>{step.title}</h3>
                <p>{step.description}</p>
              </article>
            ))}
          </div>
        </div>
      </section>

      <section className="section section-wrap why-section" id="about">
        <div className="why-visual" aria-hidden="true">
          <div className="why-orb why-orb--outer" />
          <div className="why-orb why-orb--inner" />
          <div className="why-core"><Icon name="workflow" size={44} /></div>
          <div className="why-label why-label--one"><span className="why-label-dot" /> Persistent checkpoints</div>
          <div className="why-label why-label--two"><span className="why-label-dot why-label-dot--blue" /> Safety first</div>
          <div className="why-label why-label--three"><span className="why-label-dot why-label-dot--lavender" /> Live feedback</div>
          <span className="why-star why-star--one">✳</span><span className="why-star why-star--two">✦</span>
        </div>
        <div className="why-copy">
          <span className="section-kicker">WHY RAIDFLOW</span>
          <h2>Automation You<br /><span>Can Depend On</span></h2>
          <p className="why-description">Designed to make powerful automation feel understandable and dependable. RaidFlow keeps logic, safety and run progress connected — so you stay in control.</p>
          <ul className="why-list">
            {benefits.map((benefit) => (
              <li key={benefit.title}>
                <span><Icon name="check" size={14} /></span>
                <div><strong>{benefit.title}</strong><small>{benefit.description}</small></div>
              </li>
            ))}
          </ul>
          <a className="text-link" href="#features">Explore the platform <Icon name="arrow" size={16} /></a>
        </div>
      </section>

      <section className="section section-wrap cta-section" id="get-started">
        <div className="cta-panel">
          <div className="cta-stars" aria-hidden="true" />
          <div className="cta-copy">
            <span className="section-kicker">YOUR NEXT RUN STARTS HERE</span>
            <h2>Your Next Raid.<br /><span>Already Automated.</span></h2>
            <p>Build smarter workflows and let RaidFlow handle the repetitive work.</p>
            <Link className="button button--primary" to={`/features/${features[0].slug}`}>Start Building <Icon name="arrow" size={17} /></Link>
          </div>
          <div className="cta-planet" aria-hidden="true"><div /><span /></div>
        </div>
      </section>
    </>
  )
}
