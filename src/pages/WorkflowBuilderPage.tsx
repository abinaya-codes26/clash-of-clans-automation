import { useCallback, useEffect, useMemo, useRef, useState, type ChangeEvent, type DragEvent } from 'react'
import { useSearchParams } from 'react-router-dom'
import {
  addEdge,
  Background,
  BackgroundVariant,
  Controls,
  Handle,
  MarkerType,
  MiniMap,
  Position,
  ReactFlow,
  ReactFlowProvider,
  useEdgesState,
  useNodesState,
  useReactFlow,
  type Connection,
  type Edge,
  type Node,
  type NodeProps,
} from '@xyflow/react'
import '@xyflow/react/dist/style.css'
import { Icon } from '../components/Icon'
import type { IconName } from '../data/features'
import { workflowTemplates, type WorkflowNodeKind, type WorkflowTemplate } from '../data/workflowTemplates'
import {
  ExecutionApiError,
  getExecution,
  startExecution,
  validateExecution,
  type Execution as PersistedExecution,
  type ExecutionStepStatus,
  type StartExecutionRequest,
  type WorkflowValidationError,
} from '../services/executions'
import './WorkflowBuilderPage.css'

type Value = string | number | boolean
type NodeKind = WorkflowNodeKind
type ExecutionStatus = ExecutionStepStatus
type FieldDefinition = {
  key: string
  label: string
  type: 'number' | 'text' | 'select' | 'toggle'
  min?: number
  max?: number
  step?: number
  options?: { label: string; value: string }[]
}
type NodeDefinition = {
  label: string
  description: string
  icon: IconName
  group: 'Triggers' | 'Checks' | 'Flow control' | 'Actions'
  defaults: Record<string, Value>
  fields: FieldDefinition[]
}
type WorkflowNodeData = {
  kind: NodeKind
  label: string
  description: string
  config: Record<string, Value>
  status: ExecutionStatus
}
type WorkflowNode = Node<WorkflowNodeData, 'workflow'>
type RunLog = { id: string; time: string; node: string; message: string; status: ExecutionStatus }
type StoredWorkflow = { workflowId?: string; name: string; nodes: WorkflowNode[]; edges: Edge[]; savedAt: string }

const STORAGE_KEY = 'raidflow.workflow-builder.v1'
const DRAG_MIME = 'application/raidflow-node'

function createWorkflowId() {
  return globalThis.crypto?.randomUUID?.() ?? `workflow-${Date.now()}-${Math.random().toString(36).slice(2)}`
}

function formatExecutionTime(value: string | null) {
  return value ? formatTime(new Date(value)) : formatTime()
}

const nodeDefinitions: Record<NodeKind, NodeDefinition> = {
  start: {
    label: 'Start',
    description: 'Starts the workflow.',
    icon: 'play',
    group: 'Triggers',
    defaults: { trigger: 'manual' },
    fields: [{ key: 'trigger', label: 'Start method', type: 'select', options: [{ label: 'Manual', value: 'manual' }, { label: 'Scheduled', value: 'scheduled' }] }],
  },
  checkArmy: {
    label: 'Check Army',
    description: 'Checks whether the army is ready.',
    icon: 'shield',
    group: 'Checks',
    defaults: { minimumTroops: 4, minimumHeroHealth: 80 },
    fields: [
      { key: 'minimumTroops', label: 'Minimum troops ready', type: 'number', min: 1, max: 300 },
      { key: 'minimumHeroHealth', label: 'Minimum hero health', type: 'number', min: 0, max: 100, step: 5 },
    ],
  },
  searchOpponent: {
    label: 'Search Opponent',
    description: 'Represents searching for an opponent.',
    icon: 'activity',
    group: 'Actions',
    defaults: { searchStrategy: 'balanced', searchTimeout: 60 },
    fields: [
      { key: 'searchStrategy', label: 'Search strategy', type: 'select', options: [{ label: 'Balanced', value: 'balanced' }, { label: 'Resources first', value: 'resources' }, { label: 'Trophies first', value: 'trophies' }] },
      { key: 'searchTimeout', label: 'Search timeout (sec)', type: 'number', min: 10, max: 300, step: 10 },
    ],
  },
  checkLoot: {
    label: 'Check Loot',
    description: 'Checks minimum Gold and Elixir requirements.',
    icon: 'layers',
    group: 'Checks',
    defaults: { minimumGold: 100000, minimumElixir: 100000, includeDarkElixir: false },
    fields: [
      { key: 'minimumGold', label: 'Minimum Gold', type: 'number', min: 0, max: 10000000, step: 10000 },
      { key: 'minimumElixir', label: 'Minimum Elixir', type: 'number', min: 0, max: 10000000, step: 10000 },
      { key: 'includeDarkElixir', label: 'Include Dark Elixir', type: 'toggle' },
    ],
  },
  condition: {
    label: 'Condition',
    description: 'Creates YES and NO execution branches.',
    icon: 'workflow',
    group: 'Flow control',
    defaults: { check: 'lootSufficient', simulatedOutcome: 'yes' },
    fields: [
      { key: 'check', label: 'Evaluate', type: 'select', options: [{ label: 'Loot is sufficient', value: 'lootSufficient' }, { label: 'Army is ready', value: 'armyReady' }, { label: 'Always continue', value: 'always' }] },
      { key: 'simulatedOutcome', label: 'Simulated outcome', type: 'select', options: [{ label: 'YES branch', value: 'yes' }, { label: 'NO branch', value: 'no' }] },
    ],
  },
  attack: {
    label: 'Attack',
    description: 'Represents an attack in the simulated workflow.',
    icon: 'bolt',
    group: 'Actions',
    defaults: { deploymentPattern: 'balanced', simulatedDuration: 45 },
    fields: [
      { key: 'deploymentPattern', label: 'Deployment pattern', type: 'select', options: [{ label: 'Balanced', value: 'balanced' }, { label: 'Perimeter', value: 'perimeter' }, { label: 'Focused', value: 'focused' }] },
      { key: 'simulatedDuration', label: 'Simulated duration (sec)', type: 'number', min: 5, max: 180, step: 5 },
    ],
  },
  returnHome: {
    label: 'Return Home',
    description: 'Represents returning to the village.',
    icon: 'refresh',
    group: 'Actions',
    defaults: { waitForResults: true },
    fields: [{ key: 'waitForResults', label: 'Wait for raid results', type: 'toggle' }],
  },
  retrainArmy: {
    label: 'Retrain Army',
    description: 'Represents preparing the next army.',
    icon: 'layers',
    group: 'Actions',
    defaults: { trainingPreset: 'saved', queueSpells: true },
    fields: [
      { key: 'trainingPreset', label: 'Training preset', type: 'select', options: [{ label: 'Saved army', value: 'saved' }, { label: 'Ground army', value: 'ground' }, { label: 'Air army', value: 'air' }] },
      { key: 'queueSpells', label: 'Queue spells', type: 'toggle' },
    ],
  },
  end: {
    label: 'End',
    description: 'Completes the workflow.',
    icon: 'check',
    group: 'Flow control',
    defaults: { outcome: 'complete' },
    fields: [{ key: 'outcome', label: 'Final status', type: 'select', options: [{ label: 'Complete', value: 'complete' }, { label: 'Stop safely', value: 'stopped' }] }],
  },
}

const nodeGroups: { name: NodeDefinition['group']; kinds: NodeKind[] }[] = [
  { name: 'Triggers', kinds: ['start'] },
  { name: 'Checks', kinds: ['checkArmy', 'checkLoot'] },
  { name: 'Actions', kinds: ['searchOpponent', 'attack', 'returnHome', 'retrainArmy'] },
  { name: 'Flow control', kinds: ['condition', 'end'] },
]

function createNode(id: string, kind: NodeKind, position: { x: number; y: number }): WorkflowNode {
  const definition = nodeDefinitions[kind]
  return {
    id,
    type: 'workflow',
    position,
    data: {
      kind,
      label: definition.label,
      description: definition.description,
      config: { ...definition.defaults },
      status: 'pending',
    },
  }
}

function createStarterNodes(): WorkflowNode[] {
  return [
    createNode('start-1', 'start', { x: 0, y: 0 }),
    createNode('army-1', 'checkArmy', { x: 200, y: 0 }),
    createNode('search-1', 'searchOpponent', { x: 400, y: 0 }),
    createNode('loot-1', 'checkLoot', { x: 400, y: 150 }),
    createNode('condition-1', 'condition', { x: 200, y: 150 }),
    createNode('attack-1', 'attack', { x: 0, y: 300 }),
    createNode('home-1', 'returnHome', { x: 200, y: 300 }),
    createNode('retrain-1', 'retrainArmy', { x: 400, y: 300 }),
    createNode('end-1', 'end', { x: 600, y: 300 }),
  ]
}

function createTemplateNodes(template: WorkflowTemplate): WorkflowNode[] {
  return template.nodes.map((node) => createNode(node.id, node.kind, { x: node.x, y: node.y }))
}

function createWorkflowEdge(id: string, source: string, target: string, sourceHandle?: string, label?: string): Edge {
  return {
    id,
    source,
    target,
    sourceHandle,
    type: 'smoothstep',
    label,
    animated: false,
    style: { stroke: '#7785A8', strokeWidth: 1.7 },
    markerEnd: { type: MarkerType.ArrowClosed, color: '#7785A8' },
    labelStyle: { fill: '#D5D9E7', fontSize: 10, fontWeight: 700 },
    labelBgStyle: { fill: '#111A32', fillOpacity: 0.96 },
    labelBgPadding: [6, 3],
  }
}

function createStarterEdges(): Edge[] {
  return [
    createWorkflowEdge('edge-start-army', 'start-1', 'army-1'),
    createWorkflowEdge('edge-army-search', 'army-1', 'search-1'),
    createWorkflowEdge('edge-search-loot', 'search-1', 'loot-1'),
    createWorkflowEdge('edge-loot-condition', 'loot-1', 'condition-1'),
    createWorkflowEdge('edge-condition-attack', 'condition-1', 'attack-1', 'yes', 'YES'),
    createWorkflowEdge('edge-condition-home', 'condition-1', 'home-1', 'no', 'NO'),
    createWorkflowEdge('edge-attack-home', 'attack-1', 'home-1'),
    createWorkflowEdge('edge-home-retrain', 'home-1', 'retrain-1'),
    createWorkflowEdge('edge-retrain-end', 'retrain-1', 'end-1'),
  ]
}

function createTemplateEdges(template: WorkflowTemplate): Edge[] {
  return template.connections.map((connection) => createWorkflowEdge(
    connection.id,
    connection.source,
    connection.target,
    connection.sourceHandle,
    connection.label,
  ))
}

function WorkflowNodeView({ data, selected }: NodeProps<WorkflowNode>) {
  return (
    <div className={`workflow-node workflow-node--${data.kind}${selected ? ' is-selected' : ''}${data.status !== 'pending' ? ` is-${data.status}` : ''}`}>
      {data.kind !== 'start' && <Handle type="target" position={Position.Top} className="workflow-handle" />}
      <div className="workflow-node-heading">
        <span className="workflow-node-icon"><Icon name={nodeDefinitions[data.kind].icon} size={17} /></span>
        <span className="workflow-node-status" aria-label={`${data.status} status`}>
          {data.status === 'running' ? <span className="status-pulse" /> : data.status === 'completed' ? <Icon name="check" size={12} /> : null}
        </span>
      </div>
      <strong className="workflow-node-label">{data.label}</strong>
      <small className="workflow-node-description">{data.description}</small>
      {data.kind === 'condition' ? (
        <div className="condition-ports">
          <span>YES</span>
          <span>NO</span>
          <Handle type="source" id="yes" position={Position.Bottom} className="workflow-handle condition-handle condition-handle--yes" />
          <Handle type="source" id="no" position={Position.Bottom} className="workflow-handle condition-handle condition-handle--no" />
        </div>
      ) : data.kind !== 'end' && <Handle type="source" position={Position.Bottom} className="workflow-handle" />}
    </div>
  )
}

const nodeTypes = { workflow: WorkflowNodeView }

function isNodeKind(value: string): value is NodeKind {
  return Object.prototype.hasOwnProperty.call(nodeDefinitions, value)
}

function formatTime(date = new Date()) {
  return date.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit', second: '2-digit' })
}

function isStoredWorkflow(value: unknown): value is StoredWorkflow {
  if (!value || typeof value !== 'object') return false
  const saved = value as Partial<StoredWorkflow>
  return typeof saved.name === 'string'
    && Array.isArray(saved.nodes)
    && saved.nodes.every((node) => Boolean(
      node
      && typeof node.id === 'string'
      && node.type === 'workflow'
      && node.position
      && Number.isFinite(node.position.x)
      && Number.isFinite(node.position.y)
      && node.data
      && isNodeKind(node.data.kind)
      && node.data.config
      && typeof node.data.config === 'object',
    ))
    && Array.isArray(saved.edges)
    && saved.edges.every((edge) => Boolean(edge && typeof edge.id === 'string' && typeof edge.source === 'string' && typeof edge.target === 'string'))
    && typeof saved.savedAt === 'string'
}

function FieldControl({
  field,
  value,
  onChange,
}: {
  field: FieldDefinition
  value: Value
  onChange: (value: Value) => void
}) {
  if (field.type === 'toggle') {
    return (
      <button
        className={`builder-toggle${value ? ' is-on' : ''}`}
        type="button"
        role="switch"
        aria-checked={Boolean(value)}
        onClick={() => onChange(!value)}
      >
        <span />
      </button>
    )
  }

  if (field.type === 'select') {
    return (
      <select value={String(value)} onChange={(event) => onChange(event.target.value)}>
        {field.options?.map((option) => <option value={option.value} key={option.value}>{option.label}</option>)}
      </select>
    )
  }

  return (
    <input
      type={field.type}
      min={field.min}
      max={field.max}
      step={field.step}
      value={String(value)}
      onChange={(event: ChangeEvent<HTMLInputElement>) => onChange(field.type === 'number' ? event.target.valueAsNumber || 0 : event.target.value)}
    />
  )
}

function BuilderWorkspace() {
  const [searchParams] = useSearchParams()
  const templateId = searchParams.get('template')
  const selectedTemplate = workflowTemplates.find((template) => template.id === templateId)
  const [nodes, setNodes, onNodesChange] = useNodesState<WorkflowNode>(selectedTemplate ? createTemplateNodes(selectedTemplate) : createStarterNodes())
  const [edges, setEdges, onEdgesChange] = useEdgesState<Edge>(selectedTemplate ? createTemplateEdges(selectedTemplate) : createStarterEdges())
  const [workflowName, setWorkflowName] = useState(selectedTemplate?.name ?? 'My Raid Workflow')
  const [workflowId, setWorkflowId] = useState<string>(() => createWorkflowId())
  const [selectedNodeId, setSelectedNodeId] = useState<string | null>(null)
  const [saveMessage, setSaveMessage] = useState('All changes are local until saved')
  const [isRunning, setIsRunning] = useState(false)
  const [runProgress, setRunProgress] = useState(0)
  const [validationErrors, setValidationErrors] = useState<WorkflowValidationError[]>([])
  const [currentStep, setCurrentStep] = useState('Ready to run')
  const [logs, setLogs] = useState<RunLog[]>([
    { id: 'initial-log', time: formatTime(), node: 'System', message: 'Workflow builder ready. This is a simulated run.', status: 'pending' },
  ])
  const idCounter = useRef(0)
  const executionToken = useRef(0)
  const pendingRequestKey = useRef<string | null>(null)
  const canvasRef = useRef<HTMLDivElement>(null)
  const { screenToFlowPosition, fitView } = useReactFlow()
  const selectedNode = nodes.find((node) => node.id === selectedNodeId) ?? null
  const workflowStats = useMemo(() => ({ nodes: nodes.length, connections: edges.length }), [nodes.length, edges.length])

  useEffect(() => {
    if (selectedTemplate) {
      setWorkflowId(createWorkflowId())
      setWorkflowName(selectedTemplate.name)
      setNodes(createTemplateNodes(selectedTemplate))
      setEdges(createTemplateEdges(selectedTemplate))
      setSaveMessage(`Loaded ${selectedTemplate.name} · Save to keep it`)
      return
    }

    try {
      const raw = window.localStorage.getItem(STORAGE_KEY)
      if (!raw) return
      const saved: unknown = JSON.parse(raw)
      if (!isStoredWorkflow(saved)) throw new Error('Saved workflow has an unsupported format.')
      setWorkflowId(saved.workflowId || createWorkflowId())
      setWorkflowName(saved.name)
      setNodes(saved.nodes)
      setEdges(saved.edges)
      setSaveMessage(`Restored saved workflow · ${new Date(saved.savedAt).toLocaleString()}`)
    } catch (error) {
      const reason = error instanceof Error ? error.message : 'Unknown storage error'
      setSaveMessage(`Could not restore saved workflow: ${reason}`)
    }
  }, [selectedTemplate, setEdges, setNodes])

  useEffect(() => () => { executionToken.current += 1 }, [])

  const appendLog = useCallback((node: string, message: string, status: ExecutionStatus) => {
    setLogs((current) => [...current, { id: `${Date.now()}-${Math.random()}`, time: formatTime(), node, message, status }].slice(-30))
  }, [])

  const addNode = useCallback((kind: NodeKind, position?: { x: number; y: number }) => {
    idCounter.current += 1
    const id = `${kind}-${Date.now()}-${idCounter.current}`
    const bounds = canvasRef.current?.getBoundingClientRect()
    const targetPosition = position ?? screenToFlowPosition({
      x: (bounds?.left ?? 0) + (bounds?.width ?? window.innerWidth) / 2,
      y: (bounds?.top ?? 0) + (bounds?.height ?? window.innerHeight) / 2,
    })
    const newNode = createNode(id, kind, targetPosition)
    setNodes((current) => [...current, newNode])
    setSelectedNodeId(id)
    setSaveMessage('Unsaved changes')
  }, [screenToFlowPosition, setNodes])

  const onDrop = useCallback((event: DragEvent<HTMLDivElement>) => {
    event.preventDefault()
    const kind = event.dataTransfer.getData(DRAG_MIME)
    if (!isNodeKind(kind)) return
    addNode(kind, screenToFlowPosition({ x: event.clientX, y: event.clientY }))
  }, [addNode, screenToFlowPosition])

  const onDragOver = useCallback((event: DragEvent<HTMLDivElement>) => {
    event.preventDefault()
    event.dataTransfer.dropEffect = 'copy'
  }, [])

  const onConnect = useCallback((connection: Connection) => {
    const branchLabel = connection.sourceHandle?.toUpperCase()
    const edge: Edge = {
      ...connection,
      id: `edge-${Date.now()}-${idCounter.current++}`,
      type: 'smoothstep',
      label: branchLabel,
      style: { stroke: '#7785A8', strokeWidth: 1.7 },
      markerEnd: { type: MarkerType.ArrowClosed, color: '#7785A8' },
      labelStyle: { fill: '#D5D9E7', fontSize: 10, fontWeight: 700 },
      labelBgStyle: { fill: '#111A32', fillOpacity: 0.96 },
      labelBgPadding: [6, 3],
    }
    setEdges((current) => addEdge(edge, current))
    setSaveMessage('Unsaved changes')
  }, [setEdges])

  const updateSelectedNode = useCallback((update: (node: WorkflowNode) => WorkflowNode) => {
    if (!selectedNodeId) return
    setNodes((current) => current.map((node) => node.id === selectedNodeId ? update(node) : node))
    setSaveMessage('Unsaved changes')
  }, [selectedNodeId, setNodes])

  const updateNodeConfig = useCallback((key: string, value: Value) => {
    updateSelectedNode((node) => ({ ...node, data: { ...node.data, config: { ...node.data.config, [key]: value } } }))
  }, [updateSelectedNode])

  const updateNodeLabel = useCallback((label: string) => {
    updateSelectedNode((node) => ({ ...node, data: { ...node.data, label } }))
  }, [updateSelectedNode])

  const deleteSelectedNode = useCallback(() => {
    if (!selectedNodeId) return
    setNodes((current) => current.filter((node) => node.id !== selectedNodeId))
    setEdges((current) => current.filter((edge) => edge.source !== selectedNodeId && edge.target !== selectedNodeId))
    setSelectedNodeId(null)
    setSaveMessage('Unsaved changes')
  }, [selectedNodeId, setEdges, setNodes])

  const saveWorkflow = useCallback(() => {
    const saved: StoredWorkflow = { workflowId, name: workflowName, nodes, edges, savedAt: new Date().toISOString() }
    try {
      window.localStorage.setItem(STORAGE_KEY, JSON.stringify(saved))
      setSaveMessage(`Saved at ${formatTime()}`)
    } catch (error) {
      const reason = error instanceof Error ? error.message : 'Unknown storage error'
      setSaveMessage(`Save failed: ${reason}`)
    }
  }, [edges, nodes, workflowId, workflowName])

  const resetWorkflow = useCallback(() => {
    executionToken.current += 1
    pendingRequestKey.current = null
    setNodes(createStarterNodes())
    setEdges(createStarterEdges())
    setWorkflowName('My Raid Workflow')
    setSelectedNodeId(null)
    setIsRunning(false)
    setRunProgress(0)
    setCurrentStep('Workflow reset to the starter template')
    setLogs([{ id: `reset-${Date.now()}`, time: formatTime(), node: 'System', message: 'Starter workflow restored.', status: 'pending' }])
    try {
      window.localStorage.removeItem(STORAGE_KEY)
      setSaveMessage('Starter template restored')
    } catch (error) {
      const reason = error instanceof Error ? error.message : 'Unknown storage error'
      setSaveMessage(`Workflow reset, but saved copy could not be removed: ${reason}`)
    }
    requestAnimationFrame(() => { void fitView({ padding: 0.2, duration: 250 }) })
  }, [fitView, setEdges, setNodes])

  const applyExecution = useCallback((execution: PersistedExecution) => {
    const statuses = new Map(execution.steps.map((step) => [step.step_id, step.status]))
    setNodes((current) => current.map((node) => {
      const status = statuses.get(node.id)
      return status ? { ...node, data: { ...node.data, status } } : node
    }))
    setRunProgress(execution.progress)
    setIsRunning(execution.status === 'running')

    if (execution.status === 'completed') setCurrentStep('Simulation complete')
    else if (execution.status === 'interrupted') setCurrentStep(`Interrupted · ${execution.current_step_label ?? 'Execution paused'}`)
    else if (execution.status === 'failed') setCurrentStep(`Failed · ${execution.current_step_label ?? 'Execution stopped'}`)
    else setCurrentStep(`Running · ${execution.current_step_label ?? 'Preparing workflow'}`)

    const nextLogs: RunLog[] = [{
      id: `${execution.id}-started`,
      time: formatExecutionTime(execution.started_at),
      node: 'System',
      message: `Persisted execution · ${execution.status}`,
      status: execution.status,
    }]
    execution.steps.forEach((step) => {
      if (!step.will_execute || step.status === 'pending') return
      const message = step.status === 'completed'
        ? `Checkpoint saved after ${step.attempts} attempt${step.attempts === 1 ? '' : 's'}`
        : step.status === 'running'
          ? 'Execution in progress'
          : step.status === 'interrupted'
            ? 'Interrupted before checkpoint'
            : step.status === 'failed'
              ? step.last_error ?? 'Execution failed'
              : 'Not on the selected execution path'
      const logStatus = step.status
      nextLogs.push({
        id: `${execution.id}-${step.step_id}-${step.status}-${step.attempts}`,
        time: formatExecutionTime(step.completed_at ?? step.started_at ?? step.updated_at),
        node: step.label,
        message,
        status: logStatus,
      })
    })
    setLogs(nextLogs.slice(-30))
  }, [setNodes])

  const pollExecution = useCallback(async (executionId: string, token: number) => {
    while (executionToken.current === token) {
      try {
        const execution = await getExecution(executionId)
        if (executionToken.current !== token) return
        applyExecution(execution)
        if (execution.status !== 'running') return
        await new Promise((resolve) => window.setTimeout(resolve, 500))
      } catch (error) {
        if (executionToken.current !== token) return
        if (error instanceof ExecutionApiError && error.status === 0) {
          setCurrentStep('Connection lost · retrying status updates')
          await new Promise((resolve) => window.setTimeout(resolve, 1500))
          continue
        }
        throw error
      }
    }
  }, [applyExecution])

  const runWorkflow = useCallback(async () => {
    if (!nodes.length) {
      setCurrentStep('Add at least one node before running')
      return
    }

    const token = ++executionToken.current
    setIsRunning(true)
    setValidationErrors([])
    setCurrentStep('Validating workflow before simulation')
    setLogs([{ id: `validation-${Date.now()}`, time: formatTime(), node: 'System', message: 'Checking workflow configuration and connections.', status: 'running' }])
    const request: StartExecutionRequest = {
      workflow_id: workflowId,
      name: workflowName.trim() || 'My Raid Workflow',
      nodes: nodes.map((node) => ({
        id: node.id,
        kind: node.data.kind,
        label: node.data.label,
        config: node.data.config,
      })),
      connections: edges.map((edge) => ({
        id: edge.id,
        source: edge.source,
        target: edge.target,
        source_handle: edge.sourceHandle ?? null,
      })),
    }

    try {
      const validation = await validateExecution(request)
      if (executionToken.current !== token) return
      if (!validation.valid) {
        setValidationErrors(validation.errors)
        setIsRunning(false)
        setCurrentStep(validation.errors.length
          ? `Workflow validation failed · ${validation.errors.length} issue${validation.errors.length === 1 ? '' : 's'}`
          : 'Workflow validation failed without error details')
        setLogs(validation.errors.length
          ? validation.errors.map<RunLog>((error, index) => ({
            id: `validation-${token}-${index}`,
            time: formatTime(),
            node: error.code,
            message: error.field ? `${error.field}: ${error.message}` : error.message,
            status: 'failed',
          }))
          : [{ id: `validation-${token}`, time: formatTime(), node: 'Validation', message: 'The service reported an invalid workflow without error details.', status: 'failed' }])
        return
      }

      setRunProgress(0)
      setCurrentStep('Submitting workflow to the recovery service')
      setLogs([{ id: `run-${Date.now()}`, time: formatTime(), node: 'System', message: 'Creating a persistent simulated execution.', status: 'running' }])
      setNodes((current) => current.map((node) => ({ ...node, data: { ...node.data, status: 'pending' } })))

      const idempotencyKey = pendingRequestKey.current ?? createWorkflowId()
      pendingRequestKey.current = idempotencyKey
      const execution = await startExecution(request, idempotencyKey)
      if (executionToken.current !== token) return
      pendingRequestKey.current = null
      applyExecution(execution)
      await pollExecution(execution.id, token)
    } catch (error) {
      if (executionToken.current !== token) return
      const message = error instanceof Error ? error.message : 'Unknown recovery service error'
      setIsRunning(false)
      setCurrentStep(`Validation or execution unavailable · ${message}`)
      appendLog('Recovery service', message, 'failed')
    }
  }, [appendLog, applyExecution, edges, nodes, pollExecution, setNodes, workflowId, workflowName])

  const onPaletteDragStart = useCallback((event: DragEvent<HTMLButtonElement>, kind: NodeKind) => {
    event.dataTransfer.setData(DRAG_MIME, kind)
    event.dataTransfer.effectAllowed = 'copy'
  }, [])

  const logStatusText = (status: ExecutionStatus) => status === 'completed'
    ? 'Done'
    : status === 'running'
      ? 'Running'
      : status === 'failed'
        ? 'Failed'
        : status === 'interrupted'
          ? 'Interrupted'
          : status === 'skipped'
            ? 'Skipped'
            : 'Pending'

  return (
    <section className="workflow-builder-page">
      <div className="builder-heading">
        <div><span className="builder-eyebrow">FEATURE 01 <i /> VISUAL AUTOMATION</span><h1>Visual Workflow Builder</h1><p>Design, connect and simulate your raid workflow.</p></div>
        <span className="builder-simulation-badge"><span /> SIMULATION MODE</span>
      </div>

      <div className="builder-toolbar">
        <label className="workflow-name-field">
          <span>WORKFLOW NAME</span>
          <input value={workflowName} onChange={(event) => { setWorkflowName(event.target.value); setSaveMessage('Unsaved changes') }} aria-label="Workflow name" />
        </label>
        <div className="toolbar-meta"><span className="toolbar-status-dot" /> {saveMessage}</div>
        <div className="builder-toolbar-actions">
          <button type="button" className="builder-button builder-button--quiet" onClick={resetWorkflow} disabled={isRunning}><Icon name="refresh" size={15} /> Reset</button>
          <button type="button" className="builder-button builder-button--quiet" onClick={saveWorkflow}><Icon name="check" size={15} /> Save</button>
          <button type="button" className="builder-button builder-button--run" onClick={() => void runWorkflow()} disabled={isRunning || nodes.length === 0}><Icon name={isRunning ? 'activity' : 'play'} size={15} /> {isRunning ? 'Running…' : 'Run Workflow'}</button>
        </div>
      </div>

      <div className="builder-layout">
        <aside className="node-library" aria-label="Workflow node library">
          <div className="panel-heading"><div><span>NODE LIBRARY</span><small>Drag onto canvas or tap to add</small></div><span className="library-count">09</span></div>
          {nodeGroups.map((group) => (
            <section className="node-group" key={group.name}>
              <h2>{group.name}</h2>
              <div className="node-palette">
                {group.kinds.map((kind) => {
                  const definition = nodeDefinitions[kind]
                  return (
                    <button className="palette-node" type="button" key={kind} draggable onDragStart={(event) => onPaletteDragStart(event, kind)} onClick={() => addNode(kind)}>
                      <span className={`palette-node-icon palette-node-icon--${kind}`}><Icon name={definition.icon} size={16} /></span>
                      <span><strong>{definition.label}</strong><small>{definition.description}</small></span>
                      <span className="palette-add" aria-hidden="true">+</span>
                    </button>
                  )
                })}
              </div>
            </section>
          ))}
          <div className="library-hint"><Icon name="spark" size={15} /><span>Every run is simulated. No game actions are performed.</span></div>
        </aside>

        <div className="builder-center">
          <div className="canvas-heading">
            <div><span>WORKFLOW CANVAS</span><small>{workflowStats.nodes} nodes <i /> {workflowStats.connections} connections</small></div>
            <button type="button" title="Fit workflow to canvas" aria-label="Fit workflow to canvas" onClick={() => void fitView({ padding: 0.2, duration: 250 })}><Icon name="layers" size={15} /></button>
          </div>
          <div className="canvas-frame" ref={canvasRef} onDrop={onDrop} onDragOver={onDragOver}>
            <ReactFlow<WorkflowNode, Edge>
              nodes={nodes}
              edges={edges}
              nodeTypes={nodeTypes}
              onNodesChange={onNodesChange}
              onEdgesChange={onEdgesChange}
              onConnect={onConnect}
              onNodeClick={(_, node) => setSelectedNodeId(node.id)}
              onPaneClick={() => setSelectedNodeId(null)}
              onNodesDelete={(removed) => {
                if (removed.some((node) => node.id === selectedNodeId)) setSelectedNodeId(null)
                setSaveMessage('Unsaved changes')
              }}
              isValidConnection={(connection) => Boolean(connection.source && connection.target && connection.source !== connection.target)}
              fitView
              fitViewOptions={{ padding: 0.2 }}
              snapToGrid
              snapGrid={[16, 16]}
              minZoom={0.25}
              maxZoom={1.6}
              deleteKeyCode={['Backspace', 'Delete']}
              defaultEdgeOptions={{ type: 'smoothstep' }}
            >
              <Background variant={BackgroundVariant.Dots} gap={22} size={1} color="#31405F" />
              <Controls position="bottom-left" showInteractive={false} />
              <MiniMap position="top-right" pannable zoomable nodeColor={(node) => node.data.status === 'completed' ? '#3EB890' : node.data.status === 'running' ? '#A995FF' : '#344467'} maskColor="rgba(8, 11, 24, .72)" />
            </ReactFlow>
            {nodes.length === 0 && <div className="canvas-empty">Drag a node here or select one from the library.</div>}
          </div>
          <section className="execution-console" aria-label="Execution logs">
            <div className="console-heading">
              <div><span className="console-live-dot" /><strong>EXECUTION LOG</strong><small>{logs.length} events</small></div>
              <div className="console-progress-label">{currentStep}<b>{runProgress}%</b></div>
            </div>
            <div className="console-progress"><span style={{ width: `${runProgress}%` }} /></div>
            <div
              className="console-log-list"
              role={validationErrors.length > 0 ? 'alert' : undefined}
              aria-live={validationErrors.length > 0 ? 'assertive' : 'polite'}
            >
              {(validationErrors.length > 0 ? logs : logs.slice(-5)).map((log) => (
                <div className={`console-log console-log--${log.status}`} key={log.id}>
                  <time>{log.time}</time><span className="log-node">{log.node}</span><span className="log-message">{log.message}</span><span className="log-state">{logStatusText(log.status)}</span>
                </div>
              ))}
            </div>
          </section>
        </div>

        <aside className="node-inspector" aria-label="Selected node configuration">
          {selectedNode ? (
            <>
              <div className="panel-heading inspector-heading">
                <div><span>NODE CONFIGURATION</span><small>Adjust this step</small></div>
                <button type="button" className="icon-action icon-action--danger" aria-label={`Delete ${selectedNode.data.label}`} title="Delete node" onClick={deleteSelectedNode}>×</button>
              </div>
              <div className="inspector-node-title">
                <span className={`palette-node-icon palette-node-icon--${selectedNode.data.kind}`}><Icon name={nodeDefinitions[selectedNode.data.kind].icon} size={17} /></span>
                <div><strong>{selectedNode.data.label}</strong><small>{nodeDefinitions[selectedNode.data.kind].group}</small></div>
              </div>
              <label className="config-field">
                <span>Node name</span>
                <input value={selectedNode.data.label} onChange={(event) => updateNodeLabel(event.target.value)} />
              </label>
              {nodeDefinitions[selectedNode.data.kind].fields.map((field) => (
                <label className={`config-field${field.type === 'toggle' ? ' config-field--toggle' : ''}`} key={field.key}>
                  <span>{field.label}</span>
                  <FieldControl field={field} value={selectedNode.data.config[field.key] ?? ''} onChange={(value) => updateNodeConfig(field.key, value)} />
                </label>
              ))}
              {selectedNode.data.kind === 'condition' && <div className="branch-note"><span className="branch-tag branch-tag--yes">YES</span><span>Continue when the condition matches</span><span className="branch-tag branch-tag--no">NO</span><span>Follow the alternate path</span></div>}
              <div className="inspector-footer"><span>EXECUTION STATUS</span><b className={`inspector-status inspector-status--${selectedNode.data.status}`}>{logStatusText(selectedNode.data.status)}</b></div>
            </>
          ) : (
            <div className="inspector-empty">
              <span className="inspector-empty-icon"><Icon name="workflow" size={22} /></span>
              <strong>Select a node</strong>
              <p>Choose a step on the canvas to configure its settings.</p>
              <div className="inspector-tip"><Icon name="spark" size={14} /> Connect nodes by dragging between their handles.</div>
            </div>
          )}
        </aside>
      </div>
      <p className="builder-footnote"><Icon name="shield" size={14} /> Simulated workflow execution only. This builder does not control Clash of Clans or interact with the game.</p>
    </section>
  )
}

export function WorkflowBuilderPage() {
  return (
    <ReactFlowProvider>
      <BuilderWorkspace />
    </ReactFlowProvider>
  )
}
