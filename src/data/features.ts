export type IconName =
  | 'workflow'
  | 'memory'
  | 'shield'
  | 'pulse'
  | 'arrow'
  | 'check'
  | 'spark'
  | 'menu'
  | 'close'
  | 'play'
  | 'bolt'
  | 'refresh'
  | 'layers'
  | 'clock'
  | 'terminal'
  | 'activity'

export type Feature = {
  slug: string
  icon: IconName
  accent: string
  title: string
  description: string
  headlineStart: string
  headlineAccent: string
  detail: string
  capabilitiesTitle: string
  capabilitiesIntro: string
  capabilities: { title: string; description: string }[]
  previewLabel: string
  previewTitle: string
  previewItems: { title: string; detail: string; state: 'complete' | 'active' | 'waiting' }[]
  previewMetric: string
  previewCaption: string
}

export const features: Feature[] = [
  {
    slug: 'visual-workflow-builder',
    icon: 'workflow',
    accent: 'violet',
    title: 'Visual Workflow Builder',
    description: 'Design flexible multi-raid automation using an intuitive drag-and-drop visual canvas.',
    headlineStart: 'Make complex workflows',
    headlineAccent: 'easy to see.',
    detail: 'Bring your raid logic into focus. Connect reusable actions, conditions, and loops on a visual canvas, then review the entire path before a workflow runs.',
    capabilitiesTitle: 'A clear canvas for every strategy.',
    capabilitiesIntro: 'Move from an idea to an understandable workflow without losing sight of how each decision connects.',
    capabilities: [
      { title: 'Build visually', description: 'Arrange workflow nodes and connect each action into a readable, flexible flow.' },
      { title: 'Branch with intent', description: 'Use conditions and loops to account for different raid scenarios and outcomes.' },
      { title: 'Validate before running', description: 'Check workflow structure and configuration before you put a run in motion.' },
    ],
    previewLabel: 'WORKFLOW CANVAS',
    previewTitle: 'Crystal collection',
    previewItems: [
      { title: 'Manual start', detail: 'Run when you are ready', state: 'complete' },
      { title: 'Check army readiness', detail: 'Continue when prepared', state: 'complete' },
      { title: 'Search for a target', detail: 'Loot strategy · 4 min', state: 'active' },
      { title: 'Deploy and observe', detail: 'Waiting for connection', state: 'waiting' },
    ],
    previewMetric: '4 nodes connected',
    previewCaption: 'A workflow you can follow at a glance',
  },
  {
    slug: 'state-memory-recovery',
    icon: 'memory',
    accent: 'blue',
    title: 'State Memory & Recovery',
    description: 'Preserve workflow progress and recover safely from unexpected interruptions.',
    headlineStart: 'Pick up right',
    headlineAccent: 'where you left off.',
    detail: 'Keep your place when a run is interrupted. RaidFlow tracks workflow state and gives you a clear recovery point instead of making you start over.',
    capabilitiesTitle: 'Progress that stays with you.',
    capabilitiesIntro: 'A reliable recovery path makes interruptions easier to understand and easier to move past.',
    capabilities: [
      { title: 'Remember each step', description: 'Keep track of workflow progress so you know what has completed and what is next.' },
      { title: 'Resume with context', description: 'Use saved checkpoints to return to a meaningful point in the workflow.' },
      { title: 'Review recovery history', description: 'See recovery events alongside run status to keep decisions transparent.' },
    ],
    previewLabel: 'RECOVERY CENTER',
    previewTitle: 'Last known checkpoint',
    previewItems: [
      { title: 'Army readiness checked', detail: 'Completed · 10:42:18', state: 'complete' },
      { title: 'Target search', detail: 'Completed · 10:42:51', state: 'complete' },
      { title: 'Deployment sequence', detail: 'Checkpoint saved · 10:43:07', state: 'active' },
      { title: 'Next: monitor outcome', detail: 'Ready to resume', state: 'waiting' },
    ],
    previewMetric: 'Checkpoint available',
    previewCaption: 'Context preserved across interruptions',
  },
  {
    slug: 'safe-script-sandbox',
    icon: 'shield',
    accent: 'lavender',
    title: 'Safe Script Sandbox',
    description: 'Execute custom logic with isolated scripting and configurable safety guardrails.',
    headlineStart: 'Custom logic,',
    headlineAccent: 'with guardrails.',
    detail: 'Extend your workflows with custom logic while keeping safety controls close. Review configurable limits and understand how scripts fit into a run.',
    capabilitiesTitle: 'Flexibility with a safety-first mindset.',
    capabilitiesIntro: 'Make room for custom behavior while keeping important controls visible and configurable.',
    capabilities: [
      { title: 'Keep scripts isolated', description: 'Separate custom workflow logic from the rest of the execution environment.' },
      { title: 'Set clear boundaries', description: 'Configure protections and limits that help prevent unintended actions.' },
      { title: 'Understand the impact', description: 'Review script settings and workflow context before execution.' },
    ],
    previewLabel: 'SCRIPT SANDBOX',
    previewTitle: 'Loot threshold check',
    previewItems: [
      { title: 'Input validation', detail: 'Configuration verified', state: 'complete' },
      { title: 'Trophy floor', detail: 'Minimum limit enabled', state: 'complete' },
      { title: 'Gem spending', detail: 'Protected by safety rule', state: 'active' },
      { title: 'Execution permission', detail: 'Awaiting workflow run', state: 'waiting' },
    ],
    previewMetric: '3 safeguards active',
    previewCaption: 'Custom behavior inside a controlled space',
  },
  {
    slug: 'live-execution-debugging',
    icon: 'pulse',
    accent: 'cyan',
    title: 'Live Execution & Debugging',
    description: 'Monitor active workflows, inspect raid history and debug execution step by step.',
    headlineStart: 'Every run,',
    headlineAccent: 'in clear view.',
    detail: 'Follow workflow activity as it happens. See which step is active, review run history, and use detailed execution feedback to understand what happened.',
    capabilitiesTitle: 'Visibility from start to finish.',
    capabilitiesIntro: 'Replace guesswork with clear run status and useful context at every step.',
    capabilities: [
      { title: 'See live status', description: 'Follow the active workflow and understand progress as it moves through each step.' },
      { title: 'Debug with context', description: 'Inspect execution details to identify where a run needs attention.' },
      { title: 'Keep a useful history', description: 'Review previous raids and compare outcomes over time.' },
    ],
    previewLabel: 'EXECUTION MONITOR',
    previewTitle: 'Crystal collection · Run 08',
    previewItems: [
      { title: 'Workflow started', detail: '10:42:12 · Manual start', state: 'complete' },
      { title: 'Target selected', detail: '10:42:51 · Conditions met', state: 'complete' },
      { title: 'Deployment sequence', detail: 'In progress · 68%', state: 'active' },
      { title: 'Run summary', detail: 'Available when complete', state: 'waiting' },
    ],
    previewMetric: 'Live · 02:41 elapsed',
    previewCaption: 'A real-time view of workflow activity',
  },
]
