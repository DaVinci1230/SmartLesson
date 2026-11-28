import { InstitutionLogo } from "@/components/brand/logo";
import { cn } from "@/lib/utils";
import type { Branding } from "@/types/branding";

export const LOGIN_PITCH =
  "Generate Tables of Specifications and test questions with AI, route them through Program Head, QA, and Academic Office review, and send approved exams to print — all in one secure platform.";

/**
 * The navy left half of the login page. Shared with Settings → Branding's
 * live preview so the preview is the real thing, not an approximation.
 * `compact` is the narrow-screen header form (and the small preview).
 */
export function LoginBrandPanel({
  branding,
  compact = false,
  className,
}: {
  branding: Branding;
  compact?: boolean;
  className?: string;
}) {
  if (compact) {
    return (
      <div className={cn("bg-grid-navy flex items-center gap-3 px-5 py-4", className)}>
        <InstitutionLogo logoUrl={branding.logo_url} className="h-10 w-10 shrink-0" />
        <div className="min-w-0 leading-tight">
          <p className="truncate font-display text-base font-bold text-primary">{branding.institution_name}</p>
          <p className="truncate text-[10px] uppercase tracking-[0.18em] text-navy-muted">{branding.college_name}</p>
        </div>
      </div>
    );
  }

  return (
    <div className={cn("bg-grid-navy flex flex-col items-center justify-center px-10 py-12 text-center", className)}>
      <div className="flex max-w-md flex-col items-center">
        <InstitutionLogo logoUrl={branding.logo_url} className="h-24 w-24" alt={`${branding.institution_name} logo`} />
        <h1 className="mt-8 font-display text-4xl font-bold leading-tight text-navy-foreground lg:text-5xl">
          Exam Preparation,
          <span className="block italic text-primary">Simplified.</span>
        </h1>
        <p className="mt-5 text-sm leading-relaxed text-navy-muted lg:text-base">{LOGIN_PITCH}</p>
        <div className="my-8 h-px w-16 bg-primary/60" aria-hidden="true" />
        <p className="font-display text-lg font-semibold text-primary">{branding.institution_name}</p>
        <p className="mt-1.5 text-[11px] uppercase tracking-[0.22em] text-navy-muted">{branding.college_name}</p>
      </div>
    </div>
  );
}
