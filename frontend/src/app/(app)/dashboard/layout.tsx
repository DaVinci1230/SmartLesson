"use client";

import { RequireRole } from "@/components/auth/require-role";
import { AUTHOR_ROLES } from "@/lib/roles";

/** Assessment authoring: faculty and program heads only. */
export default function AuthorLayout({ children }: { children: React.ReactNode }) {
  return <RequireRole roles={AUTHOR_ROLES}>{children}</RequireRole>;
}
