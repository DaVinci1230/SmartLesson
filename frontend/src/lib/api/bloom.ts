import { apiFetch } from "@/lib/api-client";
import type { BloomWeights } from "@/types/bloom";

export function getBloomConfig() {
  return apiFetch<BloomWeights>("/api/bloom-config");
}

export function putBloomConfig(weights: BloomWeights) {
  return apiFetch<BloomWeights>("/api/bloom-config", {
    method: "PUT",
    body: weights,
  });
}
