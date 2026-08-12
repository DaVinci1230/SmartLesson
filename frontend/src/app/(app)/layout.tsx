"use client";

import { Loader2 } from "lucide-react";
import { useRequireAuth } from "@/hooks/use-require-auth";
import { AppTopbar } from "@/components/layout/topbar";
import { Sidebar } from "@/components/layout/sidebar";

/**
 * Shared shell for every authenticated route (dashboard, wizard, ...).
 * Route group only — doesn't affect URLs (/dashboard, /wizard/* stay as-is).
 */
export default function AppLayout({ children }: { children: React.ReactNode }) {
  const status = useRequireAuth();

  if (status === "checking") {
    return (
      <div className="flex min-h-screen items-center justify-center">
        <Loader2 className="h-5 w-5 animate-spin text-muted-foreground" aria-hidden="true" />
      </div>
    );
  }

  return (
    <div className="min-h-screen">
      <AppTopbar />
      <div className="flex">
        <Sidebar />
        <main className="mx-auto min-w-0 max-w-5xl flex-1 px-6 py-10">{children}</main>
      </div>
    </div>
  );
}
