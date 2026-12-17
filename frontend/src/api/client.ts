import type {
  CompareEditionsResponse,
  DataQualityReport,
  DatasetPreviewResponse,
  LangCode,
  MethodologistPackResponse,
  OverviewResponse,
  RebalanceResponse,
  TaskItem,
  TaskMapResponse,
} from "../types/api";

const BASE = "/api/v1";

async function requestJson<T>(url: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${BASE}${url}`, init);
  if (!res.ok) {
    let detail = `HTTP ${res.status}`;
    try {
      const errBody = await res.json();
      if (errBody?.detail) detail = String(errBody.detail);
    } catch {
      // ignore non-json error bodies
    }
    throw new Error(detail);
  }
  return res.json() as Promise<T>;
}

export function fetchOverview(threshold = 60): Promise<OverviewResponse> {
  return requestJson<OverviewResponse>(`/overview?threshold=${threshold}`);
}

export function fetchCompareEditions(
  goalCode = "5.1.2.16",
  baselineTol = 5.0,
  threshold = 60,
  editionA?: string,
  editionB?: string
): Promise<CompareEditionsResponse> {
  const qs = new URLSearchParams({
    goal_code: goalCode,
    baseline_tol: String(baselineTol),
    threshold: String(threshold),
  });
  if (editionA && editionB && editionA !== editionB) {
    qs.set("edition_a", editionA);
    qs.set("edition_b", editionB);
  }
  return requestJson<CompareEditionsResponse>(`/compare-editions?${qs.toString()}`);
}

export function postRebalance(params: {
  donor_goal?: string;
  target_goal?: string;
  hours_delta?: number;
  custom_allocations?: Record<string, number>;
  threshold?: number;
}): Promise<RebalanceResponse> {
  return requestJson<RebalanceResponse>("/rebalance", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(params),
  });
}

export function fetchSampleTasks(): Promise<TaskItem[]> {
  return requestJson<TaskItem[]>("/tasks");
}

export function mapTaskText(taskText: string, lang: LangCode): Promise<TaskMapResponse> {
  return requestJson<TaskMapResponse>("/ai/map-task", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ task_text: taskText, lang }),
  });
}

export function generateMethodologistPack(params: {
  lang: LangCode;
  donor_goal?: string;
  target_goal?: string;
  hours_delta?: number;
  threshold?: number;
  baseline_tol?: number;
  custom_allocations?: Record<string, number>;
}): Promise<MethodologistPackResponse> {
  return requestJson<MethodologistPackResponse>("/ai/methodologist-pack", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(params),
  });
}

export function fetchDatasetPreview(params?: {
  class_name?: string;
  goal_code?: string;
  limit?: number;
}): Promise<DatasetPreviewResponse> {
  const qs = new URLSearchParams();
  if (params?.class_name) qs.set("class_name", params.class_name);
  if (params?.goal_code) qs.set("goal_code", params.goal_code);
  if (params?.limit) qs.set("limit", String(params.limit));
  const query = qs.toString();
  return requestJson<DatasetPreviewResponse>(`/dataset/preview${query ? `?${query}` : ""}`);
}

export async function uploadDatasetCsv(file: File): Promise<DataQualityReport> {
  const form = new FormData();
  form.append("file", file);
  return requestJson<DataQualityReport>("/dataset/upload", {
    method: "POST",
    body: form,
  });
}

export function resetDatasetCsv(): Promise<DataQualityReport> {
  return requestJson<DataQualityReport>("/dataset/reset", {
    method: "POST",
  });
}

export function getDatasetDownloadUrl(): string {
  return `${BASE}/dataset/download`;
}
