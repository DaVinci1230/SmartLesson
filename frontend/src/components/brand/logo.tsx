/* eslint-disable @next/next/no-img-element -- the logo is served by the API at runtime, not a static asset */
import { GraduationCap } from "lucide-react";
import { logoSrc } from "@/lib/api/branding";
import { PRODUCT_NAME } from "@/lib/branding";
import { cn } from "@/lib/utils";

/**
 * The institution's logo if one is configured (Settings → Branding),
 * otherwise a gold circle with a graduation cap.
 */
export function InstitutionLogo({
  logoUrl,
  className,
  alt = "Institution logo",
}: {
  logoUrl: string | null;
  className?: string;
  alt?: string;
}) {
  const src = logoSrc(logoUrl);
  if (src) {
    // Uploaded logos often have their own (white) background; a deliberate
    // rounded tile makes that look intentional on navy as well as on white.
    return (
      <span className={cn("flex h-12 w-12 items-center justify-center overflow-hidden rounded-xl bg-elevated p-1 shadow-card", className)}>
        <img src={src} alt={alt} className="h-full w-full object-contain" />
      </span>
    );
  }
  return (
    <span
      className={cn("flex h-12 w-12 items-center justify-center rounded-full bg-primary text-primary-foreground", className)}
      aria-hidden="true"
    >
      <GraduationCap className="h-1/2 w-1/2" />
    </span>
  );
}

/** Compact lockup for dark (navy) surfaces: logo + product name + institution. */
export function BrandLockup({
  logoUrl,
  institutionName,
  className,
}: {
  logoUrl: string | null;
  institutionName: string;
  className?: string;
}) {
  return (
    <div className={cn("flex items-center gap-3", className)}>
      <InstitutionLogo logoUrl={logoUrl} className="h-10 w-10 shrink-0" />
      <div className="min-w-0 leading-tight">
        <p className="font-display text-base font-bold text-navy-foreground">{PRODUCT_NAME}</p>
        <p className="truncate text-xs text-navy-muted" title={institutionName}>
          {institutionName}
        </p>
      </div>
    </div>
  );
}
