"use client";

import { RequireRole } from "@/components/auth/require-role";

/** Custodians only. */
export default function PrintQueueLayout({ children }: { children: React.ReactNode }) {
  return <RequireRole roles={["custodian"]}>{children}</RequireRole>;
}
