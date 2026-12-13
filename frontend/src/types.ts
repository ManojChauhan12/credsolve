export type Account = {
  actor: string;
  email: string;
  pending: [string, string][];
};
export type Project = { id: string; name: string; disconnected?: boolean };
export type Metrics = {
  latency_ms: number;
  usage?: { total_tokens?: number };
  cost_usd?: number;
};
export type EventRow = {
  at: number;
  actor: string;
  action: string;
  status?: string;
  cid: string;
  classification?: string;
  version: number;
  step?: {
    error?: string;
    tool?: string;
    action: string;
    state: string;
    metrics?: Metrics;
    reason?: string;
  };
};
export type Ticket = {
  id: number;
  title: string;
  details: string;
  acceptance: unknown;
  priority?: string;
  dependencies?: unknown;
  owner?: string;
  status: string;
  version: number;
  update?: string;
};
export type Case = {
  id: string;
  title: string;
  project_id: string;
  owner: string;
  assigned: string;
  status: string;
  classification: string;
  reason?: string;
  version: number;
  updated: number;
  created?: number;
  due?: number;
  messages: [string, string][];
  timestamps?: number[];
  prds: { version: number; content: Record<string, unknown> }[];
  approved?: number;
  agreements: unknown[];
  tickets: Ticket[];
  events: EventRow[];
  decisions: {
    decision: { action: string; reason: string };
    metrics: Metrics;
  }[];
  evidence: {
    tool?: string;
    path?: string;
    state?: string;
    validation?: string;
    result?: { output?: string; exit_code?: number; error?: string };
  }[];
  delivery?: string;
  repository?: string;
  branch?: string;
  pull_request?: { url: string; number: number };
  pr_status?: { state: string; merged: boolean };
  diff?: string;
  patch_attempts: number;
  sources?: number[];
};
export type DocumentRow = {
  id: number;
  actor: string;
  body: string;
  at: number;
  active: boolean;
};
