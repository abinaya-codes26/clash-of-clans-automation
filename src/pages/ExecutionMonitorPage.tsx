import { useCallback, useEffect, useMemo, useState } from 'react'
import { Link } from 'react-router-dom'
import { Icon } from '../components/Icon'
import { workflowNodeLabels, workflowTemplates } from '../data/workflowTemplates'
import {
  getExecution,
  listExecutions,
  resumeExecution,
  type Execution,
  type ExecutionStatus,
  type ExecutionStepStatus,
  type ExecutionSummary,
} from '../services/executions'
import './ExecutionMonitorPage.css'

type LogStatus = 'success' | 'warning' | 'error' | 'info'
type LogFilter = 'all' | LogStatus
type ExecutionLog = {
  id: string
  time: string
  step: string
  message: string
  status: LogStatus
}

function formatDate(value: string | null) {
  return value ? new Date(value).toLocaleString() : 'Not available'
}

function formatStatus(status: ExecutionStatus | ExecutionStepStatus) {
  return status.charAt(0).toUpperCase() + status.slice(1)
}

function formatLogStatus(status: LogStatus) {
  return status.charAt(0).toUpperCase() + status.slice(1)
}

function getErrorMessage(error: unknown) {
  return error instanceof Error ? error.message : 'Unexpected execution service error.'
}

function getEndTime(execution: ExecutionSummary) {
  return execution.completed_at ?? execution.interrupted_at ?? execution.updated_at
}

function formatDuration(execution: ExecutionSummary, now: number) {
  const started = Date.parse(execution.started_at)
  const ended = execution.status === 'running' ? now : Date.parse(getEndTime(execution))
  if (!Number.isFinite(started) || !Number.isFinite(ended)) return 'Not available'

  const totalSeconds = Math.max(0, Math.floor((ended - started) / 1000))
  const hours = Math.floor(totalSeconds / 3600)
  const minutes = Math.floor((totalSeconds % 3600) / 60)
  const seconds = totalSeconds % 60
  return hours ? `${hours}h ${minutes}m` : `${minutes}m ${seconds}s`
}

function deriveExecutionLogs(execution: Execution): ExecutionLog[] {
  const logs: ExecutionLog[] = [{
    id: `${execution.id}-started`,
    time: execution.started_at,
    step: 'Execution',
    message: `Workflow started · ${execution.workflow_name}`,
    status: 'info',
  }]

  for (const step of execution.steps) {
    if (step.status === 'pending') continue

    const status: LogStatus = step.status === 'completed'
      ? 'success'
      : step.status === 'failed'
        ? 'error'
        : step.status === 'interrupted' || step.status === 'skipped'
          ? 'warning'
          : 'info'
    const message = step.status === 'completed'
      ? 'Step completed · checkpoint saved'
      : step.status === 'failed'
        ? step.last_error ?? 'Step failed'
        : step.status === 'interrupted'
          ? 'Step interrupted before checkpoint'
          : step.status === 'skipped'
            ? 'Step skipped on the selected execution path'
            : 'Step is running'
    logs.push({
      id: `${execution.id}-${step.step_id}-${step.status}-${step.attempts}`,
      time: step.completed_at ?? step.started_at ?? step.updated_at,
      step: step.label,
      message,
      status,
    })
  }

  if (execution.status === 'completed' && execution.completed_at) {
    logs.push({
      id: `${execution.id}-completed`,
      time: execution.completed_at,
      step: 'Execution',
      message: `Workflow completed · ${execution.completed_count}/${execution.step_count} steps`,
      status: 'success',
    })
  } else if (execution.last_error && !execution.steps.some((step) => step.status === 'failed')) {
    logs.push({
      id: `${execution.id}-error`,
      time: execution.updated_at,
      step: 'Execution',
      message: execution.last_error,
      status: 'error',
    })
  } else if (execution.status === 'interrupted') {
    logs.push({
      id: `${execution.id}-interrupted`,
      time: execution.interrupted_at ?? execution.updated_at,
      step: 'Execution',
      message: 'Execution interrupted',
      status: 'warning',
    })
  }

  return logs.sort((left, right) => Date.parse(left.time) - Date.parse(right.time))
}

function asSummary(execution: Execution): ExecutionSummary {
  const { steps: _steps, ...summary } = execution
  return summary
}

function StepStatus({ status }: { status: ExecutionStepStatus }) {
  return <span className={`tracker-step-state tracker-step-state--${status}`}>{formatStatus(status)}</span>
}

export function ExecutionMonitorPage() {
  const [executions, setExecutions] = useState<ExecutionSummary[]>([])
  const [selectedId, setSelectedId] = useState<string | null>(null)
  const [selected, setSelected] = useState<Execution | null>(null)
  const [isLoading, setIsLoading] = useState(true)
  const [isRefreshing, setIsRefreshing] = useState(false)
  const [isResuming, setIsResuming] = useState(false)
  const [apiAvailable, setApiAvailable] = useState<boolean | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [notice, setNotice] = useState<string | null>(null)
  const [logFilter, setLogFilter] = useState<LogFilter>('all')
  const [clearedLogs, setClearedLogs] = useState<{ executionId: string; at: number } | null>(null)
  const [clock, setClock] = useState(Date.now())

  const loadExecutions = useCallback(async () => {
    try {
      const results = await listExecutions()
      setExecutions(results)
      setApiAvailable(true)
      setSelectedId((current) => current && results.some((execution) => execution.id === current)
        ? current
        : results[0]?.id ?? null)
      setError(null)
    } catch (loadError) {
      setApiAvailable(false)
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
    const refreshTimer = window.setInterval(() => { void loadExecutions() }, 2500)
    const clockTimer = window.setInterval(() => setClock(Date.now()), 1000)
    return () => {
      window.clearInterval(refreshTimer)
      window.clearInterval(clockTimer)
    }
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
      } catch (detailError) {
        if (active) {
          setApiAvailable(false)
          setError(getErrorMessage(detailError))
        }
      }
    }

    void loadSelected()
    if (!selectedIsRunning) return () => { active = false }
    const timer = window.setInterval(() => { void loadSelected() }, 1500)
    return () => {
      active = false
      window.clearInterval(timer)
    }
  }, [selectedId, selectedIsRunning])

  const refresh = async () => {
    setIsRefreshing(true)
    setNotice(null)
    await loadExecutions()
    if (selectedId) {
      try {
        setSelected(await getExecution(selectedId))
        setApiAvailable(true)
        setError(null)
      } catch (refreshError) {
        setApiAvailable(false)
        setError(getErrorMessage(refreshError))
      }
    }
    setIsRefreshing(false)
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
      setNotice(`Resume requested from the saved checkpoint${resumed.last_checkpoint ? ` · ${resumed.last_checkpoint.step_label}` : ''}.`)
    } catch (resumeError) {
      setError(getErrorMessage(resumeError))
    } finally {
      setIsResuming(false)
    }
  }

  const activeExecutions = executions.filter((execution) => execution.status === 'running')
  const historyExecutions = executions.filter((execution) => execution.status !== 'running')
  const completedExecutions = executions.filter((execution) => execution.status === 'completed').length
  const failedExecutions = executions.filter((execution) => execution.status === 'failed').length
  const interruptedExecutions = executions.filter((execution) => execution.status === 'interrupted').length
  const selectedExecution = selected?.id === selectedId ? selected : null
  const logs = useMemo(() => selectedExecution ? deriveExecutionLogs(selectedExecution) : [], [selectedExecution])
  const filterCounts: Record<LogFilter, number> = {
    all: logs.length,
    success: logs.filter((log) => log.status === 'success').length,
    warning: logs.filter((log) => log.status === 'warning').length,
    error: logs.filter((log) => log.status === 'error').length,
    info: logs.filter((log) => log.status === 'info').length,
  }
  const filteredLogs = logs.filter((log) => logFilter === 'all' || log.status === logFilter)
  const visibleLogs = selectedExecution && clearedLogs?.executionId === selectedExecution.id
    ? filteredLogs.filter((log) => Date.parse(log.time) > clearedLogs.at)
    : filteredLogs
  const resumable = selectedExecution?.status === 'interrupted' || selectedExecution?.status === 'failed'

  const selectExecution = (executionId: string) => {
    setSelectedId(executionId)
    setNotice(null)
    setLogFilter('all')
  }

  return (
    <section className="tracker-page">
      <header className="tracker-heading">
        <div>
          <span className="tracker-eyebrow"><Icon name="pulse" size={14} /> FEATURE 04 / EXECUTION MONITOR</span>
          <h1>Live Run Tracker &amp; Debugging Suite</h1>
          <p>Follow active runs, inspect persisted step events, and review execution history.</p>
        </div>
        <button className="tracker-refresh" type="button" onClick={() => void refresh()} disabled={isLoading || isRefreshing}>
          <Icon name="refresh" size={15} /> {isRefreshing ? 'Refreshing…' : 'Refresh'}
        </button>
      </header>

      {error && (
        <div className="tracker-alert" role="alert">
          <Icon name="activity" size={16} />
          <span>{apiAvailable === false ? `Execution data unavailable: ${error}` : error}</span>
          {apiAvailable === false && <Link to="/workflow-builder">Open Workflow Builder</Link>}
        </div>
      )}
      {notice && <div className="tracker-notice" role="status">{notice}</div>}

      <div className="tracker-summary" aria-label="Execution summary">
        <article><span>Running now</span><strong>{activeExecutions.length}</strong><small>Active workflows</small></article>
        <article><span>Completed</span><strong>{completedExecutions}</strong><small>Persisted records</small></article>
        <article><span>Failed</span><strong>{failedExecutions}</strong><small>Needs review</small></article>
        <article><span>Interrupted</span><strong>{interruptedExecutions}</strong><small>Checkpoint available</small></article>
      </div>

      <div className="tracker-layout">
        <aside className="tracker-list-column">
          <section className="tracker-panel" aria-label="Currently running workflows">
            <div className="tracker-panel-heading">
              <div><span>LIVE EXECUTIONS</span><small>Updated from the execution API</small></div>
              <span className="tracker-count">{activeExecutions.length.toString().padStart(2, '0')}</span>
            </div>
            {isLoading ? (
              <div className="tracker-empty" role="status">Loading active workflows…</div>
            ) : apiAvailable === false && executions.length === 0 ? (
              <div className="tracker-empty"><Icon name="activity" size={19} /><strong>Live data unavailable</strong><p>Connect to the execution service to view active workflows.</p></div>
            ) : activeExecutions.length ? (
              <div className="tracker-run-list">
                {activeExecutions.map((execution) => (
                  <button type="button" key={execution.id} className={`tracker-run${selectedId === execution.id ? ' is-selected' : ''}`} onClick={() => selectExecution(execution.id)}>
                    <span className="tracker-status tracker-status--running"><i /> Running</span>
                    <strong>{execution.workflow_name}</strong>
                    <small>{execution.current_step_label ?? 'Preparing workflow'} · {formatDuration(execution, clock)}</small>
                    <span className="tracker-progress"><i style={{ width: `${execution.progress}%` }} /></span>
                    <span className="tracker-progress-meta"><span>{execution.completed_count}/{execution.step_count} steps</span><b>{execution.progress}%</b></span>
                  </button>
                ))}
              </div>
            ) : (
              <div className="tracker-empty"><Icon name="pulse" size={19} /><strong>No active workflows</strong><p>Runs started from the Workflow Builder will appear here while in progress.</p></div>
            )}
          </section>

          <section className="tracker-panel" aria-label="Execution history">
            <div className="tracker-panel-heading">
              <div><span>EXECUTION HISTORY</span><small>Completed, failed and interrupted runs</small></div>
              <span className="tracker-count">{historyExecutions.length.toString().padStart(2, '0')}</span>
            </div>
            {isLoading ? (
              <div className="tracker-empty" role="status">Loading execution history…</div>
            ) : apiAvailable === false && executions.length === 0 ? (
              <div className="tracker-empty">History unavailable while the execution service is offline.</div>
            ) : historyExecutions.length ? (
              <div className="tracker-run-list">
                {historyExecutions.map((execution) => (
                  <button type="button" key={execution.id} className={`tracker-run tracker-run--history${selectedId === execution.id ? ' is-selected' : ''}`} onClick={() => selectExecution(execution.id)}>
                    <span className={`tracker-status tracker-status--${execution.status}`}><i />{formatStatus(execution.status)}</span>
                    <strong>{execution.workflow_name}</strong>
                    <small>{formatDate(execution.started_at)}</small>
                    <span className="tracker-progress-meta"><span>{execution.completed_count}/{execution.step_count} steps · {formatDuration(execution, clock)}</span><b>{execution.progress}%</b></span>
                  </button>
                ))}
              </div>
            ) : (
              <div className="tracker-empty"><strong>No execution history yet</strong><p>Completed and failed API records will be listed here.</p><Link to="/workflow-builder">Open Workflow Builder <Icon name="arrow" size={13} /></Link></div>
            )}
          </section>
        </aside>

        <section className="tracker-panel tracker-detail" aria-label="Execution details">
          {!selectedExecution ? (
            <div className="tracker-empty tracker-detail-empty">
              <Icon name="activity" size={22} />
              <strong>{isLoading ? 'Loading execution details' : 'Select a workflow run'}</strong>
              <p>{apiAvailable === false ? 'Run details are unavailable until the execution service responds.' : 'Select an active run or history record to inspect its progress, steps, and logs.'}</p>
            </div>
          ) : (
            <>
              <div className="tracker-detail-heading">
                <div>
                  <span className="tracker-section-kicker">WORKFLOW EXECUTION</span>
                  <h2>{selectedExecution.workflow_name}</h2>
                  <small>Execution ID <code>{selectedExecution.id}</code></small>
                </div>
                <span className={`tracker-status tracker-status--${selectedExecution.status}`}><i />{formatStatus(selectedExecution.status)}</span>
              </div>

              <div className="tracker-detail-progress">
                <div><span>EXECUTION PROGRESS</span><strong>{selectedExecution.progress}%</strong></div>
                <span className="tracker-progress"><i style={{ width: `${selectedExecution.progress}%` }} /></span>
                <small>{selectedExecution.current_step_label ? `Current step · ${selectedExecution.current_step_label}` : 'No step currently running'}</small>
              </div>

              <div className="tracker-metrics">
                <div><span>STARTED</span><strong>{formatDate(selectedExecution.started_at)}</strong></div>
                <div><span>DURATION</span><strong>{formatDuration(selectedExecution, clock)}</strong></div>
                <div><span>COMPLETED</span><strong>{selectedExecution.completed_count} / {selectedExecution.step_count}</strong></div>
              </div>

              {selectedExecution.last_error && (
                <div className="tracker-error-detail" role="alert">
                  <Icon name="activity" size={16} />
                  <div><strong>Execution failure details</strong><p>{selectedExecution.last_error}</p></div>
                </div>
              )}

              <div className="tracker-steps-heading">
                <div><span className="tracker-section-kicker">STEP BREAKDOWN</span><small>Statuses reported by the execution service</small></div>
                {resumable && (
                  <button className="tracker-resume" type="button" onClick={() => void resume()} disabled={isResuming}>
                    <Icon name={isResuming ? 'activity' : 'refresh'} size={14} />{isResuming ? 'Requesting…' : 'Resume from checkpoint'}
                  </button>
                )}
              </div>
              <div className="tracker-step-counts">
                <span><i className="tracker-step-dot tracker-step-dot--completed" />{selectedExecution.steps.filter((step) => step.status === 'completed').length} completed</span>
                <span><i className="tracker-step-dot tracker-step-dot--pending" />{selectedExecution.steps.filter((step) => step.status === 'pending').length} pending</span>
                <span><i className="tracker-step-dot tracker-step-dot--failed" />{selectedExecution.steps.filter((step) => step.status === 'failed').length} failed</span>
              </div>
              <ol className="tracker-steps">
                {selectedExecution.steps.map((step) => (
                  <li key={step.step_id} className={`tracker-step tracker-step--${step.status}`}>
                    <span className="tracker-step-index">{step.status === 'completed' ? <Icon name="check" size={12} /> : String(step.step_index + 1).padStart(2, '0')}</span>
                    <div className="tracker-step-copy">
                      <strong>{step.label || workflowNodeLabels[step.kind]}</strong>
                      <small>{step.status === 'failed'
                        ? step.last_error ?? 'No error detail was provided.'
                        : step.status === 'completed'
                          ? `Completed ${formatDate(step.completed_at)}`
                          : step.status === 'running'
                            ? `Started ${formatDate(step.started_at)}`
                            : step.status === 'interrupted'
                              ? `Interrupted ${formatDate(step.updated_at)}`
                              : step.status === 'skipped'
                                ? 'Skipped on the selected execution path'
                                : 'Waiting to run'}</small>
                    </div>
                    <StepStatus status={step.status} />
                  </li>
                ))}
              </ol>
              <div className="tracker-detail-links">
                <Link to="/recovery">Open Recovery Center <Icon name="arrow" size={13} /></Link>
                <span>Resume is available only for failed or interrupted records supported by the API.</span>
              </div>
            </>
          )}
        </section>
      </div>

      <section className="tracker-panel tracker-logs-panel" aria-label="Execution logs">
        <div className="tracker-logs-heading">
          <div>
            <span className="tracker-section-kicker">LIVE EXECUTION LOGS</span>
            <h2>{selectedExecution ? selectedExecution.workflow_name : 'Select an execution to inspect its logs'}</h2>
            <small>Events are derived from persisted execution step timestamps and statuses; no separate server log API is available.</small>
          </div>
          <button className="tracker-clear" type="button" onClick={() => selectedExecution && setClearedLogs({ executionId: selectedExecution.id, at: Date.now() })} disabled={!selectedExecution || visibleLogs.length === 0}>
            Clear visible logs
          </button>
        </div>
        <div className="tracker-log-filters" role="group" aria-label="Filter logs by status">
          {(['all', 'success', 'warning', 'error', 'info'] as const).map((filter) => (
            <button type="button" key={filter} className={logFilter === filter ? 'is-active' : ''} aria-pressed={logFilter === filter} onClick={() => setLogFilter(filter)}>
              {filter === 'all' ? 'All' : formatLogStatus(filter)} <span>{filterCounts[filter]}</span>
            </button>
          ))}
        </div>
        {!selectedExecution ? (
          <div className="tracker-log-empty">{apiAvailable === false ? 'Log data unavailable because the execution API could not be reached.' : 'Select a workflow run to view its persisted step events.'}</div>
        ) : visibleLogs.length ? (
          <ol className="tracker-log-list">
            {visibleLogs.map((log) => (
              <li key={log.id} className={`tracker-log tracker-log--${log.status}`}>
                <time dateTime={log.time}>{formatDate(log.time)}</time>
                <span className="tracker-log-status">{formatLogStatus(log.status)}</span>
                <strong>{log.step}</strong>
                <span>{log.message}</span>
              </li>
            ))}
          </ol>
        ) : (
          <div className="tracker-log-empty">{clearedLogs?.executionId === selectedExecution.id ? 'Visible log entries cleared. Persisted execution records are unchanged.' : `No ${logFilter === 'all' ? '' : `${logFilter} `}events for this execution.`}</div>
        )}
      </section>

      <section className="tracker-templates" aria-labelledby="tracker-templates-title">
        <div className="tracker-templates-heading">
          <div><span className="tracker-section-kicker">START FROM A TEMPLATE</span><h2 id="tracker-templates-title">Workflow templates</h2><p>Choose a starter graph and open it directly in the existing Visual Workflow Builder.</p></div>
        </div>
        <div className="tracker-template-grid">
          {workflowTemplates.map((template) => (
            <article className="tracker-template-card" key={template.id}>
              <div className="tracker-template-icon"><Icon name="workflow" size={18} /></div>
              <h3>{template.name}</h3>
              <p>{template.description}</p>
              <details>
                <summary>View template details</summary>
                <ol>{template.steps.map((step, index) => <li key={`${template.id}-${step}-${index}`}>{step}</li>)}</ol>
              </details>
              <Link className="tracker-template-link" to={`/workflow-builder?template=${encodeURIComponent(template.id)}`}>
                Open in Workflow Builder <Icon name="arrow" size={14} />
              </Link>
            </article>
          ))}
        </div>
        <p className="tracker-template-note"><Icon name="shield" size={14} /> Templates are workflow definitions, not execution records. They do not run automatically.</p>
      </section>
    </section>
  )
}
