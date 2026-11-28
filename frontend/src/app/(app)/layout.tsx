"use client";

import { useEffect } from "react";
import { useRouter } from "next/navigation";
import { Loader2 } from "lucide-react";
import { useRequireAuth } from "@/hooks/use-require-auth";
import { SessionProvider, useSession } from "@/lib/session";
import { AppTopbar } from "@/components/layout/topbar";
import { Sidebar } from "@/components/layout/sidebar";
import { ErrorBanner } from "@/components/ui/error-banner";

function Spinner() {
  return (
    <div className="flex min-h-screen items-center justify-center">
      <Loader2 className="h-5 w-5 animate-spin text-muted-foreground" aria-hidden="true" />
    </div>
  );
}

function Shell({ children }: { children: React.ReactNode }) {
  const { state, refresh } = useSession();
  const router = useRouter();
  const mustChange = state.status === "ready" && state.user.must_change_password;

  useEffect(() => {
    if (mustChange) router.replace("/change-password");
  }, [mustChange, router]);

  if (state.status === "loading" || mustChange) return <Spinner />;
  if (state.status === "error") {
    return (
      <div className="mx-auto max-w-md px-6 py-20">
        <ErrorBanner message={state.message} onRetry={refresh} />
      </div>
    );
  }

  return (
    <div className="flex min-h-screen bg-background">
      <Sidebar />
      <div className="flex min-w-0 flex-1 flex-col">
        <AppTopbar />
        <main className="mx-auto w-full min-w-0 max-w-6xl flex-1 px-6 py-10">{children}</main>
      </div>
    </div>
  );
}

/**
 * Shared shell for every authenticated route. Route group only — doesn't
 * affect URLs. Per-area role guards live in each area's own layout
 * (dashboard/, wizard/, admin/, reviews/).
 */
export default function AppLayout({ children }: { children: React.ReactNode }) {
  const status = useRequireAuth();
  if (status === "checking") return <Spinner />;
  return (
    <SessionProvider>
      <Shell>{children}</Shell>
    </SessionProvider>
  );
}
