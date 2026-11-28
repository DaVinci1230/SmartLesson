"use client";

import { FormEvent, useState } from "react";
import { useRouter } from "next/navigation";
import { Eye, EyeOff } from "lucide-react";
import { Logo } from "@/components/brand/logo";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { ErrorBanner } from "@/components/ui/error-banner";
import { login } from "@/lib/api/auth";
import { setToken } from "@/lib/auth";
import { ApiError } from "@/lib/api-client";
import { homeForRole } from "@/lib/roles";

export default function LoginPage() {
  const router = useRouter();
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [fieldError, setFieldError] = useState<string | null>(null);
  const [connectionError, setConnectionError] = useState<string | null>(null);

  async function attemptLogin() {
    setFieldError(null);
    setConnectionError(null);
    setSubmitting(true);
    try {
      const { access_token, role, must_change_password } = await login({ username, password });
      setToken(access_token);
      router.push(must_change_password ? "/change-password" : homeForRole(role));
    } catch (err) {
      if (err instanceof ApiError) {
        if (err.kind === "bad_gateway" || err.kind === "network") {
          setConnectionError(err.message);
        } else {
          setFieldError(err.message || "Invalid username or password.");
        }
      } else {
        setConnectionError("Something went wrong. Please try again.");
      }
    } finally {
      setSubmitting(false);
    }
  }

  function handleSubmit(e: FormEvent) {
    e.preventDefault();
    void attemptLogin();
  }

  return (
    <main className="relative flex min-h-screen items-center justify-center overflow-hidden px-4">
      {/* Ambient amber glow behind the card — the one deliberate flourish on an otherwise restrained screen. */}
      <div
        className="pointer-events-none absolute left-1/2 top-1/2 h-[560px] w-[560px] -translate-x-1/2 -translate-y-1/2 rounded-full bg-primary/10 blur-[120px]"
        aria-hidden="true"
      />

      <div className="relative w-full max-w-sm animate-fade-in-up">
        <div className="mb-8 flex justify-center">
          <Logo withTagline />
        </div>

        <div className="rounded-2xl border border-border bg-surface p-8 shadow-card">
          <div className="mb-6 space-y-1.5">
            <h1 className="font-display text-xl font-semibold tracking-tight text-foreground">
              Welcome back
            </h1>
            <p className="text-sm text-muted-foreground">
              Sign in to continue to SmartLesson.
            </p>
          </div>

          {connectionError && (
            <div className="mb-5">
              <ErrorBanner
                message={connectionError}
                onRetry={() => void attemptLogin()}
                retrying={submitting}
              />
            </div>
          )}

          {/* method="post": if JS fails to load/run, the browser's own form
              submission still won't put credentials in the URL query string. */}
          <form onSubmit={handleSubmit} method="post" className="space-y-4" noValidate>
            <div className="space-y-1.5">
              <label htmlFor="username" className="text-sm font-medium text-foreground">
                Username
              </label>
              <Input
                id="username"
                name="username"
                autoComplete="username"
                autoFocus
                required
                value={username}
                onChange={(e) => setUsername(e.target.value)}
                error={Boolean(fieldError)}
              />
            </div>

            <div className="space-y-1.5">
              <label htmlFor="password" className="text-sm font-medium text-foreground">
                Password
              </label>
              <div className="relative">
                <Input
                  id="password"
                  name="password"
                  type={showPassword ? "text" : "password"}
                  autoComplete="current-password"
                  required
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  error={Boolean(fieldError)}
                  className="pr-10"
                />
                <button
                  type="button"
                  onClick={() => setShowPassword((v) => !v)}
                  className="absolute inset-y-0 right-0 flex w-10 items-center justify-center text-muted-foreground transition-colors hover:text-foreground"
                  aria-label={showPassword ? "Hide password" : "Show password"}
                  tabIndex={-1}
                >
                  {showPassword ? <EyeOff className="h-4 w-4" /> : <Eye className="h-4 w-4" />}
                </button>
              </div>
              {fieldError && <p className="text-sm text-danger">{fieldError}</p>}
            </div>

            <Button type="submit" variant="primary" loading={submitting} className="w-full">
              {submitting ? "Signing in…" : "Sign in"}
            </Button>
          </form>
        </div>

        <p className="mt-6 text-center text-xs text-muted-foreground">
          Angelo &middot; SmartLesson&apos;s syllabus-to-exam workflow
        </p>
      </div>
    </main>
  );
}
