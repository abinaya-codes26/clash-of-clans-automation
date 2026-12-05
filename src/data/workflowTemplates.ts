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

export type WorkflowTemplate = {
  id: string
  name: string
  description: string
  steps: string[]
  nodes: { id: string; kind: WorkflowNodeKind; x: number; y: number }[]
  connections: { id: string; source: string; target: string; sourceHandle?: 'yes' | 'no'; label?: string }[]
}

export const workflowNodeLabels: Record<WorkflowNodeKind, string> = {
  start: 'Start',
  checkArmy: 'Check Army',
  searchOpponent: 'Search Opponent',
  checkLoot: 'Check Loot',
  condition: 'Condition',
  attack: 'Attack',
  returnHome: 'Return Home',
  retrainArmy: 'Retrain Army',
  end: 'End',
}

export const workflowTemplates: WorkflowTemplate[] = [
  {
    id: 'resource-farming',
    name: 'Resource Farming Template',
    description: 'Check readiness and loot, then follow the matching attack or return-home branch.',
    steps: ['Start', 'Check Army', 'Search Opponent', 'Check Loot', 'Condition', 'Attack', 'Return Home', 'Retrain Army', 'End'],
    nodes: [
      { id: 'start-1', kind: 'start', x: 0, y: 0 },
      { id: 'army-1', kind: 'checkArmy', x: 200, y: 0 },
      { id: 'search-1', kind: 'searchOpponent', x: 400, y: 0 },
      { id: 'loot-1', kind: 'checkLoot', x: 400, y: 150 },
      { id: 'condition-1', kind: 'condition', x: 200, y: 150 },
      { id: 'attack-1', kind: 'attack', x: 0, y: 300 },
      { id: 'home-1', kind: 'returnHome', x: 200, y: 300 },
      { id: 'retrain-1', kind: 'retrainArmy', x: 400, y: 300 },
      { id: 'end-1', kind: 'end', x: 600, y: 300 },
    ],
    connections: [
      { id: 'edge-start-army', source: 'start-1', target: 'army-1' },
      { id: 'edge-army-search', source: 'army-1', target: 'search-1' },
      { id: 'edge-search-loot', source: 'search-1', target: 'loot-1' },
      { id: 'edge-loot-condition', source: 'loot-1', target: 'condition-1' },
      { id: 'edge-condition-attack', source: 'condition-1', target: 'attack-1', sourceHandle: 'yes', label: 'YES' },
      { id: 'edge-condition-home', source: 'condition-1', target: 'home-1', sourceHandle: 'no', label: 'NO' },
      { id: 'edge-attack-home', source: 'attack-1', target: 'home-1' },
      { id: 'edge-home-retrain', source: 'home-1', target: 'retrain-1' },
      { id: 'edge-retrain-end', source: 'retrain-1', target: 'end-1' },
    ],
  },
  {
    id: 'raid-workflow',
    name: 'Raid Workflow Template',
    description: 'A straightforward raid sequence from readiness checks through returning and retraining.',
    steps: ['Start', 'Check Army', 'Search Opponent', 'Attack', 'Return Home', 'Retrain Army', 'End'],
    nodes: [
      { id: 'start-1', kind: 'start', x: 0, y: 0 },
      { id: 'army-1', kind: 'checkArmy', x: 200, y: 0 },
      { id: 'search-1', kind: 'searchOpponent', x: 400, y: 0 },
      { id: 'attack-1', kind: 'attack', x: 600, y: 0 },
      { id: 'home-1', kind: 'returnHome', x: 600, y: 150 },
      { id: 'retrain-1', kind: 'retrainArmy', x: 400, y: 150 },
      { id: 'end-1', kind: 'end', x: 200, y: 150 },
    ],
    connections: [
      { id: 'edge-start-army', source: 'start-1', target: 'army-1' },
      { id: 'edge-army-search', source: 'army-1', target: 'search-1' },
      { id: 'edge-search-attack', source: 'search-1', target: 'attack-1' },
      { id: 'edge-attack-home', source: 'attack-1', target: 'home-1' },
      { id: 'edge-home-retrain', source: 'home-1', target: 'retrain-1' },
      { id: 'edge-retrain-end', source: 'retrain-1', target: 'end-1' },
    ],
  },
  {
    id: 'resource-collection',
    name: 'Resource Collection Template',
    description: 'Inspect available loot and branch to a simulated attack or end the run safely.',
    steps: ['Start', 'Search Opponent', 'Check Loot', 'Condition', 'Attack', 'Return Home', 'End'],
    nodes: [
      { id: 'start-1', kind: 'start', x: 0, y: 0 },
      { id: 'search-1', kind: 'searchOpponent', x: 200, y: 0 },
      { id: 'loot-1', kind: 'checkLoot', x: 400, y: 0 },
      { id: 'condition-1', kind: 'condition', x: 600, y: 0 },
      { id: 'attack-1', kind: 'attack', x: 600, y: 160 },
      { id: 'home-1', kind: 'returnHome', x: 400, y: 160 },
      { id: 'end-1', kind: 'end', x: 200, y: 160 },
    ],
    connections: [
      { id: 'edge-start-search', source: 'start-1', target: 'search-1' },
      { id: 'edge-search-loot', source: 'search-1', target: 'loot-1' },
      { id: 'edge-loot-condition', source: 'loot-1', target: 'condition-1' },
      { id: 'edge-condition-attack', source: 'condition-1', target: 'attack-1', sourceHandle: 'yes', label: 'YES' },
      { id: 'edge-condition-end', source: 'condition-1', target: 'end-1', sourceHandle: 'no', label: 'NO' },
      { id: 'edge-attack-home', source: 'attack-1', target: 'home-1' },
      { id: 'edge-home-end', source: 'home-1', target: 'end-1' },
    ],
  },
]
