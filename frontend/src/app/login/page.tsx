"use client";

import { FormEvent, useState } from "react";
import { useRouter } from "next/navigation";
import { AlertTriangle, ArrowRight, Eye, EyeOff, ShieldCheck } from "lucide-react";
import { LoginBrandPanel } from "@/components/brand/login-brand-panel";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { ErrorBanner } from "@/components/ui/error-banner";
import { login } from "@/lib/api/auth";
import { setToken } from "@/lib/auth";
import { ApiError } from "@/lib/api-client";
import { PRODUCT_NAME, useBranding } from "@/lib/branding";
import { homeForRole } from "@/lib/roles";

export default function LoginPage() {
  const router = useRouter();
  const { branding } = useBranding();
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
          // Wrong password (401), locked (423), deactivated (403): the backend's own message.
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
    <div className="flex min-h-screen flex-col lg:flex-row">
      {/* Navy brand panel: full half on large screens, compact header on narrow ones. */}
      <LoginBrandPanel branding={branding} className="hidden lg:flex lg:w-1/2" />
      <LoginBrandPanel branding={branding} compact className="lg:hidden" />

      <main className="flex flex-1 flex-col bg-background">
        <div className="flex flex-1 items-center justify-center px-6 py-12">
          <div className="w-full max-w-sm animate-fade-in-up">
            <p className="text-xs font-semibold uppercase tracking-[0.2em] text-primary-strong">Faculty &amp; Staff Access</p>
            <h2 className="mt-2 font-display text-3xl font-bold text-foreground">Sign In</h2>
            <p className="mt-2 text-sm text-muted-foreground">Use the account issued by your system administrator.</p>

            <div className="mt-8 space-y-4">
              {connectionError && (
                <ErrorBanner message={connectionError} onRetry={() => void attemptLogin()} retrying={submitting} />
              )}
              {fieldError && (
                <div role="alert" className="flex items-start gap-2.5 rounded-lg border border-danger/30 bg-danger/10 p-3 text-sm text-danger">
                  <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
                  <span>{fieldError}</span>
                </div>
              )}

              {/* method="post": if JS fails, credentials never end up in the URL. */}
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
                    className="bg-elevated"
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
                      className="bg-elevated pr-10"
                    />
                    <button
                      type="button"
                      onClick={() => setShowPassword((v) => !v)}
                      className="absolute inset-y-0 right-0 flex w-10 items-center justify-center text-muted-foreground transition-colors hover:text-foreground"
                      aria-label={showPassword ? "Hide password" : "Show password"}
                    >
                      {showPassword ? <EyeOff className="h-4 w-4" /> : <Eye className="h-4 w-4" />}
                    </button>
                  </div>
                </div>

                <Button type="submit" variant="primary" loading={submitting} className="w-full font-semibold uppercase tracking-[0.12em]">
                  {submitting ? "Signing in…" : (
                    <>
                      Sign In <ArrowRight className="h-4 w-4" aria-hidden="true" />
                    </>
                  )}
                </Button>
              </form>

              <p className="text-center text-sm text-muted-foreground">
                Forgot your password? Contact your system administrator.
              </p>
              <p className="flex items-center justify-center gap-1.5 text-xs text-muted-foreground">
                <ShieldCheck className="h-3.5 w-3.5" aria-hidden="true" />
                Authorized personnel only. All activity is logged.
              </p>
            </div>
          </div>
        </div>

        <footer className="border-t border-border px-6 py-4 text-center text-xs text-muted-foreground">
          © {new Date().getFullYear()} {branding.institution_name} · {PRODUCT_NAME}
        </footer>
      </main>
    </div>
  );
}
