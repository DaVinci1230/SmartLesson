"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { Check } from "lucide-react";
import { cn } from "@/lib/utils";
import { WIZARD_STEPS } from "@/lib/wizard/steps";
import { getWizardUnlockedIndex } from "@/lib/wizard/progress";

/**
 * Persistent step indicator for the syllabus-to-exam wizard. Renders
 * synchronously off localStorage — safe because this only ever mounts
 * inside the wizard layout's auth-gated subtree, which is already
 * client-side-only by the time it renders (see useRequireAuth).
 */
export function WizardStepper() {
  const pathname = usePathname();
  const unlockedIndex = getWizardUnlockedIndex();
  const currentIndex = WIZARD_STEPS.findIndex((step) => pathname?.startsWith(step.href));

  return (
    <nav aria-label="Workflow progress" className="border-b border-border bg-surface/40">
      <ol className="mx-auto flex max-w-5xl items-center px-6 py-5">
        {WIZARD_STEPS.map((step, index) => {
          const isCompleted = index < unlockedIndex;
          const isCurrent = index === currentIndex;
          const isReachable = index <= unlockedIndex;
          const isLast = index === WIZARD_STEPS.length - 1;

          const circle = (
            <span
              className={cn(
                "flex h-7 w-7 shrink-0 items-center justify-center rounded-full border text-xs font-semibold transition-colors",
                isCompleted && "border-primary bg-primary text-primary-foreground",
                isCurrent && !isCompleted && "border-primary text-primary",
                !isCompleted && !isCurrent && "border-border-strong text-muted-foreground"
              )}
            >
              {isCompleted ? <Check className="h-3.5 w-3.5" aria-hidden="true" /> : index + 1}
            </span>
          );

          const label = (
            <span
              className={cn(
                "hidden text-sm font-medium transition-colors sm:inline",
                isCurrent || isCompleted ? "text-foreground" : "text-muted-foreground"
              )}
            >
              {step.label}
            </span>
          );

          return (
            <li key={step.id} className={cn("flex items-center", !isLast && "flex-1")}>
              {isReachable ? (
                <Link href={step.href} className="flex items-center gap-2.5">
                  {circle}
                  {label}
                </Link>
              ) : (
                <span
                  className="flex cursor-not-allowed items-center gap-2.5 opacity-60"
                  aria-disabled="true"
                >
                  {circle}
                  {label}
                </span>
              )}
              {!isLast && (
                <div className={cn("mx-4 h-px flex-1", isCompleted ? "bg-primary" : "bg-border")} />
              )}
            </li>
          );
        })}
      </ol>
    </nav>
  );
}
