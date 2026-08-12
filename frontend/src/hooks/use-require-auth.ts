"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { isAuthenticated } from "@/lib/auth";

/**
 * Client-side route guard. Token presence lives in localStorage, which is
 * only readable after mount, so the first render always reports "checking"
 * (matching SSR output) and resolves on the client a tick later — this
 * avoids a hydration mismatch at the cost of one render before redirecting
 * unauthenticated visitors.
 */
export function useRequireAuth() {
  const router = useRouter();
  const [status, setStatus] = useState<"checking" | "authenticated">("checking");

  useEffect(() => {
    if (isAuthenticated()) {
      setStatus("authenticated");
    } else {
      router.replace("/login");
    }
  }, [router]);

  return status;
}
