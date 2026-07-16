import type { Capabilities, EvaluationResult, Investigation, SupportCase } from "./types";

const API_BASE =
  process.env.NEXT_PUBLIC_API_BASE_URL ??
  (process.env.NODE_ENV === "development" ? "http://localhost:8000" : "");

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(`${API_BASE}${path}`, {
    ...init,
    headers: { "Content-Type": "application/json", ...init?.headers },
  });
  if (!response.ok) {
    const payload = (await response.json().catch(() => null)) as { detail?: string } | null;
    throw new Error(payload?.detail ?? `Request failed with status ${response.status}`);
  }
  return response.json() as Promise<T>;
}

export const api = {
  capabilities: () => request<Capabilities>("/api/capabilities"),
  cases: () => request<SupportCase[]>("/api/cases"),
  evaluations: () => request<EvaluationResult[]>("/api/evaluations"),
  investigate: (
    caseId: string,
    simulateFailure: boolean,
    mode: "deterministic" | "model",
  ) =>
    request<Investigation>("/api/investigations", {
      method: "POST",
      body: JSON.stringify({
        case_id: caseId,
        simulate_failure: simulateFailure,
        mode,
      }),
    }),
  approve: (
    investigationId: string,
    decision: "approved" | "rejected",
    reviewer: string,
    reason: string,
  ) =>
    request<Investigation>(`/api/investigations/${investigationId}/approval`, {
      method: "POST",
      body: JSON.stringify({ decision, reviewer, reason }),
    }),
  replay: (investigationId: string) =>
    request<Investigation>(`/api/investigations/${investigationId}/replay`, { method: "POST" }),
  regenerate: (investigationId: string) =>
    request<Investigation>(`/api/investigations/${investigationId}/regenerate`, {
      method: "POST",
    }),
  publish: (investigationId: string) =>
    request<{ message: string }>(`/api/investigations/${investigationId}/publish`, {
      method: "POST",
    }),
  exportUrl: (investigationId: string, format: "json" | "md") =>
    `${API_BASE}/api/investigations/${investigationId}/export.${format}`,
};
