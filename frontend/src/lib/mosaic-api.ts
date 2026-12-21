export const API_BASE_URL = (
  process.env.NEXT_PUBLIC_API_URL ??
  process.env.NEXT_PUBLIC_API_BASE_URL ??
  "http://127.0.0.1:8000"
).replace(/\/+$/, "");

const DEFAULT_TIMEOUT_MS = 15_000;
const ANALYZE_TIMEOUT_MS = 240_000;

// Sent as a Bearer token when the backend has TRIALGUARD_API_TOKEN set.
const API_TOKEN = process.env.NEXT_PUBLIC_TRIALGUARD_API_TOKEN;

export class ApiError extends Error {
  constructor(message: string) {
    super(message);
    this.name = "ApiError";
  }
}

export class ApiTimeoutError extends ApiError {
  constructor(message: string) {
    super(message);
    this.name = "ApiTimeoutError";
  }
}

export class ApiConnectionError extends ApiError {
  constructor(message: string) {
    super(message);
    this.name = "ApiConnectionError";
  }
}

export class ApiHttpError extends ApiError {
  readonly status: number;

  constructor(status: number, message: string) {
    super(message);
    this.name = "ApiHttpError";
    this.status = status;
  }
}

export interface HealthResponse {
  status: string;
  app: string;
  version: string;
  database: string;
  details: {
    signals_in_db?: number;
    pending_reviews?: number;
    episodes_count?: number;
    queue_depth?: number;
    [key: string]: unknown;
  };
}

export interface Signal {
  signal_id: string;
  nct_id: string;
  agent: string;
  signal_type: string;
  summary: string;
  confidence: number;
  status: string;
  // Batch id of the analysis run. Null on rows saved before the run_id
  // migration, or while the migration has not run yet.
  run_id?: string | null;
  created_at: string;
}

export interface SignalDetail extends Signal {
  evidence: string | null;
}

export type Jurisdiction = "US_FDAAA_801" | "IN_NDCTR_2019";

export const REGULATORY_FRAMEWORKS: {
  id: Jurisdiction;
  label: string;
  short: string;
  citation: string;
}[] = [
  {
    id: "US_FDAAA_801",
    label: "US — FDAAA 801 (42 CFR 11.44)",
    short: "FDAAA 801",
    citation: "42 CFR 11.44 (FDAAA 801)",
  },
  {
    id: "IN_NDCTR_2019",
    label: "India — NDCTR 2019 (CDSCO / CTRI)",
    short: "NDCTR 2019",
    citation: "NDCTR 2019, Rule 35 and Third Schedule",
  },
];

export function frameworkLabel(jurisdiction: string | undefined): string {
  return REGULATORY_FRAMEWORKS.find((framework) => framework.id === jurisdiction)?.short ?? "FDAAA 801";
}

export interface AnalysisRequest {
  task: string;
  nct_ids: string[];
  max_studies: number;
  jurisdiction: Jurisdiction;
}

export interface RoutingMetrics {
  agents_activated: string[];
  agents_skipped: string[];
  agents_symbolic?: string[];
  local_calls: number;
  cloud_calls: number;
  symbolic_calls?: number;
  estimated_cloud_calls_saved: number;
  duration_sec: number;
  provider_used?: string;
  used_fallback?: boolean;
  [key: string]: unknown;
}

export interface AnalysisSignal {
  nct_id: string;
  agent: string;
  signal_type: string;
  summary: string;
  confidence: number;
  evidence?: string[];
  jurisdiction?: string;
  statutory_citation?: string;
  hitl_action?: string | null;
}

export interface AnalysisResponse {
  run_id: string;
  task: string;
  jurisdiction: string;
  statutory_framework: string;
  final_brief: string;
  total_signals: number;
  signals_requiring_review: number;
  agents_activated: string[];
  duration_seconds: number;
  routing_metrics: RoutingMetrics;
  signals: AnalysisSignal[];
  // Per-agent failures and non-fatal warnings. Empty means a clean run.
  agent_errors?: string[];
  warnings?: string[];
  provider_used?: string;
  used_fallback?: boolean;
}

export interface ReviewQueueItem {
  review_id: string;
  signal_id: string;
  agent: string;
  signal_type: string;
  summary: string;
  confidence: number;
  nct_id: string;
  decision: string;
}

export interface ReviewQueueResponse {
  queue: ReviewQueueItem[];
  total_pending: number;
  total_approved: number;
  total_rejected: number;
}

export interface ReviewDecisionRequest {
  decision: "approve" | "reject" | "edit";
  reviewer?: string;
  rejection_reason?: string;
  edit_summary?: string;
}

export interface ReviewDecisionResponse {
  success: boolean;
  decision: string;
  signal_id: string;
  queue_id: string;
  memory_updated: boolean;
  message: string;
}

export interface Episode {
  episode_id: string;
  agent_name: string;
  nct_id: string | null;
  content: string;
  outcome: string | null;
  similarity?: number | null;
  created_at: string;
}

export interface EpisodesResponse {
  episodes: Episode[];
  count: number;
  query: string | null;
}

export interface Procedure {
  procedure_id: string;
  agent_name: string;
  rule_text: string;
  rule_type: string;
  source: string;
  created_at: string;
}

export interface ProceduresResponse {
  agent_name: string;
  procedures: Procedure[];
  total_rules: number;
  default_rules: number;
  learned_rules: number;
}

export interface SponsorProfile {
  sponsor: string;
  credibility_score: number;
  total_studies: number;
  results_posted: number;
  results_missing: number;
  broken_promises: number;
  avg_delay_days: number;
  last_updated: string;
}

export interface SponsorsResponse {
  sponsors: SponsorProfile[];
  count: number;
}

export const SPECIALIST_AGENTS = [
  { id: "missing_results_agent", label: "Missing Results Agent" },
  { id: "broken_promises_agent", label: "Broken Promises Agent" },
  { id: "track_record_agent", label: "Track Record Agent" },
  { id: "pattern_finder_agent", label: "Pattern Finder Agent" },
  { id: "side_effect_agent", label: "Side Effect Checker" },
  { id: "timeline_agent", label: "Timeline Analyst" },
] as const;

// Must match LOCAL_TIER_AGENTS in agents/router.py.
export const LOCAL_TIER_AGENTS = new Set(["track_record_agent"]);

export function agentLabel(agentName: string): string {
  return SPECIALIST_AGENTS.find((agent) => agent.id === agentName)?.label ?? agentName.replaceAll("_", " ");
}

export type SignalSeverity = "High" | "Medium" | "Low";

export function signalSeverity(confidence: number): SignalSeverity {
  if (confidence >= 0.85) return "High";
  if (confidence >= 0.65) return "Medium";
  return "Low";
}

interface RequestOptions {
  method?: "GET" | "POST" | "PATCH";
  body?: unknown;
  timeoutMs?: number;
}

async function request<T>(path: string, options: RequestOptions = {}): Promise<T> {
  const { method = "GET", body, timeoutMs = DEFAULT_TIMEOUT_MS } = options;
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), timeoutMs);

  const headers: Record<string, string> = {};
  if (body !== undefined) headers["Content-Type"] = "application/json";
  if (API_TOKEN) headers.Authorization = `Bearer ${API_TOKEN}`;

  let response: Response;
  try {
    response = await fetch(`${API_BASE_URL}${path}`, {
      method,
      headers,
      body: body === undefined ? undefined : JSON.stringify(body),
      signal: controller.signal,
      cache: "no-store",
    });
  } catch (error) {
    if (error instanceof DOMException && error.name === "AbortError") {
      throw new ApiTimeoutError(
        `Request timed out after ${Math.round(timeoutMs / 1000)} seconds. The TrialGuard API did not respond in time.`,
      );
    }
    throw new ApiConnectionError(
      `Cannot connect to the TrialGuard API at ${API_BASE_URL}. Check that the backend is running.`,
    );
  } finally {
    clearTimeout(timer);
  }

  if (!response.ok) {
    let detail = `Request failed with status ${response.status}.`;
    try {
      const payload = (await response.json()) as { detail?: unknown };
      if (typeof payload.detail === "string") {
        detail = payload.detail;
      } else if (payload.detail !== undefined) {
        detail = JSON.stringify(payload.detail);
      }
    } catch {
      // Keep the default status message when the body is not JSON.
    }
    throw new ApiHttpError(response.status, detail);
  }

  return (await response.json()) as T;
}

export function getHealth(): Promise<HealthResponse> {
  return request<HealthResponse>("/api/v1/health");
}

export function getSignals(limit = 50): Promise<Signal[]> {
  return request<Signal[]>(`/api/v1/signals?limit=${limit}`);
}

export function getSignal(signalId: string): Promise<SignalDetail> {
  return request<SignalDetail>(`/api/v1/signals/${encodeURIComponent(signalId)}`);
}

export function analyze(payload: AnalysisRequest): Promise<AnalysisResponse> {
  return request<AnalysisResponse>("/api/v1/analyze", {
    method: "POST",
    body: payload,
    timeoutMs: ANALYZE_TIMEOUT_MS,
  });
}

export function getReviewQueue(): Promise<ReviewQueueResponse> {
  return request<ReviewQueueResponse>("/api/v1/review/queue");
}

export function submitReviewDecision(queueId: string, payload: ReviewDecisionRequest): Promise<ReviewDecisionResponse> {
  return request<ReviewDecisionResponse>(`/api/v1/review/${encodeURIComponent(queueId)}`, {
    method: "PATCH",
    body: payload,
  });
}

export function getSponsors(limit = 50): Promise<SponsorsResponse> {
  return request<SponsorsResponse>(`/api/v1/sponsors?limit=${limit}`);
}

export function getSponsor(sponsorName: string): Promise<SponsorProfile> {
  return request<SponsorProfile>(`/api/v1/sponsors/${encodeURIComponent(sponsorName)}`);
}

export function getEpisodes(params: { query?: string; agent_name?: string; limit?: number } = {}): Promise<EpisodesResponse> {
  const search = new URLSearchParams();
  if (params.query) search.set("query", params.query);
  if (params.agent_name) search.set("agent_name", params.agent_name);
  search.set("limit", String(params.limit ?? 20));
  return request<EpisodesResponse>(`/api/v1/memory/episodes?${search.toString()}`);
}

export function getProcedures(agentName: string): Promise<ProceduresResponse> {
  return request<ProceduresResponse>(`/api/v1/memory/procedures/${encodeURIComponent(agentName)}`);
}

export function errorMessage(error: unknown): string {
  if (error instanceof ApiError) return error.message;
  if (error instanceof Error) return error.message;
  return "An unexpected error occurred.";
}
