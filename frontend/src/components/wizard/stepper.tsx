"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { cn } from "@/lib/utils";
import { wizardSteps } from "@/lib/wizard/steps";

/**
 * Persistent step indicator for one assessment's syllabus-to-exam wizard.
 * Every step is always reachable -- there's no cross-assessment "unlocked"
 * state anymore (that was a single global localStorage counter, which made
 * no sense once multiple assessments exist). Each step's own page already
 * handles a missing prerequisite gracefully.
 */
export function WizardStepper({ assessmentId }: { assessmentId: string }) {
  const pathname = usePathname();
  const steps = wizardSteps(assessmentId);
  const currentIndex = steps.findIndex((step) => pathname?.startsWith(step.href));

  return (
    <nav aria-label="Workflow progress" className="border-b border-border bg-surface/40">
      <ol className="mx-auto flex max-w-5xl items-center px-6 py-5">
        {steps.map((step, index) => {
          const isCurrent = index === currentIndex;
          const isPast = currentIndex >= 0 && index < currentIndex;
          const isLast = index === steps.length - 1;

          return (
            <li key={step.id} className={cn("flex items-center", !isLast && "flex-1")}>
              <Link href={step.href} className="flex items-center gap-2.5">
                <span
                  className={cn(
                    "flex h-7 w-7 shrink-0 items-center justify-center rounded-full border text-xs font-semibold transition-colors",
                    isPast && "border-primary bg-primary text-primary-foreground",
                    isCurrent && !isPast && "border-primary text-primary-strong",
                    !isPast && !isCurrent && "border-border-strong text-muted-foreground"
                  )}
                >
                  {index + 1}
                </span>
                <span
                  className={cn(
                    "hidden text-sm font-medium transition-colors sm:inline",
                    isCurrent || isPast ? "text-foreground" : "text-muted-foreground"
                  )}
                >
                  {step.label}
                </span>
              </Link>
              {!isLast && (
                <div className={cn("mx-4 h-px flex-1", isPast ? "bg-primary" : "bg-border")} />
              )}
            </li>
          );
        })}
      </ol>
    </nav>
  );
}
