import { apiFetch } from "@/lib/api-client";
import type { AssessmentCreateRequest, AssessmentResponse } from "@/types/assessment";

export function createAssessment(body: AssessmentCreateRequest = {}) {
  return apiFetch<AssessmentResponse>("/api/assessments", {
    method: "POST",
    body,
  });
}

/** Newest first -- the backend already orders by created_at desc. */
export function listAssessments() {
  return apiFetch<AssessmentResponse[]>("/api/assessments");
}

export function getAssessment(assessmentId: string | number) {
  return apiFetch<AssessmentResponse>(`/api/assessments/${assessmentId}`);
}

export function deleteAssessment(assessmentId: string | number) {
  return apiFetch<{ success: boolean; message: string }>(`/api/assessments/${assessmentId}`, {
    method: "DELETE",
  });
}
