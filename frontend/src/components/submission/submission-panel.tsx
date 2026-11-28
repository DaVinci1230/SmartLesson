"use client";

import { useCallback, useEffect, useState } from "react";
import { ChevronDown, Download, Send, Undo2 } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardDescription, CardTitle } from "@/components/ui/card";
import { ErrorBanner } from "@/components/ui/error-banner";
import { Modal } from "@/components/ui/modal";
import { ReadinessChecklist } from "@/components/submission/readiness-checklist";
import { ReviewTimeline, ReviewTracker } from "@/components/submission/review-tracker";
import { SubmitDialog } from "@/components/submission/submit-dialog";
import { DATA_CHANGED_EVENT, ApiError } from "@/lib/api-client";
import { exportVersionTos, exportVersionTqs, getReadiness, withdrawSubmission } from "@/lib/api/submission";
import { canSubmitFrom, reviewSummaryText, reviewTone } from "@/lib/review";
import { downloadBlob } from "@/lib/utils";
import { useWizardSubmission } from "@/lib/wizard/submission-context";
import type { ReadinessResponse } from "@/types/submission";

/**
 * Questions-step panel: "Submit for Review" (disabled + checklist when not
 * ready), and once submitted, the stage stepper, withdraw, frozen-version
 * downloads and the action log. Lives outside the read-only fieldset.
 */
export function SubmissionPanel({ assessmentId }: { assessmentId: string }) {
  const { detail, locked, refresh, setDetail } = useWizardSubmission();
  const [readiness, setReadiness] = useState<ReadinessResponse | null>(null);
  const [submitOpen, setSubmitOpen] = useState(false);
  const [withdrawOpen, setWithdrawOpen] = useState(false);
  const [withdrawReason, setWithdrawReason] = useState("");
  const [withdrawing, setWithdrawing] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [showLog, setShowLog] = useState(false);
  const [downloading, setDownloading] = useState<string | null>(null);

  const sub = detail?.submission ?? null;
  const submittable = canSubmitFrom(sub?.status);

  const loadReadiness = useCallback(() => {
    getReadiness(assessmentId)
      .then(setReadiness)
      .catch(() => setReadiness(null));
  }, [assessmentId]);

  // Re-check after anything on the page changes (e.g. questions generated or deleted).
  useEffect(() => {
    if (!submittable) return;
    loadReadiness();
    const onChange = () => loadReadiness();
    window.addEventListener(DATA_CHANGED_EVENT, onChange);
    return () => window.removeEventListener(DATA_CHANGED_EVENT, onChange);
  }, [submittable, loadReadiness]);

  async function confirmWithdraw() {
    setError(null);
    setWithdrawing(true);
    try {
      setDetail(await withdrawSubmission(assessmentId, withdrawReason.trim()));
      setWithdrawOpen(false);
      setWithdrawReason("");
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Couldn't withdraw this submission.");
      setWithdrawOpen(false);
      void refresh();
    } finally {
      setWithdrawing(false);
    }
  }

  async function download(kind: "tos" | "docx" | "pdf", versionNo: number) {
    setError(null);
    setDownloading(kind);
    try {
      const { blob, filename } =
        kind === "tos" ? await exportVersionTos(assessmentId, versionNo) : await exportVersionTqs(assessmentId, versionNo, kind);
      downloadBlob(blob, filename || `export.${kind === "tos" ? "xlsx" : kind}`);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Download failed.");
    } finally {
      setDownloading(null);
    }
  }

  if (!detail) return null;
  const current = detail.versions.find((v) => v.is_current) ?? detail.versions[0];

  return (
    <Card className="mb-8 space-y-5">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="space-y-1">
          <div className="flex flex-wrap items-center gap-2">
            <CardTitle>Review &amp; approval</CardTitle>
            {sub && <Badge tone={reviewTone(sub.status)}>{reviewSummaryText(sub)}</Badge>}
          </div>
          <CardDescription>
            {!sub
              ? "When the TOS and every question are ready, submit this exam for review."
              : locked
                ? `Version ${sub.current_version_no} is with reviewers (${sub.program_code}). Editing is locked.`
                : "Editing is unlocked. Submitting again creates a new version."}
          </CardDescription>
        </div>
        <div className="flex flex-wrap gap-2">
          {sub?.can_withdraw && (
            <Button variant="secondary" onClick={() => setWithdrawOpen(true)}>
              <Undo2 className="h-4 w-4" aria-hidden="true" />
              Withdraw
            </Button>
          )}
          {submittable && (
            <Button onClick={() => setSubmitOpen(true)} disabled={!readiness?.ready}>
              <Send className="h-4 w-4" aria-hidden="true" />
              {sub ? "Resubmit for review" : "Submit for review"}
            </Button>
          )}
        </div>
      </div>

      {submittable && readiness && !readiness.ready && (
        <div className="rounded-lg border border-border bg-surface p-4">
          <p className="mb-3 text-sm font-medium text-foreground">Before you can submit:</p>
          <ReadinessChecklist items={readiness.checklist} />
        </div>
      )}

      {error && <ErrorBanner message={error} />}

      {current && sub && (
        <div className="space-y-4">
          <ReviewTracker detail={detail} version={current} />
          <div className="flex flex-wrap items-center gap-2 border-t border-border pt-4">
            <span className="mr-1 text-xs text-muted-foreground">Submitted version {current.version_no}:</span>
            <Button variant="secondary" className="h-8 px-3 text-xs" loading={downloading === "tos"} onClick={() => void download("tos", current.version_no)}>
              <Download className="h-3.5 w-3.5" aria-hidden="true" />
              TOS (.xlsx)
            </Button>
            <Button variant="secondary" className="h-8 px-3 text-xs" loading={downloading === "docx"} onClick={() => void download("docx", current.version_no)}>
              <Download className="h-3.5 w-3.5" aria-hidden="true" />
              Questions (.docx)
            </Button>
            <Button variant="secondary" className="h-8 px-3 text-xs" loading={downloading === "pdf"} onClick={() => void download("pdf", current.version_no)}>
              <Download className="h-3.5 w-3.5" aria-hidden="true" />
              Questions (.pdf)
            </Button>
            <button
              type="button"
              onClick={() => setShowLog((v) => !v)}
              className="ml-auto inline-flex items-center gap-1 text-xs font-medium text-muted-foreground hover:text-foreground"
              aria-expanded={showLog}
            >
              Activity ({detail.timeline.length}) · {detail.versions.length} version{detail.versions.length === 1 ? "" : "s"}
              <ChevronDown className={`h-3.5 w-3.5 transition-transform ${showLog ? "rotate-180" : ""}`} />
            </button>
          </div>
          {showLog && <ReviewTimeline entries={detail.timeline} />}
        </div>
      )}

      <SubmitDialog
        open={submitOpen}
        assessmentId={assessmentId}
        onClose={() => setSubmitOpen(false)}
        onSubmitted={(d) => {
          setSubmitOpen(false);
          setDetail(d);
        }}
      />

      <Modal open={withdrawOpen} title="Withdraw this submission?" onClose={() => setWithdrawOpen(false)}>
        <div className="space-y-4">
          <p className="text-sm text-muted-foreground">
            It leaves the review queue and editing unlocks. The submitted version stays on record; your next submission
            becomes a new version.
          </p>
          <div className="space-y-1.5">
            <label htmlFor="withdraw-reason" className="text-sm font-medium text-foreground">
              Reason <span className="font-normal text-muted-foreground">(optional)</span>
            </label>
            <textarea
              id="withdraw-reason"
              rows={2}
              maxLength={2000}
              value={withdrawReason}
              onChange={(e) => setWithdrawReason(e.target.value)}
              className="w-full rounded-lg border border-border bg-surface px-3.5 py-2.5 text-sm text-foreground hover:border-border-strong focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
            />
          </div>
          <div className="flex justify-end gap-3">
            <Button variant="secondary" onClick={() => setWithdrawOpen(false)} disabled={withdrawing}>
              Cancel
            </Button>
            <Button onClick={() => void confirmWithdraw()} loading={withdrawing}>
              Withdraw
            </Button>
          </div>
        </div>
      </Modal>
    </Card>
  );
}
