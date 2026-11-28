"use client";

import { ClipboardCheck } from "lucide-react";
import { Card } from "@/components/ui/card";
import { useCurrentUser } from "@/lib/session";
import { ROLE_LABEL } from "@/lib/roles";

/** Placeholder until the review workflow lands (Phase B+). */
export default function ReviewsPage() {
  const user = useCurrentUser();
  return (
    <div className="animate-fade-in-up space-y-6">
      <div className="space-y-1">
        <h1 className="font-display text-2xl font-semibold tracking-tight text-foreground">Reviews</h1>
        <p className="text-sm text-muted-foreground">
          Signed in as {user.full_name} · {ROLE_LABEL[user.role]}
          {user.program ? ` · ${user.program.code}` : ""}
        </p>
      </div>
      <Card className="flex flex-col items-center gap-3 py-12 text-center">
        <ClipboardCheck className="h-8 w-8 text-muted-foreground" aria-hidden="true" />
        <div className="space-y-1">
          <p className="text-sm font-medium text-foreground">Nothing to review yet</p>
          <p className="max-w-sm text-sm text-muted-foreground">
            Exam submissions routed to your role will appear here once the approval workflow is switched on.
          </p>
        </div>
      </Card>
    </div>
  );
}
