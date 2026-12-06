import { useEffect, useMemo, useState } from 'react'
import { Link } from 'react-router-dom'
import { Icon } from '../components/Icon'
import './SafetyPage.css'

type SafetySettings = {
  raidLimitEnabled: boolean
  maxRaidLimit: number
  trophyLimitEnabled: boolean
  minimumTrophies: number
  zeroGemProtectionEnabled: boolean
  executionTimeoutEnabled: boolean
  executionTimeoutMinutes: number
  actionValidationEnabled: boolean
}

type EditorRuleset = {
  policy: string
  maxRaidLimit: number
  minimumTrophies: number
  gemSpend: 'deny' | 'allow'
  executionTimeoutMinutes: number
  validateActions: boolean
}

type StatusKind = 'enabled' | 'disabled' | 'warning' | 'blocked'
type Validation = {
  status: 'valid' | 'warning' | 'invalid' | 'blocked'
  message: string
  ruleset?: EditorRuleset
}

type Activity = {
  time: string
  message: string
  status: StatusKind
}

const STORAGE_KEY = 'raidflow.safety-configuration.v1'

const DEFAULT_SETTINGS: SafetySettings = {
  raidLimitEnabled: true,
  maxRaidLimit: 20,
  trophyLimitEnabled: true,
  minimumTrophies: 1200,
  zeroGemProtectionEnabled: true,
  executionTimeoutEnabled: true,
  executionTimeoutMinutes: 15,
  actionValidationEnabled: true,
}

const DEFAULT_RULESET = `{
  "policy": "raid-safety-v1",
  "maxRaidLimit": 20,
  "minimumTrophies": 1200,
  "gemSpend": "deny",
  "executionTimeoutMinutes": 15,
  "validateActions": true
}`

const UNSAFE_CODE_PATTERN = /\b(?:eval|Function)\s*\(|\b(?:fetch|XMLHttpRequest|WebSocket)\b|\bdocument\.cookie\b/i

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === 'object' && value !== null && !Array.isArray(value)
}

function validateRuleset(source: string): Validation {
  if (UNSAFE_CODE_PATTERN.test(source)) {
    return {
      status: 'blocked',
      message: 'Blocked: executable or network-capable code is not accepted. Use the declarative JSON policy format.',
    }
  }

  let value: unknown
  try {
    value = JSON.parse(source)
  } catch {
    return { status: 'invalid', message: 'Invalid JSON. Check commas, quotes, and braces, then validate again.' }
  }

  if (!isRecord(value)) {
    return { status: 'invalid', message: 'The ruleset must be a JSON object.' }
  }

  const allowedKeys = ['policy', 'maxRaidLimit', 'minimumTrophies', 'gemSpend', 'executionTimeoutMinutes', 'validateActions']
  const hasExactKeys = allowedKeys.every((key) => Object.prototype.hasOwnProperty.call(value, key))
    && Object.keys(value).every((key) => allowedKeys.includes(key))
  if (!hasExactKeys || value.policy !== 'raid-safety-v1') {
    return { status: 'invalid', message: 'Use the supported raid-safety-v1 policy fields only.' }
  }

  if (
    typeof value.maxRaidLimit !== 'number'
    || !Number.isInteger(value.maxRaidLimit)
    || value.maxRaidLimit < 1
    || value.maxRaidLimit > 100
    || typeof value.minimumTrophies !== 'number'
    || !Number.isInteger(value.minimumTrophies)
    || value.minimumTrophies < 0
    || value.minimumTrophies > 10000
    || typeof value.executionTimeoutMinutes !== 'number'
    || !Number.isInteger(value.executionTimeoutMinutes)
    || value.executionTimeoutMinutes < 1
    || value.executionTimeoutMinutes > 180
    || (value.gemSpend !== 'deny' && value.gemSpend !== 'allow')
    || typeof value.validateActions !== 'boolean'
  ) {
    return { status: 'invalid', message: 'One or more values are outside the supported type or range.' }
  }

  const ruleset = value as EditorRuleset
  if (ruleset.gemSpend === 'allow') {
    return { status: 'blocked', message: 'Blocked: this ruleset permits gem spending, which violates zero-gem protection.', ruleset }
  }
  if (!ruleset.validateActions) {
    return { status: 'warning', message: 'Warning: action validation is disabled in this ruleset.', ruleset }
  }

  return { status: 'valid', message: 'Ruleset is valid. Static checks passed; no script was executed.', ruleset }
}

function isSafetySettings(value: unknown): value is SafetySettings {
  if (!isRecord(value)) return false
  const booleanKeys: (keyof SafetySettings)[] = [
    'raidLimitEnabled',
    'trophyLimitEnabled',
    'zeroGemProtectionEnabled',
    'executionTimeoutEnabled',
    'actionValidationEnabled',
  ]
  if (booleanKeys.some((key) => typeof value[key] !== 'boolean')) return false
  return Number.isInteger(value.maxRaidLimit)
    && Number(value.maxRaidLimit) >= 1
    && Number(value.maxRaidLimit) <= 100
    && Number.isInteger(value.minimumTrophies)
    && Number(value.minimumTrophies) >= 0
    && Number(value.minimumTrophies) <= 10000
    && Number.isInteger(value.executionTimeoutMinutes)
    && Number(value.executionTimeoutMinutes) >= 1
    && Number(value.executionTimeoutMinutes) <= 180
}

function statusLabel(status: StatusKind | Validation['status']) {
  if (status === 'valid') return 'Valid'
  if (status === 'invalid') return 'Invalid'
  return status.charAt(0).toUpperCase() + status.slice(1)
}

function formatTime(value: string) {
  return new Date(value).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit', second: '2-digit' })
}

export function SafetyPage() {
  const [settings, setSettings] = useState(DEFAULT_SETTINGS)
  const [ruleset, setRuleset] = useState(DEFAULT_RULESET)
  const [activity, setActivity] = useState<Activity[]>(() => [{
    time: new Date().toISOString(),
    message: 'Safety dashboard opened · browser-only configuration',
    status: 'warning',
  }])
  const [storageError, setStorageError] = useState<string | null>(null)
  const [notice, setNotice] = useState<string | null>(null)

  const validation = useMemo(() => validateRuleset(ruleset), [ruleset])
  const enabledCount = [
    settings.raidLimitEnabled,
    settings.trophyLimitEnabled,
    settings.zeroGemProtectionEnabled,
    settings.executionTimeoutEnabled,
    settings.actionValidationEnabled,
  ].filter(Boolean).length
  const overallStatus: StatusKind = validation.status === 'blocked'
    ? 'blocked'
    : enabledCount === 0
      ? 'disabled'
      : validation.status === 'invalid' || validation.status === 'warning' || enabledCount < 5
        ? 'warning'
        : 'enabled'
  const summary = overallStatus === 'enabled'
    ? 'All configured safeguards are enabled and the declarative ruleset passes static validation.'
    : overallStatus === 'disabled'
      ? 'All action guardrails are disabled. Re-enable protections before relying on this configuration.'
      : overallStatus === 'blocked'
        ? 'The current ruleset violates a safety restriction and must be corrected before it can be applied.'
        : 'Some protections are disabled or the ruleset needs attention. Review the highlighted validation results.'

  useEffect(() => {
    try {
      const stored = window.localStorage.getItem(STORAGE_KEY)
      if (!stored) return

      const parsed: unknown = JSON.parse(stored)
      if (!isRecord(parsed) || !isSafetySettings(parsed.settings) || typeof parsed.ruleset !== 'string') {
        setStorageError('Saved safety settings are invalid. Defaults are shown until you restore or save a valid configuration.')
        return
      }

      setSettings(parsed.settings)
      setRuleset(parsed.ruleset)
    } catch (error) {
      const detail = error instanceof Error ? error.message : 'Unknown browser storage error.'
      setStorageError(`Could not load browser-only settings: ${detail}`)
    }
  }, [])

  const logActivity = (message: string, status: StatusKind) => {
    setActivity((current) => [{ time: new Date().toISOString(), message, status }, ...current].slice(0, 12))
  }

  const toggleSetting = (key: keyof Pick<
    SafetySettings,
    'raidLimitEnabled' | 'trophyLimitEnabled' | 'zeroGemProtectionEnabled' | 'executionTimeoutEnabled' | 'actionValidationEnabled'
  >, label: string) => {
    const nextValue = !settings[key]
    setSettings((current) => ({ ...current, [key]: !current[key] }))
    logActivity(`${label} ${nextValue ? 'enabled' : 'disabled'}`, nextValue ? 'enabled' : 'disabled')
    setNotice(null)
  }

  const updateNumber = (key: 'maxRaidLimit' | 'minimumTrophies' | 'executionTimeoutMinutes', value: string) => {
    setSettings((current) => ({ ...current, [key]: value === '' ? 0 : Number(value) }))
    setNotice(null)
  }

  const saveConfiguration = () => {
    if (!isSafetySettings(settings)) {
      setStorageError('Configuration was not saved: correct the raid, trophy, and timeout values to their supported ranges.')
      logActivity('Configuration save blocked · values outside supported ranges', 'blocked')
      return
    }

    try {
      window.localStorage.setItem(STORAGE_KEY, JSON.stringify({ settings, ruleset }))
      setStorageError(null)
      setNotice('Configuration saved in this browser only. It is not sent to the server or applied to workflow execution.')
      logActivity('Browser-only safety configuration saved', 'enabled')
    } catch (error) {
      const detail = error instanceof Error ? error.message : 'Unknown browser storage error.'
      setStorageError(`Could not save browser-only settings: ${detail}`)
      logActivity('Configuration save failed · browser storage unavailable', 'blocked')
    }
  }

  const restoreDefaults = () => {
    setSettings(DEFAULT_SETTINGS)
    setRuleset(DEFAULT_RULESET)
    setStorageError(null)
    setNotice('Default safety profile restored in the editor. Save to persist it in this browser.')
    logActivity('Default safety profile restored', 'warning')
  }

  const applyRuleset = () => {
    if (!validation.ruleset || validation.status === 'blocked' || validation.status === 'invalid') return

    const config = validation.ruleset
    setSettings({
      raidLimitEnabled: true,
      maxRaidLimit: config.maxRaidLimit,
      trophyLimitEnabled: true,
      minimumTrophies: config.minimumTrophies,
      zeroGemProtectionEnabled: config.gemSpend === 'deny',
      executionTimeoutEnabled: true,
      executionTimeoutMinutes: config.executionTimeoutMinutes,
      actionValidationEnabled: config.validateActions,
    })
    setNotice('Ruleset values copied to the controls. Save to keep this browser-only configuration.')
    logActivity('Validated ruleset copied to guardrail controls', validation.status === 'warning' ? 'warning' : 'enabled')
  }

  const validateEditor = () => {
    const result = validateRuleset(ruleset)
    logActivity(`Ruleset validation · ${result.status}: ${result.message}`, result.status === 'valid' ? 'enabled' : result.status === 'blocked' ? 'blocked' : 'warning')
    setNotice(result.message)
  }

  const rulesetCanApply = Boolean(validation.ruleset) && validation.status !== 'blocked' && validation.status !== 'invalid'

  return (
    <section className="safety-page">
      <header className="safety-heading">
        <div>
          <span className="safety-eyebrow"><Icon name="shield" size={14} /> FEATURE 03 / SAFE SCRIPT SANDBOX</span>
          <h1>Safety &amp; Action Guardrails</h1>
          <p>Review a declarative policy and configure local safeguards before a simulated workflow.</p>
        </div>
        <span className="safety-local-badge"><Icon name="terminal" size={14} /> FRONTEND CONFIGURATION ONLY</span>
      </header>

      {(storageError || notice) && (
        <div className={`safety-message${storageError ? ' safety-message--error' : ''}`} role={storageError ? 'alert' : 'status'}>
          <Icon name={storageError ? 'activity' : 'check'} size={16} />
          <span>{storageError ?? notice}</span>
        </div>
      )}

      <section className="safety-overview safety-panel" aria-labelledby="safety-overview-title">
        <div className="safety-overview-main">
          <div className="safety-overview-icon"><Icon name="shield" size={22} /></div>
          <div className="safety-overview-copy">
            <span className="safety-section-kicker">SAFETY OVERVIEW</span>
            <div className="safety-overview-title-row">
              <h2 id="safety-overview-title">Current safety status</h2>
              <span className={`safety-status safety-status--${overallStatus}`}><i />{statusLabel(overallStatus)}</span>
            </div>
            <p>{summary}</p>
          </div>
        </div>
        <div className="safety-overview-counts" aria-label="Guardrail summary">
          <div><strong>{enabledCount}</strong><span>Enabled</span></div>
          <div><strong>{5 - enabledCount}</strong><span>Disabled</span></div>
          <div><strong>{statusLabel(validation.status)}</strong><span>Ruleset check</span></div>
        </div>
      </section>

      <div className="safety-dashboard-grid">
        <div className="safety-main-column">
          <section className="safety-panel" aria-labelledby="safety-editor-title">
            <div className="safety-panel-heading">
              <div>
                <span className="safety-section-kicker">DECLARATIVE POLICY EDITOR</span>
                <h2 id="safety-editor-title">Script sandbox rules</h2>
                <p>Configure a JSON ruleset. This editor never evaluates JavaScript or executes user-provided code.</p>
              </div>
              <span className={`safety-status safety-status--${validation.status === 'valid' ? 'enabled' : validation.status === 'invalid' ? 'warning' : validation.status}`}>
                <i />{statusLabel(validation.status)}
              </span>
            </div>

            <div className="safety-editor-toolbar">
              <span><Icon name="terminal" size={14} /> JSON RULESET</span>
              <span>Draft · local only</span>
            </div>
            <div className="safety-code-editor">
              <div className="safety-line-numbers" aria-hidden="true">
                {ruleset.split('\n').map((_, index) => <span key={index}>{index + 1}</span>)}
              </div>
              <textarea
                aria-label="Declarative safety ruleset JSON"
                aria-describedby="safety-editor-help"
                spellCheck={false}
                value={ruleset}
                onChange={(event) => { setRuleset(event.target.value); setNotice(null) }}
              />
            </div>
            <p className="safety-editor-help" id="safety-editor-help">
              Allowed fields: raid cap, trophy floor, gem-spend policy, timeout, and action validation. Network and dynamic-code APIs are rejected.
            </p>

            <div className={`safety-validation safety-validation--${validation.status}`} role="status" aria-live="polite">
              <span className="safety-validation-icon"><Icon name={validation.status === 'valid' ? 'check' : validation.status === 'blocked' ? 'shield' : 'activity'} size={16} /></span>
              <div><strong>{validation.status === 'valid' ? 'Static validation passed' : `${statusLabel(validation.status)} ruleset`}</strong><p>{validation.message}</p></div>
            </div>
            {(validation.status === 'invalid' || validation.status === 'blocked') && (
              <div className="safety-warning" role="alert">
                <Icon name="activity" size={15} />
                <span>{validation.status === 'blocked' ? 'Unsafe policy cannot be applied.' : 'Fix the ruleset errors before applying it.'} No code has been executed.</span>
              </div>
            )}

            <div className="safety-editor-actions">
              <button className="safety-button safety-button--quiet" type="button" onClick={validateEditor}>
                <Icon name="check" size={15} /> Validate ruleset
              </button>
              <button className="safety-button safety-button--primary" type="button" onClick={applyRuleset} disabled={!rulesetCanApply}>
                Apply to controls <Icon name="arrow" size={15} />
              </button>
            </div>

            <div className="safety-restrictions">
              <span className="safety-section-kicker">EXECUTION RESTRICTIONS</span>
              <ul>
                <li><Icon name="check" size={13} /> Declarative JSON only; no script runtime</li>
                <li><Icon name="check" size={13} /> Known dynamic-code and network API patterns are flagged by static checks</li>
                <li><Icon name="check" size={13} /> Settings are not connected to backend execution</li>
              </ul>
            </div>
          </section>

          <section className="safety-panel safety-activity-panel" aria-labelledby="safety-activity-title">
            <div className="safety-panel-heading safety-panel-heading--compact">
              <div>
                <span className="safety-section-kicker">AUDIT TRAIL</span>
                <h2 id="safety-activity-title">Safety activity</h2>
              </div>
              <span className="safety-activity-count">{activity.length.toString().padStart(2, '0')} events</span>
            </div>
            <ol className="safety-activity-list">
              {activity.map((entry, index) => (
                <li key={`${entry.time}-${index}`}>
                  <span className={`safety-activity-dot safety-activity-dot--${entry.status}`} />
                  <time dateTime={entry.time}>{formatTime(entry.time)}</time>
                  <span className="safety-activity-message">{entry.message}</span>
                  <span className={`safety-activity-state safety-activity-state--${entry.status}`}>{statusLabel(entry.status)}</span>
                </li>
              ))}
            </ol>
          </section>
        </div>

        <aside className="safety-side-column">
          <section className="safety-panel" aria-labelledby="safety-guardrails-title">
            <div className="safety-panel-heading">
              <div>
                <span className="safety-section-kicker">ACTION GUARDRAILS</span>
                <h2 id="safety-guardrails-title">Configure safeguards</h2>
                <p>Changes affect this page’s local preview only.</p>
              </div>
            </div>

            <div className="safety-controls">
              <div className="safety-control">
                <div className="safety-control-main">
                  <div className="safety-control-copy">
                    <strong>Maximum raid limit</strong>
                    <small>Stop after the configured number of raids.</small>
                  </div>
                  <button type="button" className={`safety-switch${settings.raidLimitEnabled ? ' is-on' : ''}`} role="switch" aria-checked={settings.raidLimitEnabled} aria-label="Maximum raid limit" onClick={() => toggleSetting('raidLimitEnabled', 'Maximum raid limit')}><span /></button>
                </div>
                <label className="safety-number-field">
                  <span>Raid cap</span>
                  <input type="number" min="1" max="100" step="1" value={settings.maxRaidLimit} onChange={(event) => updateNumber('maxRaidLimit', event.target.value)} aria-label="Maximum number of raids" />
                  <small>1–100</small>
                </label>
              </div>

              <div className="safety-control">
                <div className="safety-control-main">
                  <div className="safety-control-copy">
                    <strong>Minimum trophy limit</strong>
                    <small>Flag actions below your trophy floor.</small>
                  </div>
                  <button type="button" className={`safety-switch${settings.trophyLimitEnabled ? ' is-on' : ''}`} role="switch" aria-checked={settings.trophyLimitEnabled} aria-label="Minimum trophy limit" onClick={() => toggleSetting('trophyLimitEnabled', 'Minimum trophy limit')}><span /></button>
                </div>
                <label className="safety-number-field">
                  <span>Trophy floor</span>
                  <input type="number" min="0" max="10000" step="1" value={settings.minimumTrophies} onChange={(event) => updateNumber('minimumTrophies', event.target.value)} aria-label="Minimum trophy limit" />
                  <small>0–10,000</small>
                </label>
              </div>

              <div className="safety-control safety-control--toggle">
                <div className="safety-control-main">
                  <div className="safety-control-copy">
                    <strong>Zero-gem-spend protection</strong>
                    <small>Block any policy that permits gem spending.</small>
                  </div>
                  <button type="button" className={`safety-switch${settings.zeroGemProtectionEnabled ? ' is-on' : ''}`} role="switch" aria-checked={settings.zeroGemProtectionEnabled} aria-label="Zero-gem-spend protection" onClick={() => toggleSetting('zeroGemProtectionEnabled', 'Zero-gem-spend protection')}><span /></button>
                </div>
              </div>

              <div className="safety-control">
                <div className="safety-control-main">
                  <div className="safety-control-copy">
                    <strong>Execution timeout</strong>
                    <small>Set a maximum duration for a simulated run.</small>
                  </div>
                  <button type="button" className={`safety-switch${settings.executionTimeoutEnabled ? ' is-on' : ''}`} role="switch" aria-checked={settings.executionTimeoutEnabled} aria-label="Execution timeout" onClick={() => toggleSetting('executionTimeoutEnabled', 'Execution timeout')}><span /></button>
                </div>
                <label className="safety-number-field">
                  <span>Timeout</span>
                  <input type="number" min="1" max="180" step="1" value={settings.executionTimeoutMinutes} onChange={(event) => updateNumber('executionTimeoutMinutes', event.target.value)} aria-label="Execution timeout in minutes" />
                  <small>1–180 min</small>
                </label>
              </div>

              <div className="safety-control safety-control--toggle">
                <div className="safety-control-main">
                  <div className="safety-control-copy">
                    <strong>Validate actions before execution</strong>
                    <small>Require a local ruleset check before applying settings.</small>
                  </div>
                  <button type="button" className={`safety-switch${settings.actionValidationEnabled ? ' is-on' : ''}`} role="switch" aria-checked={settings.actionValidationEnabled} aria-label="Validate actions before execution" onClick={() => toggleSetting('actionValidationEnabled', 'Action validation')}><span /></button>
                </div>
              </div>
            </div>

            <div className="safety-save-actions">
              <button className="safety-button safety-button--quiet" type="button" onClick={restoreDefaults}>Restore defaults</button>
              <button className="safety-button safety-button--primary" type="button" onClick={saveConfiguration}>
                <Icon name="check" size={15} /> Save locally
              </button>
            </div>
            <p className="safety-local-note"><Icon name="activity" size={13} /> Saved to this browser only. Not connected to backend or workflow execution.</p>
          </section>

          <section className="safety-panel safety-result-panel" aria-label="Safety validation summary">
            <span className="safety-section-kicker">VALIDATION RESULTS</span>
            <div className="safety-result-row">
              <span>Ruleset structure</span>
              <span className={`safety-mini-status safety-mini-status--${validation.status === 'valid' ? 'enabled' : validation.status === 'blocked' ? 'blocked' : 'warning'}`}>{statusLabel(validation.status)}</span>
            </div>
            <div className="safety-result-row">
              <span>Guardrail coverage</span>
              <span className={`safety-mini-status safety-mini-status--${enabledCount === 5 ? 'enabled' : enabledCount === 0 ? 'disabled' : 'warning'}`}>{enabledCount}/5 enabled</span>
            </div>
            <div className="safety-result-row">
              <span>Execution integration</span>
              <span className="safety-mini-status safety-mini-status--disabled">Not connected</span>
            </div>
            <div className="safety-result-note">
              <Icon name="shield" size={15} />
              <p>These controls are a frontend configuration preview. They do not enforce restrictions on a running workflow.</p>
            </div>
          </section>

          <Link className="safety-back-link" to="/features/safe-script-sandbox">
            <Icon name="arrow" size={14} /> Safe Script Sandbox overview
          </Link>
        </aside>
      </div>
    </section>
  )
}
