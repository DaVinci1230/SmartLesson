import { apiFetch, apiFetchBlob } from "@/lib/api-client";
import type { TOSResponse } from "@/types/tos";

/** The most recently generated TOS for this session, if any (404 if none yet). */
export function getTos() {
  return apiFetch<TOSResponse>("/api/tos");
}

export function generateTos(totalItems: number) {
  return apiFetch<TOSResponse>("/api/tos/generate", {
    method: "POST",
    body: { total_items: totalItems },
  });
}

export function exportTos() {
  return apiFetchBlob("/api/tos/export");
}
