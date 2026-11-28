"use client";

import { RequireRole } from "@/components/auth/require-role";
import { ADMIN_ROLES } from "@/lib/roles";

/** Accounts, programs, audit log: administrators only (never exam content). */
export default function AdminLayout({ children }: { children: React.ReactNode }) {
  return <RequireRole roles={ADMIN_ROLES}>{children}</RequireRole>;
}
