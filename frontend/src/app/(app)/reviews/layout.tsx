"use client";

import { RequireRole } from "@/components/auth/require-role";
import { ACTIVE_REVIEWER_ROLES } from "@/lib/roles";

export default function ReviewsLayout({ children }: { children: React.ReactNode }) {
  return <RequireRole roles={ACTIVE_REVIEWER_ROLES}>{children}</RequireRole>;
}
