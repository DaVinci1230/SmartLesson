import { apiFetch } from "@/lib/api-client";
import type { OutcomeCreateRequest, OutcomeResponse } from "@/types/outcome";

export function listOutcomes() {
  return apiFetch<OutcomeResponse[]>("/api/outcomes");
}

export function bulkSetOutcomes(outcomes: OutcomeCreateRequest[]) {
  return apiFetch<OutcomeResponse[]>("/api/outcomes/bulk", {
    method: "POST",
    body: { outcomes },
  });
}
