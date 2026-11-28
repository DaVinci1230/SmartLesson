"use client";

import { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { ClipboardCheck, Printer } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Card } from "@/components/ui/card";
import { ErrorBanner } from "@/components/ui/error-banner";
import { getReviewCounts, listReviews } from "@/lib/api/reviews";
import { ApiError } from "@/lib/api-client";
import { formatDateTime } from "@/lib/format";
import { STAGE_LABEL, STAGE_STATUS_LABEL } from "@/lib/review";
import { ACTIVE_REVIEWER_ROLES, ROLE_LABEL } from "@/lib/roles";
import { useCurrentUser } from "@/lib/session";
import { cn } from "@/lib/utils";
import type { ReviewCounts, ReviewQueueItem, ReviewTab } from "@/types/review";

const TABS: { id: ReviewTab; label: string; empty: string }[] = [
  { id: "waiting", label: "Waiting", empty: "Nothing is waiting for review." },
  { id: "in_progress", label: "In progress", empty: "You haven't claimed anything." },
  { id: "done", label: "Done by me", empty: "You haven't reviewed anything yet." },
];

function ReviewQueue() {
  const user = useCurrentUser();
  const [tab, setTab] = useState<ReviewTab>("waiting");
  const [items, setItems] = useState<ReviewQueueItem[] | null>(null);
  const [counts, setCounts] = useState<ReviewCounts | null>(null);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(() => {
    setError(null);
    setItems(null);
    listReviews(tab)
      .then(setItems)
      .catch((err) => setError(err instanceof ApiError ? err.message : "Couldn't load the review queue."));
    getReviewCounts().then(setCounts).catch(() => undefined);
  }, [tab]);

  useEffect(load, [load]);

  const scope =
    user.role === "program_head" ? `${user.program?.code ?? "your program"} · Program Head stage` : `${ROLE_LABEL[user.role]} stage`;
  const empty = TABS.find((t) => t.id === tab)!.empty;

  return (
    <div className="animate-fade-in-up space-y-6">
      <div className="space-y-1">
        <h1 className="font-display text-2xl font-semibold tracking-tight text-foreground">Reviews</h1>
        <p className="text-sm text-muted-foreground">
          {scope}. Claim an item to review it; only the person who claimed it can approve or deny.
        </p>
      </div>

      <div role="tablist" aria-label="Review queues" className="flex gap-1 border-b border-border">
        {TABS.map((t) => {
          const n = t.id === "waiting" ? counts?.waiting : t.id === "in_progress" ? counts?.in_progress : undefined;
          return (
            <button
              key={t.id}
              role="tab"
              aria-selected={tab === t.id}
              onClick={() => setTab(t.id)}
              className={cn(
                "-mb-px flex items-center gap-2 border-b-2 px-4 py-2.5 text-sm font-medium transition-colors",
                tab === t.id ? "border-primary text-foreground" : "border-transparent text-muted-foreground hover:text-foreground"
              )}
            >
              {t.label}
              {n !== undefined && n > 0 && (
                <span className="rounded-full bg-primary-muted px-2 py-0.5 text-xs font-semibold text-primary">{n}</span>
              )}
            </button>
          );
        })}
      </div>

      {error && <ErrorBanner message={error} onRetry={load} />}

      {items === null && !error ? (
        <p className="text-sm text-muted-foreground">Loading…</p>
      ) : items && items.length === 0 ? (
        <Card className="flex flex-col items-center gap-2 py-12 text-center">
          <ClipboardCheck className="h-8 w-8 text-muted-foreground" aria-hidden="true" />
          <p className="text-sm text-muted-foreground">{empty}</p>
        </Card>
      ) : items ? (
        <div className="overflow-x-auto rounded-xl border border-border">
          <table className="w-full min-w-[760px] text-sm">
            <thead className="bg-surface text-left text-xs uppercase tracking-wide text-muted-foreground">
              <tr>
                <th className="px-4 py-3 font-semibold">Course</th>
                <th className="px-4 py-3 font-semibold">Faculty</th>
                <th className="px-4 py-3 font-semibold">Version</th>
                <th className="px-4 py-3 font-semibold">Copies</th>
                <th className="px-4 py-3 font-semibold">{tab === "done" ? "Decided" : "Submitted"}</th>
                <th className="px-4 py-3 font-semibold">Status</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-border bg-elevated">
              {items.map((i) => (
                <tr key={i.stage_id} className="transition-colors hover:bg-surface-hover">
                  <td className="px-4 py-3">
                    <Link href={`/reviews/${i.stage_id}`} className="font-medium text-foreground hover:text-primary hover:underline">
                      {i.course_code || "Untitled"}
                      {i.course_title ? ` — ${i.course_title}` : ""}
                    </Link>
                    <p className="text-xs text-muted-foreground">
                      {i.exam_term}
                      {tab === "done" ? ` · ${STAGE_LABEL[i.stage]} stage` : ""}
                    </p>
                  </td>
                  <td className="px-4 py-3 text-foreground">
                    {i.faculty.full_name}
                    <p className="text-xs text-muted-foreground">{i.program_code}</p>
                  </td>
                  <td className="px-4 py-3 text-foreground">v{i.version_no}</td>
                  <td className="px-4 py-3 tabular-nums text-foreground">{i.copies_requested}</td>
                  <td className="px-4 py-3 text-xs text-muted-foreground">
                    {formatDateTime(tab === "done" ? i.acted_at : i.submitted_at)}
                  </td>
                  <td className="px-4 py-3">
                    <Badge
                      tone={
                        i.stage_status === "approved" ? "success" : i.stage_status === "denied" ? "danger" : i.stage_status === "on_process" ? "primary" : "neutral"
                      }
                    >
                      {STAGE_STATUS_LABEL[i.stage_status]}
                    </Badge>
                    {tab === "in_progress" && i.claimed_at && (
                      <p className="mt-1 text-xs text-muted-foreground">since {formatDateTime(i.claimed_at)}</p>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : null}
    </div>
  );
}

export default function ReviewsPage() {
  const user = useCurrentUser();
  if (!ACTIVE_REVIEWER_ROLES.includes(user.role)) {
    // Custodian: the print queue arrives in Phase D.
    return (
      <div className="animate-fade-in-up space-y-6">
        <h1 className="font-display text-2xl font-semibold tracking-tight text-foreground">Print queue</h1>
        <Card className="flex flex-col items-center gap-3 py-12 text-center">
          <Printer className="h-8 w-8 text-muted-foreground" aria-hidden="true" />
          <p className="max-w-sm text-sm text-muted-foreground">
            Approved exams forwarded by the Academic Office will appear here once the print queue is switched on.
          </p>
        </Card>
      </div>
    );
  }
  return <ReviewQueue />;
}
