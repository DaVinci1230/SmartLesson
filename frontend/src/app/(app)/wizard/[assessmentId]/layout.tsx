"use client";

import { useParams, usePathname } from "next/navigation";
import Link from "next/link";
import { ArrowLeft } from "lucide-react";
import { WizardStepper } from "@/components/wizard/stepper";
import { LockBanner } from "@/components/submission/lock-banner";
import { SubmissionPanel } from "@/components/submission/submission-panel";
import { WizardSubmissionProvider, useWizardSubmission } from "@/lib/wizard/submission-context";

function StepBody({ assessmentId, children }: { assessmentId: string; children: React.ReactNode }) {
  const pathname = usePathname();
  const { locked } = useWizardSubmission();
  const onQuestionsStep = pathname?.endsWith("/questions") ?? false;

  return (
    <>
      <LockBanner assessmentId={assessmentId} onQuestionsStep={onQuestionsStep} />
      {onQuestionsStep && <SubmissionPanel assessmentId={assessmentId} />}
      {/* Read-only while under review: a disabled fieldset disables every form
          control inside the step in one place. `contents` keeps layout intact.
          The backend independently answers 409 to any write. */}
      <fieldset disabled={locked} aria-disabled={locked} className="contents">
        {children}
      </fieldset>
    </>
  );
}

/** Adds the per-assessment wizard step indicator on top of the shared (app) shell. */
export default function AssessmentWizardLayout({ children }: { children: React.ReactNode }) {
  const params = useParams<{ assessmentId: string }>();
  const assessmentId = params.assessmentId;

  return (
    <WizardSubmissionProvider assessmentId={assessmentId}>
      <div className="border-b border-border bg-surface/40 px-6 py-2">
        <Link
          href="/dashboard"
          className="inline-flex items-center gap-1.5 text-xs text-muted-foreground hover:text-foreground"
        >
          <ArrowLeft className="h-3.5 w-3.5" aria-hidden="true" />
          Back to dashboard
        </Link>
      </div>
      <WizardStepper assessmentId={assessmentId} />
      <StepBody assessmentId={assessmentId}>{children}</StepBody>
    </WizardSubmissionProvider>
  );
}
