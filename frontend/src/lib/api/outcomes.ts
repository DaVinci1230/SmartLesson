import { apiFetch } from "@/lib/api-client";
import { assessmentPath } from "@/lib/api/assessment-path";
import type { OutcomeCreateRequest, OutcomeResponse } from "@/types/outcome";

export function listOutcomes(assessmentId: string | number) {
  return apiFetch<OutcomeResponse[]>(assessmentPath(assessmentId, "/outcomes"));
}

export function bulkSetOutcomes(assessmentId: string | number, outcomes: OutcomeCreateRequest[]) {
  return apiFetch<OutcomeResponse[]>(assessmentPath(assessmentId, "/outcomes/bulk"), {
    method: "POST",
    body: { outcomes },
  });
}
