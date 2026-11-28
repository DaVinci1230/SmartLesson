import { apiFetch, apiFetchBlob } from "@/lib/api-client";
import type { TqsExportFormat } from "@/lib/api/questions";
import type { AdminClaim, ReviewCounts, ReviewDetail, ReviewQueueItem, ReviewTab } from "@/types/review";

export const listReviews = (tab: ReviewTab) => apiFetch<ReviewQueueItem[]>(`/api/reviews?tab=${tab}`);
export const getReviewCounts = () => apiFetch<ReviewCounts>("/api/reviews/counts");
export const getReview = (stageId: number | string) => apiFetch<ReviewDetail>(`/api/reviews/${stageId}`);

export const claimReview = (stageId: number | string) =>
  apiFetch<ReviewDetail>(`/api/reviews/${stageId}/claim`, { method: "POST" });
export const releaseReview = (stageId: number | string) =>
  apiFetch<ReviewDetail>(`/api/reviews/${stageId}/release`, { method: "POST" });
export const approveReview = (stageId: number | string, comment?: string) =>
  apiFetch<ReviewDetail>(`/api/reviews/${stageId}/approve`, { method: "POST", body: { comment: comment || null } });
export const denyReview = (stageId: number | string, comment: string) =>
  apiFetch<ReviewDetail>(`/api/reviews/${stageId}/deny`, { method: "POST", body: { comment } });

export const exportReviewTos = (stageId: number | string) => apiFetchBlob(`/api/reviews/${stageId}/tos/export`);
export const exportReviewTqs = (stageId: number | string, format: TqsExportFormat) =>
  apiFetchBlob(`/api/reviews/${stageId}/tqs/export?format=${format}`);

// ---- admin
export const listReviewClaims = () => apiFetch<AdminClaim[]>("/api/admin/review-claims");
export const adminReleaseClaim = (claim: Pick<AdminClaim, "kind" | "id">, comment?: string) =>
  apiFetch<AdminClaim[]>(
    claim.kind === "print"
      ? `/api/admin/review-claims/print/${claim.id}/release`
      : `/api/admin/review-claims/${claim.id}/release`,
    {
      method: "POST",
      body: { comment: comment || null },
    }
  );
