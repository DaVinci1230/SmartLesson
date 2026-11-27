import { apiFetch, apiFetchBlob } from "@/lib/api-client";
import { assessmentPath } from "@/lib/api/assessment-path";
import type { TOSResponse } from "@/types/tos";

/** The most recently generated TOS for this assessment, if any (404 if none yet). */
export function getTos(assessmentId: string | number) {
  return apiFetch<TOSResponse>(assessmentPath(assessmentId, "/tos"));
}

export function generateTos(assessmentId: string | number, totalItems: number) {
  return apiFetch<TOSResponse>(assessmentPath(assessmentId, "/tos/generate"), {
    method: "POST",
    body: { total_items: totalItems },
  });
}

export function exportTos(assessmentId: string | number) {
  return apiFetchBlob(assessmentPath(assessmentId, "/tos/export"));
}
