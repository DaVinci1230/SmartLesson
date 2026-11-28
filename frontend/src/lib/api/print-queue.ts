import { apiFetch, apiFetchBlob } from "@/lib/api-client";
import type { PrintCounts, PrintDetail, PrintQueueItem, PrintTab } from "@/types/print";

export const listPrintJobs = (tab: PrintTab) => apiFetch<PrintQueueItem[]>(`/api/print-queue?tab=${tab}`);
export const getPrintCounts = () => apiFetch<PrintCounts>("/api/print-queue/counts");
export const getPrintJob = (id: number | string) => apiFetch<PrintDetail>(`/api/print-queue/${id}`);
export const claimPrintJob = (id: number | string) =>
  apiFetch<PrintDetail>(`/api/print-queue/${id}/claim`, { method: "POST" });
export const releasePrintJob = (id: number | string) =>
  apiFetch<PrintDetail>(`/api/print-queue/${id}/release`, { method: "POST" });
export const markPrinted = (id: number | string, notes?: string) =>
  apiFetch<PrintDetail>(`/api/print-queue/${id}/printed`, { method: "POST", body: { notes: notes || null } });
/** Test paper only — the API never includes the answer key. */
export const downloadTestPaper = (id: number | string, format: "pdf" | "docx") =>
  apiFetchBlob(`/api/print-queue/${id}/test-paper?format=${format}`);
