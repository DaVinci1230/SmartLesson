import { apiFetch, apiFetchBlob } from "@/lib/api-client";
import type { ReadinessResponse, SubmissionDetail, SubmitRequest } from "@/types/submission";
import type { TqsExportFormat } from "@/lib/api/questions";

const base = (id: string | number) => `/api/assessments/${id}`;

export const getReadiness = (id: string | number) =>
  apiFetch<ReadinessResponse>(`${base(id)}/submission-readiness`);

export const getSubmission = (id: string | number) => apiFetch<SubmissionDetail>(`${base(id)}/submission`);

export const submitForReview = (id: string | number, body: SubmitRequest) =>
  apiFetch<SubmissionDetail>(`${base(id)}/submit`, { method: "POST", body });

export const withdrawSubmission = (id: string | number, comment?: string) =>
  apiFetch<SubmissionDetail>(`${base(id)}/withdraw`, { method: "POST", body: { comment: comment || null } });

/** Exports rendered from a frozen version's snapshot (exactly what was submitted). */
export const exportVersionTos = (id: string | number, versionNo: number) =>
  apiFetchBlob(`${base(id)}/versions/${versionNo}/tos/export`);

export const exportVersionTqs = (id: string | number, versionNo: number, format: TqsExportFormat) =>
  apiFetchBlob(`${base(id)}/versions/${versionNo}/tqs/export?format=${format}`);
