import { cn } from "@/lib/utils";

/** Angelo mark: a dark rounded tile with an amber upward edge/chevron. */
export function LogoMark({ className }: { className?: string }) {
  return (
    <svg
      viewBox="0 0 32 32"
      fill="none"
      className={cn("h-8 w-8", className)}
      aria-hidden="true"
    >
      <rect width="32" height="32" rx="9" fill="hsl(var(--surface-hover))" />
      <rect width="32" height="32" rx="9" stroke="hsl(var(--border-strong))" />
      <path
        d="M8 20.5 14.5 14l4 4L24 9.5"
        stroke="hsl(var(--primary))"
        strokeWidth="2.25"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
      <path
        d="M18.5 9.5H24V15"
        stroke="hsl(var(--primary))"
        strokeWidth="2.25"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
    </svg>
  );
}

/** Full lockup: mark + wordmark. Use `withTagline` on marketing/auth surfaces. */
export function Logo({
  className,
  withTagline = false,
}: {
  className?: string;
  withTagline?: boolean;
}) {
  return (
    <div className={cn("flex items-center gap-2.5", className)}>
      <LogoMark />
      <div className="flex flex-col leading-none">
        <span className="font-display text-base font-semibold tracking-tight text-foreground">
          Angelo
        </span>
        {withTagline && (
          <span className="mt-1 text-xs text-muted-foreground">by SmartLesson</span>
        )}
      </div>
    </div>
  );
}
