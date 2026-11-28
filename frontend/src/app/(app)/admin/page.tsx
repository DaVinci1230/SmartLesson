"use client";

import { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { AlertTriangle, ArrowRight } from "lucide-react";
import { AuditTable } from "@/components/admin/audit-table";
import { Card, CardDescription, CardTitle } from "@/components/ui/card";
import { ErrorBanner } from "@/components/ui/error-banner";
import { getAdminSummary, listAuditLog } from "@/lib/api/admin";
import { ApiError } from "@/lib/api-client";
import { ROLES, ROLE_LABEL } from "@/lib/roles";
import { useCurrentUser } from "@/lib/session";
import type { AdminSummary, AuditLogEntry } from "@/types/admin";

function Stat({ label, value, href }: { label: string; value: number; href?: string }) {
  const body = (
    <Card className="space-y-1 p-5">
      <p className="text-xs font-medium uppercase tracking-wide text-muted-foreground">{label}</p>
      <p className="font-display text-2xl font-semibold tabular-nums text-foreground">{value}</p>
    </Card>
  );
  return href ? (
    <Link href={href} className="rounded-xl transition-opacity hover:opacity-90">
      {body}
    </Link>
  ) : (
    body
  );
}

export default function AdminOverviewPage() {
  const me = useCurrentUser();
  const [summary, setSummary] = useState<AdminSummary | null>(null);
  const [recent, setRecent] = useState<AuditLogEntry[] | null>(null);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(() => {
    setError(null);
    Promise.all([getAdminSummary(), listAuditLog({ page_size: 8 })])
      .then(([s, a]) => {
        setSummary(s);
        setRecent(a.items);
      })
      .catch((err) => setError(err instanceof ApiError ? err.message : "Couldn't load the overview."));
  }, []);

  useEffect(load, [load]);

  return (
    <div className="animate-fade-in-up space-y-8">
      <div className="space-y-1">
        <h1 className="font-display text-2xl font-semibold tracking-tight text-foreground">
          Administration
        </h1>
        <p className="text-sm text-muted-foreground">
          Signed in as {me.full_name}. You manage accounts, programs and settings. Exam content isn&apos;t visible
          to administrators.
        </p>
      </div>

      {error && <ErrorBanner message={error} onRetry={load} />}

      {summary && (
        <>
          {summary.programs_without_head.length > 0 && (
            <div className="flex items-start gap-3 rounded-lg border border-primary/30 bg-primary-muted p-3.5 text-sm">
              <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-primary" aria-hidden="true" />
              <p className="text-foreground/90">
                No active program head for: <span className="font-medium">{summary.programs_without_head.join(", ")}</span>.
                Submissions from those programs will have no one to review them at the first stage.
              </p>
            </div>
          )}

          <section className="space-y-3">
            <h2 className="font-display text-lg font-semibold text-foreground">Accounts</h2>
            <div className="grid grid-cols-2 gap-4 sm:grid-cols-4">
              <Stat label="Active users" value={summary.active_users} href="/admin/users" />
              <Stat label="Inactive users" value={summary.inactive_users} href="/admin/users" />
              <Stat label="Locked out" value={summary.locked_users} href="/admin/users" />
              <Stat label="Temp password" value={summary.pending_password_change} href="/admin/users" />
            </div>
          </section>

          <section className="space-y-3">
            <h2 className="font-display text-lg font-semibold text-foreground">Workflow</h2>
            <div className="grid grid-cols-2 gap-4 sm:grid-cols-4">
              <Stat label="Waiting > 3 days" value={summary.waiting_over_3_days} />
              <Stat label="Open claims" value={summary.open_claims} href="/admin/claims" />
              <Stat label="Programs without head" value={summary.programs_without_head.length} href="/admin/programs" />
              <Stat label="Active programs" value={summary.programs_active} href="/admin/programs" />
            </div>
          </section>

          <section className="grid grid-cols-1 gap-6 lg:grid-cols-2">
            <Card className="space-y-4">
              <div className="space-y-1">
                <CardTitle>Active users by role</CardTitle>
                <CardDescription>Faculty and program heads belong to a program; the other roles are global.</CardDescription>
              </div>
              <ul className="divide-y divide-border text-sm">
                {ROLES.map((r) => (
                  <li key={r} className="flex justify-between py-2">
                    <span className="text-muted-foreground">{ROLE_LABEL[r]}</span>
                    <span className="font-medium tabular-nums text-foreground">{summary.users_by_role[r] ?? 0}</span>
                  </li>
                ))}
              </ul>
            </Card>
            <Card className="space-y-4">
              <div className="space-y-1">
                <CardTitle>Programs</CardTitle>
                <CardDescription>Each program can have one active program head.</CardDescription>
              </div>
              <div className="grid grid-cols-2 gap-4">
                <div>
                  <p className="text-xs uppercase tracking-wide text-muted-foreground">Active</p>
                  <p className="font-display text-2xl font-semibold tabular-nums text-foreground">{summary.programs_active}</p>
                </div>
                <div>
                  <p className="text-xs uppercase tracking-wide text-muted-foreground">Inactive</p>
                  <p className="font-display text-2xl font-semibold tabular-nums text-foreground">{summary.programs_inactive}</p>
                </div>
              </div>
              <Link href="/admin/programs" className="inline-flex items-center gap-1 text-sm font-medium text-primary hover:underline">
                Manage programs <ArrowRight className="h-3.5 w-3.5" />
              </Link>
            </Card>
          </section>
        </>
      )}

      {recent && (
        <section className="space-y-3">
          <div className="flex items-center justify-between">
            <h2 className="font-display text-lg font-semibold text-foreground">Recent activity</h2>
            <Link href="/admin/audit-log" className="inline-flex items-center gap-1 text-sm font-medium text-primary hover:underline">
              Full audit log <ArrowRight className="h-3.5 w-3.5" />
            </Link>
          </div>
          {recent.length ? <AuditTable items={recent} /> : <p className="text-sm text-muted-foreground">No activity yet.</p>}
        </section>
      )}
    </div>
  );
}
