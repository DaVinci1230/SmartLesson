"use client";

import { FormEvent, useEffect, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { Loader2, ShieldCheck } from "lucide-react";
import { InstitutionLogo } from "@/components/brand/logo";
import { PRODUCT_NAME, useBranding } from "@/lib/branding";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { ErrorBanner } from "@/components/ui/error-banner";
import { changePassword, me } from "@/lib/api/auth";
import { ApiError } from "@/lib/api-client";
import { isAuthenticated, setToken } from "@/lib/auth";
import { homeForRole } from "@/lib/roles";
import type { SessionInfo } from "@/types/auth";

const MIN_LENGTH = 10; // mirrors core/config.PASSWORD_MIN_LENGTH

/**
 * Standalone (no app shell): reachable while a forced change is pending,
 * when every other API call answers 403 password_change_required.
 */
export default function ChangePasswordPage() {
  const router = useRouter();
  const { branding } = useBranding();
  const [user, setUser] = useState<SessionInfo | null>(null);
  const [current, setCurrent] = useState("");
  const [next, setNext] = useState("");
  const [confirm, setConfirm] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [connectionError, setConnectionError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  useEffect(() => {
    if (!isAuthenticated()) {
      router.replace("/login");
      return;
    }
    me()
      .then(setUser)
      .catch((err) => {
        if (err instanceof ApiError && err.kind !== "unauthorized") setConnectionError(err.message);
      });
  }, [router]);

  const forced = user?.must_change_password ?? false;
  const tooShort = next.length > 0 && next.length < MIN_LENGTH;
  const mismatch = confirm.length > 0 && confirm !== next;

  async function handleSubmit(e: FormEvent) {
    e.preventDefault();
    setError(null);
    if (next.length < MIN_LENGTH) return setError(`New password must be at least ${MIN_LENGTH} characters.`);
    if (next !== confirm) return setError("The new passwords don't match.");
    if (next === current) return setError("New password must be different from the current one.");

    setSubmitting(true);
    try {
      const token = await changePassword({ current_password: current, new_password: next });
      setToken(token.access_token);
      router.replace(homeForRole(token.role));
    } catch (err) {
      if (err instanceof ApiError && (err.kind === "network" || err.kind === "bad_gateway")) {
        setConnectionError(err.message);
      } else {
        setError(err instanceof ApiError ? err.message : "Couldn't change your password.");
      }
    } finally {
      setSubmitting(false);
    }
  }

  if (!user && !connectionError) {
    return (
      <div className="flex min-h-screen items-center justify-center">
        <Loader2 className="h-5 w-5 animate-spin text-muted-foreground" aria-hidden="true" />
      </div>
    );
  }

  return (
    <main className="flex min-h-screen items-center justify-center px-4">
      <div className="w-full max-w-sm animate-fade-in-up">
        <div className="mb-8 flex flex-col items-center gap-3 text-center">
          <InstitutionLogo logoUrl={branding.logo_url} className="h-16 w-16" />
          <div>
            <p className="font-display text-lg font-bold text-foreground">{PRODUCT_NAME}</p>
            <p className="text-xs text-muted-foreground">{branding.institution_name}</p>
          </div>
        </div>

        <div className="rounded-2xl border border-border bg-elevated p-8 shadow-card">
          <div className="mb-6 space-y-1.5">
            <div className="flex items-center gap-2">
              <ShieldCheck className="h-5 w-5 text-primary-strong" aria-hidden="true" />
              <h1 className="font-display text-xl font-semibold tracking-tight text-foreground">
                {forced ? "Set a new password" : "Change password"}
              </h1>
            </div>
            <p className="text-sm text-muted-foreground">
              {forced
                ? "Your account is using a temporary password. Choose your own to continue."
                : "Changing your password signs you out everywhere else."}
            </p>
            {user && (
              <p className="text-xs text-muted-foreground">
                Signed in as <span className="font-medium text-foreground">{user.username}</span>
              </p>
            )}
          </div>

          {connectionError && (
            <div className="mb-5">
              <ErrorBanner message={connectionError} />
            </div>
          )}

          <form onSubmit={handleSubmit} method="post" className="space-y-4" noValidate>
            {/* Hidden username helps password managers file the new password correctly. */}
            <input type="text" name="username" autoComplete="username" value={user?.username ?? ""} readOnly hidden />
            <div className="space-y-1.5">
              <label htmlFor="current" className="text-sm font-medium text-foreground">
                {forced ? "Temporary password" : "Current password"}
              </label>
              <Input
                id="current"
                type="password"
                autoComplete="current-password"
                autoFocus
                value={current}
                onChange={(e) => setCurrent(e.target.value)}
              />
            </div>
            <div className="space-y-1.5">
              <label htmlFor="new" className="text-sm font-medium text-foreground">
                New password
              </label>
              <Input
                id="new"
                type="password"
                autoComplete="new-password"
                value={next}
                onChange={(e) => setNext(e.target.value)}
                error={tooShort}
              />
              <p className={tooShort ? "text-xs text-danger" : "text-xs text-muted-foreground"}>
                At least {MIN_LENGTH} characters.
              </p>
            </div>
            <div className="space-y-1.5">
              <label htmlFor="confirm" className="text-sm font-medium text-foreground">
                Confirm new password
              </label>
              <Input
                id="confirm"
                type="password"
                autoComplete="new-password"
                value={confirm}
                onChange={(e) => setConfirm(e.target.value)}
                error={mismatch}
              />
              {mismatch && <p className="text-xs text-danger">Doesn&apos;t match.</p>}
            </div>

            {error && <p className="text-sm text-danger">{error}</p>}

            <Button type="submit" variant="primary" loading={submitting} className="w-full">
              {submitting ? "Saving…" : "Save new password"}
            </Button>
          </form>
        </div>

        {!forced && user && (
          <p className="mt-6 text-center text-sm">
            <Link href={homeForRole(user.role)} className="text-muted-foreground hover:text-foreground">
              Cancel
            </Link>
          </p>
        )}
      </div>
    </main>
  );
}
