"use client";

import { useEffect } from "react";
import { useRouter } from "next/navigation";
import { Loader2 } from "lucide-react";
import { isAuthenticated } from "@/lib/auth";
import { me } from "@/lib/api/auth";
import { homeForRole } from "@/lib/roles";

export default function RootPage() {
  const router = useRouter();

  useEffect(() => {
    if (!isAuthenticated()) {
      router.replace("/login");
      return;
    }
    // Route by the server's view of the role, not by anything cached client-side.
    me()
      .then((u) => router.replace(u.must_change_password ? "/change-password" : homeForRole(u.role)))
      .catch(() => router.replace("/login")); // 401 also clears the token in api-client
  }, [router]);

  return (
    <div className="flex min-h-screen items-center justify-center">
      <Loader2 className="h-5 w-5 animate-spin text-muted-foreground" aria-hidden="true" />
    </div>
  );
}
