import type {
  HumanReviewItem,
  JobRecord,
  ProjectBundleData,
  ProjectSummary,
  RecoveryOutput,
} from "./types";

const BASE = "/api";

async function reqJson<T>(url: string, init?: RequestInit): Promise<T> {
  const resp = await fetch(`${BASE}${url}`, init);
  if (!resp.ok) {
    const text = await resp.text();
    throw new Error(`HTTP ${resp.status}: ${text}`);
  }
  return resp.json() as Promise<T>;
}

export async function fetchHealth(): Promise<{
  status: string;
  offline_mode: boolean;
  public_demo_mode?: boolean;
  uploads_enabled?: boolean;
  mcp_server: string;
}> {
  return reqJson("/health");
}

export async function fetchProjects(): Promise<ProjectSummary[]> {
  const data = await reqJson<{ projects: ProjectSummary[] }>("/projects");
  return data.projects;
}

export async function fetchProjectDetails(projectId: string): Promise<{
  bundle: ProjectBundleData;
  jobs: JobRecord[];
  human_reviews: HumanReviewItem[];
}> {
  return reqJson(`/projects/${encodeURIComponent(projectId)}`);
}

export async function runAnalyzeProject(projectId: string, forceRerun = false): Promise<JobRecord> {
  return reqJson(`/projects/${encodeURIComponent(projectId)}/analyze?force_rerun=${forceRerun}`, {
    method: "POST",
  });
}

export async function simulateRecovery(
  projectId: string,
  payload: {
    project_id: string;
    daily_delay_cost_cents?: number;
    budget_cap_cents?: number;
    disabled_action_ids?: string[];
    lead_time_overrides?: Record<string, number>;
    approved_waiver_action_ids?: string[];
    installation_deadline_day?: number | null;
  }
): Promise<RecoveryOutput> {
  return reqJson(`/projects/${encodeURIComponent(projectId)}/simulate`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
}

export async function fetchDocumentContent(
  projectId: string,
  filename: string,
  page?: number
): Promise<Record<string, unknown>> {
  const qs = page ? `?page=${page}` : "";
  return reqJson(`/projects/${encodeURIComponent(projectId)}/documents/${encodeURIComponent(filename)}${qs}`);
}

export async function submitHumanReview(
  projectId: string,
  review: {
    item_id: string;
    item_type: string;
    decision: string;
    reviewer_name: string;
    notes: string;
  }
): Promise<HumanReviewItem> {
  return reqJson(`/projects/${encodeURIComponent(projectId)}/reviews`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(review),
  });
}

export async function fetchBenchmarks(): Promise<{ evaluated: boolean; results?: Record<string, unknown>; message?: string }> {
  return reqJson("/benchmarks");
}

export async function fetchMcpTools(): Promise<{
  server_name: string;
  simulated_amber_client: string;
  tool_count: number;
  tools: Array<{ name: string; description: string }>;
}> {
  return reqJson("/mcp/tools");
}

export async function uploadByodProject(formData: FormData): Promise<{
  project_id: string;
  saved_files: string[];
  missing_warnings: string[];
  job: JobRecord;
}> {
  const resp = await fetch(`${BASE}/upload`, {
    method: "POST",
    body: formData,
  });
  if (!resp.ok) {
    throw new Error(`Upload failed (${resp.status}): ${await resp.text()}`);
  }
  return resp.json();
}
