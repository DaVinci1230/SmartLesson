"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";
import { LogOut } from "lucide-react";
import { Logo } from "@/components/brand/logo";
import { Button } from "@/components/ui/button";
import { clearToken } from "@/lib/auth";
import { logout } from "@/lib/api/auth";

/** Shared header for every authenticated route (dashboard, wizard, ...). */
export function AppTopbar() {
  const router = useRouter();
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
    <header className="border-b border-border">
      <div className="mx-auto flex h-16 max-w-5xl items-center justify-between px-6">
        <Logo />
        <Button variant="ghost" onClick={handleLogout} loading={loggingOut} className="h-9 px-3">
          <LogOut className="h-4 w-4" aria-hidden="true" />
          Log out
        </Button>
      </div>
    </header>
  );
}
