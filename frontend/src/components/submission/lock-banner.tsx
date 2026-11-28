"use client";

import Link from "next/link";
import { Lock } from "lucide-react";
import { reviewSummaryText } from "@/lib/review";
import { useWizardSubmission } from "@/lib/wizard/submission-context";

/** Shown on every wizard step while the assessment is frozen under review. */
export function LockBanner({ assessmentId, onQuestionsStep }: { assessmentId: string; onQuestionsStep: boolean }) {
  const { detail, locked } = useWizardSubmission();
  const sub = detail?.submission;
  if (!locked || !sub) return null;

  return (
    <div className="mb-6 flex flex-wrap items-start gap-3 rounded-lg border border-primary/30 bg-primary-muted p-3.5 text-sm" role="status">
      <Lock className="mt-0.5 h-4 w-4 shrink-0 text-primary-strong" aria-hidden="true" />
      <div className="min-w-0 flex-1 space-y-0.5">
        <p className="font-medium text-foreground">
          {reviewSummaryText(sub)}
          {sub.current_version_no ? ` · version ${sub.current_version_no}` : ""}
        </p>
        <p className="text-foreground/80">
          Editing is locked while this assessment is under review. You can still view every step and download exports.
        </p>
      </div>
      {!onQuestionsStep && (
        <Link
          href={`/wizard/${assessmentId}/questions`}
          className="shrink-0 self-center text-sm font-medium text-primary-strong hover:underline"
        >
          View review status
        </Link>
      )}
    </div>
  );
}
