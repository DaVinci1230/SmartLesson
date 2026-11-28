"use client";

import { useEffect } from "react";
import { useRouter } from "next/navigation";
import { Loader2 } from "lucide-react";
import { useCurrentUser } from "@/lib/session";
import { homeForRole } from "@/lib/roles";
import type { Role } from "@/types/auth";

/**
 * Renders children only for the listed roles; anyone else is sent to their
 * own landing page. UX only — the backend independently rejects (403) every
 * request a role isn't allowed to make.
 */
export function RequireRole({ roles, children }: { roles: Role[]; children: React.ReactNode }) {
  const user = useCurrentUser();
  const router = useRouter();
  const allowed = roles.includes(user.role);

  useEffect(() => {
    if (!allowed) router.replace(homeForRole(user.role));
  }, [allowed, router, user.role]);

  if (!allowed) {
    return (
      <div className="flex justify-center py-20">
        <Loader2 className="h-5 w-5 animate-spin text-muted-foreground" aria-hidden="true" />
      </div>
    );
  }
  return <>{children}</>;
}
