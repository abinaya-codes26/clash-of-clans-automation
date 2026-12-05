export type ExecutionStatus = 'running' | 'interrupted' | 'completed' | 'failed'
export type ExecutionStepStatus = 'pending' | 'running' | 'completed' | 'interrupted' | 'failed' | 'skipped'
export type WorkflowNodeKind =
  | 'start'
  | 'checkArmy'
  | 'searchOpponent'
  | 'checkLoot'
  | 'condition'
  | 'attack'
  | 'returnHome'
  | 'retrainArmy'
  | 'end'

export type ExecutionCheckpoint = {
  step_id: string
  step_label: string
  saved_at: string
  completed_steps: string[]
  next_step_id: string | null
}

export type ExecutionStep = {
  step_id: string
  step_index: number
  label: string
  kind: WorkflowNodeKind
  status: ExecutionStepStatus
  will_execute: boolean
  attempts: number
  started_at: string | null
  completed_at: string | null
  updated_at: string
  last_error: string | null
}

export type ExecutionSummary = {
  id: string
  workflow_id: string
  workflow_name: string
  status: ExecutionStatus
  current_step_id: string | null
  current_step_label: string | null
  completed_steps: string[]
  last_checkpoint: ExecutionCheckpoint | null
  started_at: string
  updated_at: string
  completed_at: string | null
  interrupted_at: string | null
  resumed_at: string | null
  last_error: string | null
  step_count: number
  completed_count: number
  progress: number
}

export type Execution = ExecutionSummary & {
  steps: ExecutionStep[]
}

export type StartExecutionRequest = {
  workflow_id: string
  name: string
  nodes: {
    id: string
    kind: WorkflowNodeKind
    label: string
    config: Record<string, string | number | boolean>
  }[]
  connections: {
    id: string
    source: string
    target: string
    source_handle: string | null
  }[]
}

export class ExecutionApiError extends Error {
  constructor(message: string, readonly status: number) {
    super(message)
    this.name = 'ExecutionApiError'
  }
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return Boolean(value && typeof value === 'object' && !Array.isArray(value))
}

function getErrorMessage(body: unknown): string | undefined {
  if (!isRecord(body)) return undefined
  if (typeof body.detail === 'string') return body.detail
  if (Array.isArray(body.errors)) {
    const firstError = body.errors[0]
    if (isRecord(firstError) && typeof firstError.message === 'string') return firstError.message
  }
  return undefined
}

async function requestJson<T>(path: string, init?: RequestInit): Promise<T> {
  let response: Response
  try {
    response = await fetch(path, {
      ...init,
      headers: {
        Accept: 'application/json',
        ...(init?.body ? { 'Content-Type': 'application/json' } : {}),
        ...init?.headers,
      },
    })
  } catch (error) {
    const message = error instanceof Error ? error.message : 'Network request failed.'
    throw new ExecutionApiError(`Could not reach the recovery service: ${message}`, 0)
  }

  let body: unknown
  try {
    body = await response.json()
  } catch {
    throw new ExecutionApiError('The recovery service returned an unreadable response.', response.status)
  }

  if (!response.ok) {
    throw new ExecutionApiError(
      getErrorMessage(body) ?? `The recovery service returned HTTP ${response.status}.`,
      response.status,
    )
  }

  return body as T
}

export function startExecution(workflow: StartExecutionRequest, idempotencyKey: string): Promise<Execution> {
  return requestJson('/api/executions', {
    method: 'POST',
    headers: { 'Idempotency-Key': idempotencyKey },
    body: JSON.stringify(workflow),
  })
}

export function listExecutions(limit = 50): Promise<ExecutionSummary[]> {
  return requestJson(`/api/executions?limit=${limit}`)
}

export function getExecution(executionId: string): Promise<Execution> {
  return requestJson(`/api/executions/${encodeURIComponent(executionId)}`)
}

export function resumeExecution(executionId: string): Promise<Execution> {
  return requestJson(`/api/executions/${encodeURIComponent(executionId)}/resume`, { method: 'POST' })
}
