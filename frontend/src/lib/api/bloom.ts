import { apiFetch } from "@/lib/api-client";
import { assessmentPath } from "@/lib/api/assessment-path";
import type { BloomWeights } from "@/types/bloom";

export function getBloomConfig(assessmentId: string | number) {
  return apiFetch<BloomWeights>(assessmentPath(assessmentId, "/bloom-config"));
}

export function putBloomConfig(assessmentId: string | number, weights: BloomWeights) {
  return apiFetch<BloomWeights>(assessmentPath(assessmentId, "/bloom-config"), {
    method: "PUT",
    body: weights,
  });
}
