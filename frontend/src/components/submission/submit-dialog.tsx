"use client";

import { FormEvent, useEffect, useState } from "react";
import { Loader2, Send } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Modal } from "@/components/ui/modal";
import { ErrorBanner } from "@/components/ui/error-banner";
import { ReadinessChecklist } from "@/components/submission/readiness-checklist";
import { getReadiness, submitForReview } from "@/lib/api/submission";
import { ApiError } from "@/lib/api-client";
import { useCurrentUser } from "@/lib/session";
import type { ReadinessResponse, SubmissionDetail } from "@/types/submission";

/**
 * Submit-for-review form. Re-checks readiness every time it opens; when the
 * assessment isn't ready the checklist is shown and Submit stays disabled.
 */
export function SubmitDialog({
  open,
  assessmentId,
  title,
  onClose,
  onSubmitted,
}: {
  open: boolean;
  assessmentId: number | string;
  title?: string;
  onClose: () => void;
  onSubmitted: (detail: SubmissionDetail) => void;
}) {
  const user = useCurrentUser();
  const [readiness, setReadiness] = useState<ReadinessResponse | null>(null);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [copies, setCopies] = useState("");
  const [note, setNote] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  useEffect(() => {
    if (!open) return;
    setReadiness(null);
    setLoadError(null);
    setError(null);
    getReadiness(assessmentId)
      .then(setReadiness)
      .catch((err) => setLoadError(err instanceof ApiError ? err.message : "Couldn't check readiness."));
  }, [open, assessmentId]);

  const copiesNumber = Number(copies);
  const copiesValid = Number.isInteger(copiesNumber) && copiesNumber > 0 && copiesNumber <= 10000;

  async function handleSubmit(e: FormEvent) {
    e.preventDefault();
    setError(null);
    if (!copiesValid) return setError("Enter the number of copies to print (a whole number, at least 1).");
    setSubmitting(true);
    try {
      const detail = await submitForReview(assessmentId, { copies_requested: copiesNumber, faculty_note: note.trim() || null });
      setCopies("");
      setNote("");
      onSubmitted(detail);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Couldn't submit this assessment.");
      // Readiness may have changed underneath us (e.g. a question was deleted elsewhere).
      getReadiness(assessmentId).then(setReadiness).catch(() => undefined);
    } finally {
      setSubmitting(false);
    }
  }

  const firstStage = user.role === "program_head" ? "QA Officer (as program head, you skip the Program Head stage)" : "your Program Head";

  return (
    <Modal open={open} title={title ? `Submit “${title}” for review` : "Submit for review"} onClose={onClose}>
      {loadError ? (
        <ErrorBanner message={loadError} />
      ) : !readiness ? (
        <div className="flex justify-center py-6">
          <Loader2 className="h-5 w-5 animate-spin text-muted-foreground" aria-hidden="true" />
        </div>
      ) : (
        <form onSubmit={handleSubmit} className="space-y-5" noValidate>
          <ReadinessChecklist items={readiness.checklist} />

          {readiness.ready && !readiness.can_submit && (
            <p className="text-sm text-muted-foreground">This assessment is already under review.</p>
          )}

          {readiness.can_submit && (
            <>
              <div className="space-y-1.5">
                <label htmlFor="copies" className="text-sm font-medium text-foreground">
                  Number of copies to print
                </label>
                <Input
                  id="copies"
                  type="number"
                  inputMode="numeric"
                  min={1}
                  step={1}
                  autoFocus
                  value={copies}
                  onChange={(e) => setCopies(e.target.value)}
                  error={copies !== "" && !copiesValid}
                />
              </div>
              <div className="space-y-1.5">
                <label htmlFor="note" className="text-sm font-medium text-foreground">
                  Note to reviewers <span className="font-normal text-muted-foreground">(optional)</span>
                </label>
                <textarea
                  id="note"
                  rows={3}
                  maxLength={2000}
                  value={note}
                  onChange={(e) => setNote(e.target.value)}
                  className="w-full rounded-lg border border-border bg-surface px-3.5 py-2.5 text-sm text-foreground placeholder:text-muted-foreground hover:border-border-strong focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-2 focus-visible:ring-offset-background"
                />
              </div>
              <p className="text-xs text-muted-foreground">
                The current TOS and questions are frozen as a new version and sent to {firstStage}. You can&apos;t edit
                while it&apos;s under review; you can withdraw it until a reviewer starts on it.
              </p>
            </>
          )}

          {error && <p className="text-sm text-danger">{error}</p>}

          <div className="flex justify-end gap-3">
            <Button type="button" variant="secondary" onClick={onClose} disabled={submitting}>
              Cancel
            </Button>
            <Button type="submit" loading={submitting} disabled={!readiness.can_submit}>
              <Send className="h-4 w-4" aria-hidden="true" />
              Submit for review
            </Button>
          </div>
        </form>
      )}
    </Modal>
  );
}
