"use client";

import { useCallback, useEffect, useState } from "react";
import { ChevronLeft, ChevronRight, ScrollText } from "lucide-react";
import { AuditTable } from "@/components/admin/audit-table";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { ErrorBanner } from "@/components/ui/error-banner";
import { Select } from "@/components/ui/select";
import { listAuditLog } from "@/lib/api/admin";
import { ApiError } from "@/lib/api-client";
import type { AuditLogPage } from "@/types/admin";

const PAGE_SIZE = 50;

// A bare category ("auth") matches every "auth.*" action server-side.
const ACTION_FILTERS: { value: string; label: string }[] = [
  { value: "", label: "All actions" },
  { value: "auth", label: "All sign-in events" },
  { value: "auth.login", label: "Successful sign-ins" },
  { value: "auth.login_failed", label: "Failed sign-ins" },
  { value: "auth.locked", label: "Account lockouts" },
  { value: "auth.password_changed", label: "Password changes" },
  { value: "user", label: "All user changes" },
  { value: "user.created", label: "Users created" },
  { value: "user.updated", label: "Users edited" },
  { value: "user.password_reset", label: "Password resets" },
  { value: "user.deactivated", label: "Users deactivated" },
  { value: "program", label: "Program changes" },
  { value: "assessment", label: "Assessment ownership changes" },
  { value: "submission", label: "Submissions (submit / withdraw)" },
  { value: "review", label: "Review actions (claim / approve / deny)" },
  { value: "print", label: "Printing (claim / test paper download / printed)" },
  { value: "settings", label: "Settings (branding / logo)" },
];

export default function AdminAuditLogPage() {
  const [action, setAction] = useState("");
  const [page, setPage] = useState(1);
  const [data, setData] = useState<AuditLogPage | null>(null);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(() => {
    setError(null);
    listAuditLog({ page, page_size: PAGE_SIZE, action })
      .then(setData)
      .catch((err) => setError(err instanceof ApiError ? err.message : "Couldn't load the audit log."));
  }, [page, action]);

  useEffect(load, [load]);

  const pages = data ? Math.max(1, Math.ceil(data.total / PAGE_SIZE)) : 1;

  return (
    <div className="animate-fade-in-up space-y-6">
      <div className="space-y-1">
        <h1 className="font-display text-2xl font-semibold tracking-tight text-foreground">Audit Log</h1>
        <p className="text-sm text-muted-foreground">
          Every sign-in, account change and program change. Entries are permanent and can&apos;t be edited or deleted.
        </p>
      </div>

      <div className="flex flex-wrap items-center justify-between gap-3">
        <Select
          aria-label="Filter by action"
          className="max-w-xs"
          value={action}
          onChange={(e) => {
            setAction(e.target.value);
            setPage(1);
          }}
        >
          {ACTION_FILTERS.map((f) => (
            <option key={f.value} value={f.value}>
              {f.label}
            </option>
          ))}
        </Select>
        {data && (
          <div className="flex items-center gap-2 text-sm text-muted-foreground">
            <span>
              {data.total} entr{data.total === 1 ? "y" : "ies"} · page {page} of {pages}
            </span>
            <Button
              variant="secondary"
              className="h-9 w-9 px-0"
              aria-label="Previous page"
              disabled={page <= 1}
              onClick={() => setPage((p) => p - 1)}
            >
              <ChevronLeft className="h-4 w-4" />
            </Button>
            <Button
              variant="secondary"
              className="h-9 w-9 px-0"
              aria-label="Next page"
              disabled={page >= pages}
              onClick={() => setPage((p) => p + 1)}
            >
              <ChevronRight className="h-4 w-4" />
            </Button>
          </div>
        )}
      </div>

      {error && <ErrorBanner message={error} onRetry={load} />}

      {data === null && !error ? (
        <p className="text-sm text-muted-foreground">Loading…</p>
      ) : data && data.items.length === 0 ? (
        <Card className="flex flex-col items-center gap-2 py-10 text-center">
          <ScrollText className="h-8 w-8 text-muted-foreground" aria-hidden="true" />
          <p className="text-sm text-muted-foreground">No entries match this filter.</p>
        </Card>
      ) : data ? (
        <AuditTable items={data.items} />
      ) : null}
    </div>
  );
}
