"use client";

import { useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { KeyRound, LogOut } from "lucide-react";
import { Button } from "@/components/ui/button";
import { clearToken } from "@/lib/auth";
import { logout } from "@/lib/api/auth";
import { useCurrentUser } from "@/lib/session";
import { ROLE_LABEL } from "@/lib/roles";
import { useBranding } from "@/lib/branding";
import { NotificationBell } from "@/components/layout/notification-bell";

/** Shared header for every authenticated route: who's signed in, and as what. */
export function AppTopbar() {
  const router = useRouter();
  const user = useCurrentUser();
  const { branding } = useBranding();
  const [loggingOut, setLoggingOut] = useState(false);

  async function handleLogout() {
    setLoggingOut(true);
    try {
      await logout();
    } catch {
      // Best-effort: even if the backend call fails (e.g. already expired),
      // still clear the local session and send the user to /login.
    } finally {
      clearToken();
      router.push("/login");
    }
  }

  return (
    <header className="sticky top-0 z-30 border-b border-border bg-elevated/95 backdrop-blur">
      <div className="flex h-16 items-center justify-between gap-4 px-6">
        <p className="hidden truncate font-display text-sm font-semibold text-foreground md:block">{branding.institution_name}</p>
        <div className="ml-auto flex items-center gap-2">
          <div className="hidden text-right sm:block">
            <p className="text-sm font-medium leading-tight text-foreground">{user.full_name}</p>
            <p className="text-xs leading-tight text-muted-foreground">
              {ROLE_LABEL[user.role]}
              {user.program ? ` · ${user.program.code}` : ""}
            </p>
          </div>
          <NotificationBell />
          <Link
            href="/change-password"
            title="Change password"
            aria-label="Change password"
            className="flex h-9 w-9 items-center justify-center rounded-lg text-muted-foreground transition-colors hover:bg-surface hover:text-foreground"
          >
            <KeyRound className="h-4 w-4" aria-hidden="true" />
          </Link>
          <Button variant="ghost" onClick={handleLogout} loading={loggingOut} className="h-9 px-3">
            <LogOut className="h-4 w-4" aria-hidden="true" />
            Log out
          </Button>
        </div>
      </div>
    </header>
  );
}
