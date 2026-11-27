"use client";

import { useParams } from "next/navigation";
import Link from "next/link";
import { ArrowLeft } from "lucide-react";
import { WizardStepper } from "@/components/wizard/stepper";

/** Adds the per-assessment wizard step indicator on top of the shared (app) shell. */
export default function AssessmentWizardLayout({ children }: { children: React.ReactNode }) {
  const params = useParams<{ assessmentId: string }>();
  const assessmentId = params.assessmentId;

  return (
    <>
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
      {children}
    </>
  );
}
