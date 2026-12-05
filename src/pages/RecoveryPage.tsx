import { useCallback, useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { Icon } from '../components/Icon'
import {
  getExecution,
  listExecutions,
  resumeExecution,
  type Execution,
  type ExecutionStatus,
  type ExecutionSummary,
  type ExecutionStepStatus,
} from '../services/executions'
import './RecoveryPage.css'

function formatDate(value: string | null) {
  return value ? new Date(value).toLocaleString() : 'Not available'
}

function formatStatus(status: ExecutionStatus | ExecutionStepStatus) {
  return status.charAt(0).toUpperCase() + status.slice(1)
}

function getErrorMessage(error: unknown) {
  return error instanceof Error ? error.message : 'Unexpected recovery service error.'
}

function asSummary(execution: Execution): ExecutionSummary {
  const { steps: _steps, ...summary } = execution
  return summary
}

export function RecoveryPage() {
  const [executions, setExecutions] = useState<ExecutionSummary[]>([])
  const [selectedId, setSelectedId] = useState<string | null>(null)
  const [selected, setSelected] = useState<Execution | null>(null)
  const [isLoading, setIsLoading] = useState(true)
  const [isResuming, setIsResuming] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [notice, setNotice] = useState<string | null>(null)

  const loadExecutions = useCallback(async () => {
    try {
      const results = await listExecutions()
      setExecutions(results)
      setSelectedId((current) => current && results.some((execution) => execution.id === current)
        ? current
        : results[0]?.id ?? null)
      setError(null)
    } catch (loadError) {
      setError(getErrorMessage(loadError))
    } finally {
      setIsLoading(false)
    }
  }, [])

  useEffect(() => {
    void loadExecutions()
  }, [loadExecutions])

  const hasRunningExecution = executions.some((execution) => execution.status === 'running')
  useEffect(() => {
    if (!hasRunningExecution) return
    const timer = window.setInterval(() => { void loadExecutions() }, 2000)
    return () => window.clearInterval(timer)
  }, [hasRunningExecution, loadExecutions])

  const selectedIsRunning = selected?.id === selectedId && selected.status === 'running'
  useEffect(() => {
    let active = true
    if (!selectedId) {
      setSelected(null)
      return
    }

    const loadSelected = async () => {
      try {
        const execution = await getExecution(selectedId)
        if (active) {
          setSelected(execution)
          setError(null)
        }
      } catch (loadError) {
        if (active) setError(getErrorMessage(loadError))
      }
    }

    void loadSelected()
    if (!selectedIsRunning) return () => { active = false }
    const timer = window.setInterval(() => { void loadSelected() }, 1000)
    return () => {
      active = false
      window.clearInterval(timer)
    }
  }, [selectedId, selectedIsRunning])

  const refresh = async () => {
    setNotice(null)
    await loadExecutions()
    if (!selectedId) return
    try {
      setSelected(await getExecution(selectedId))
    } catch (refreshError) {
      setError(getErrorMessage(refreshError))
    }
  }

  const resume = async () => {
    if (!selected || (selected.status !== 'interrupted' && selected.status !== 'failed')) return
    setIsResuming(true)
    setError(null)
    setNotice(null)
    try {
      const resumed = await resumeExecution(selected.id)
      setSelected(resumed)
      setExecutions((current) => current.map((item) => item.id === resumed.id ? asSummary(resumed) : item))
      setNotice(`Execution resumed from checkpoint${resumed.last_checkpoint ? ` · ${resumed.last_checkpoint.step_label}` : ''}.`)
    } catch (resumeError) {
      setError(getErrorMessage(resumeError))
    } finally {
      setIsResuming(false)
    }
  }

  const selectedExecution = selected?.id === selectedId ? selected : null
  const interruptedCount = executions.filter((execution) => execution.status === 'interrupted').length
  const resumable = selectedExecution?.status === 'interrupted' || selectedExecution?.status === 'failed'

  return (
    <section className="recovery-page">
      <header className="recovery-heading">
        <div>
          <span className="recovery-eyebrow"><Icon name="memory" size={14} /> STATE MEMORY / RECOVERY CENTER</span>
          <h1>Unbreakable State Memory &amp; Recovery</h1>
          <p>Review durable checkpoints and safely resume simulated workflows after interruptions.</p>
        </div>
        <button className="recovery-refresh" type="button" onClick={() => void refresh()} disabled={isLoading}>
          <Icon name="refresh" size={15} /> Refresh
        </button>
      </header>

      {error && (
        <div className="recovery-alert" role="alert">
          <Icon name="activity" size={17} />
          <span>Recovery service error: {error}</span>
        </div>
      )}
      {notice && <div className="recovery-notice" role="status">{notice}</div>}

      <div className="recovery-summary" aria-label="Recovery summary">
        <article><span>Saved executions</span><strong>{executions.length}</strong></article>
        <article><span>Interrupted</span><strong>{interruptedCount}</strong></article>
        <article><span>Latest activity</span><strong>{executions[0] ? formatDate(executions[0].updated_at) : '—'}</strong></article>
      </div>

      <div className="recovery-layout">
        <aside className="recovery-list-panel" aria-label="Saved executions">
          <div className="recovery-panel-heading">
            <div><span>EXECUTION HISTORY</span><small>Persisted on this server</small></div>
            <span>{executions.length.toString().padStart(2, '0')}</span>
          </div>
          {isLoading ? (
            <div className="recovery-empty" role="status">Loading saved executions…</div>
          ) : executions.length ? (
            <div className="recovery-run-list">
              {executions.map((execution) => (
                <button
                  type="button"
                  className={`recovery-run${selectedId === execution.id ? ' is-selected' : ''}`}
                  key={execution.id}
                  onClick={() => { setSelectedId(execution.id); setNotice(null) }}
                  aria-current={selectedId === execution.id ? 'true' : undefined}
                >
                  <span className={`recovery-status recovery-status--${execution.status}`}>{formatStatus(execution.status)}</span>
                  <strong>{execution.workflow_name}</strong>
                  <small>{formatDate(execution.updated_at)}</small>
                  <span className="recovery-run-progress">{execution.completed_count}/{execution.step_count} steps · {execution.progress}%</span>
                </button>
              ))}
            </div>
          ) : (
            <div className="recovery-empty">
              <span className="recovery-empty-icon"><Icon name="memory" size={21} /></span>
              <strong>No saved executions yet</strong>
              <p>Run a workflow to create durable checkpoints that can be reviewed and recovered here.</p>
              <Link to="/workflow-builder">Open Workflow Builder <Icon name="arrow" size={14} /></Link>
            </div>
          )}
        </aside>

        <section className="recovery-detail" aria-label="Selected execution details">
          {!selectedExecution ? (
            <div className="recovery-empty recovery-detail-empty">
              <span className="recovery-empty-icon"><Icon name="activity" size={21} /></span>
              <strong>{isLoading ? 'Loading recovery state' : 'Select an execution'}</strong>
              <p>{isLoading ? 'Retrieving checkpoint data from the server.' : 'Choose a saved run to inspect its checkpoint and step history.'}</p>
            </div>
          ) : (
            <>
              <div className="recovery-detail-heading">
                <div>
                  <span className="recovery-detail-kicker">WORKFLOW EXECUTION</span>
                  <h2>{selectedExecution.workflow_name}</h2>
                  <small>Workflow ID <code>{selectedExecution.workflow_id}</code> · Execution ID <code>{selectedExecution.id}</code></small>
                </div>
                <span className={`recovery-status recovery-status--${selectedExecution.status}`}>{formatStatus(selectedExecution.status)}</span>
              </div>

              <div className="recovery-checkpoint">
                <div className="recovery-checkpoint-icon"><Icon name="memory" size={19} /></div>
                <div>
                  <span>LAST SAVED CHECKPOINT</span>
                  <strong>{selectedExecution.last_checkpoint?.step_label ?? 'No completed checkpoint yet'}</strong>
                  <small>
                    {selectedExecution.last_checkpoint
                      ? `Saved ${formatDate(selectedExecution.last_checkpoint.saved_at)}`
                      : `Execution started ${formatDate(selectedExecution.started_at)}`}
                  </small>
                </div>
                {selectedExecution.last_checkpoint && (
                  <div className="recovery-next-step">
                    <span>NEXT STEP</span>
                    <strong>{selectedExecution.last_checkpoint.next_step_id
                      ? selectedExecution.steps.find((step) => step.step_id === selectedExecution.last_checkpoint?.next_step_id)?.label ?? 'Pending step'
                      : 'Workflow complete'}</strong>
                  </div>
                )}
              </div>

              <div className="recovery-metrics">
                <div><span>LAST EXECUTION</span><strong>{formatDate(selectedExecution.started_at)}</strong></div>
                <div><span>COMPLETED</span><strong>{selectedExecution.completed_count} / {selectedExecution.step_count}</strong></div>
                <div><span>RECOVERY STATUS</span><strong>{selectedExecution.status === 'interrupted' ? `Interrupted ${formatDate(selectedExecution.interrupted_at)}` : formatStatus(selectedExecution.status)}</strong></div>
              </div>

              {selectedExecution.last_error && (
                <div className="recovery-step-error" role="alert">
                  <strong>Last execution error</strong><span>{selectedExecution.last_error}</span>
                </div>
              )}

              <div className="recovery-steps-heading">
                <div><span>WORKFLOW STEPS</span><small>Completed state is checkpointed after each simulated step.</small></div>
                {resumable && (
                  <button type="button" className="recovery-resume" onClick={() => void resume()} disabled={isResuming}>
                    <Icon name={isResuming ? 'activity' : 'play'} size={15} />
                    {isResuming ? 'Resuming…' : 'Resume Execution'}
                  </button>
                )}
              </div>
              <ol className="recovery-steps">
                {selectedExecution.steps.map((step) => (
                  <li className={`recovery-step recovery-step--${step.status}`} key={step.step_id}>
                    <span className="recovery-step-marker">{step.status === 'completed' ? <Icon name="check" size={13} /> : String(step.step_index + 1).padStart(2, '0')}</span>
                    <div className="recovery-step-copy">
                      <strong>{step.label}</strong>
                      <small>{step.status === 'completed' && step.completed_at
                        ? `Checkpointed ${formatDate(step.completed_at)} · ${step.attempts} attempt${step.attempts === 1 ? '' : 's'}`
                        : step.status === 'running'
                          ? `Running since ${formatDate(step.started_at)}`
                          : step.status === 'interrupted'
                            ? 'Interrupted before the step checkpoint was committed'
                            : step.status === 'failed'
                              ? step.last_error ?? 'Failed before the checkpoint was committed'
                              : step.status === 'skipped'
                                ? 'Not included in the selected condition branch'
                                : 'Pending execution'}</small>
                    </div>
                    <span className={`recovery-step-state recovery-step-state--${step.status}`}>{formatStatus(step.status)}</span>
                  </li>
                ))}
              </ol>
              <p className="recovery-safety-note"><Icon name="shield" size={14} /> This recovery workflow is simulated and does not control Clash of Clans.</p>
            </>
          )}
        </section>
      </div>
    </section>
  )
}
