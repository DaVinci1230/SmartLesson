"use client";

import { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { Printer } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Card } from "@/components/ui/card";
import { ErrorBanner } from "@/components/ui/error-banner";
import { StatTile } from "@/components/ui/stat";
import { getPrintCounts, listPrintJobs } from "@/lib/api/print-queue";
import { ApiError } from "@/lib/api-client";
import { formatDateTime } from "@/lib/format";
import { PRINT_STATUS_LABEL } from "@/lib/review";
import type { PrintCounts, PrintQueueItem, PrintTab } from "@/types/print";

const TABS: { id: PrintTab; label: string; empty: string }[] = [
  { id: "waiting", label: "Waiting", empty: "Nothing is waiting to be printed." },
  { id: "printing", label: "Printing", empty: "You aren't printing anything right now." },
  { id: "done", label: "Done", empty: "Nothing has been printed yet." },
];

/** Custodian home: the global print queue of approved exams. */
export default function PrintQueuePage() {
  const [tab, setTab] = useState<PrintTab>("waiting");
  const [items, setItems] = useState<PrintQueueItem[] | null>(null);
  const [counts, setCounts] = useState<PrintCounts | null>(null);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(() => {
    setError(null);
    setItems(null);
    listPrintJobs(tab)
      .then(setItems)
      .catch((err) => setError(err instanceof ApiError ? err.message : "Couldn't load the print queue."));
    getPrintCounts().then(setCounts).catch(() => undefined);
  }, [tab]);
  useEffect(load, [load]);

  return (
    <div className="animate-fade-in-up space-y-6">
      <div className="space-y-1">
        <h1 className="font-display text-2xl font-semibold tracking-tight text-foreground">Print queue</h1>
        <p className="text-sm text-muted-foreground">
          Exams approved by the Academic Office. Claim a job to download its test paper (questions only — never the
          answer key) and mark it printed.
        </p>
      </div>

      <div className="grid grid-cols-3 gap-4">
        <StatTile label="To print" value={counts?.waiting} tone="primary" onClick={() => setTab("waiting")} active={tab === "waiting"} />
        <StatTile label="Printing (mine)" value={counts?.printing} onClick={() => setTab("printing")} active={tab === "printing"} />
        <StatTile label="Printed" value={counts?.printed} tone="success" onClick={() => setTab("done")} active={tab === "done"} />
      </div>

      <div role="tablist" aria-label="Print queue" className="flex gap-1 border-b border-border">
        {TABS.map((t) => (
          <button
            key={t.id}
            role="tab"
            aria-selected={tab === t.id}
            onClick={() => setTab(t.id)}
            className={
              "-mb-px border-b-2 px-4 py-2.5 text-sm font-medium transition-colors " +
              (tab === t.id ? "border-primary text-foreground" : "border-transparent text-muted-foreground hover:text-foreground")
            }
          >
            {t.label}
          </button>
        ))}
      </div>

      {error && <ErrorBanner message={error} onRetry={load} />}

      {items === null && !error ? (
        <p className="text-sm text-muted-foreground">Loading…</p>
      ) : items && items.length === 0 ? (
        <Card className="flex flex-col items-center gap-2 py-12 text-center">
          <Printer className="h-8 w-8 text-muted-foreground" aria-hidden="true" />
          <p className="text-sm text-muted-foreground">{TABS.find((t) => t.id === tab)!.empty}</p>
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
                <th className="px-4 py-3 font-semibold">{tab === "done" ? "Printed" : "Approved"}</th>
                <th className="px-4 py-3 font-semibold">Status</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-border bg-elevated">
              {items.map((j) => (
                <tr key={j.print_request_id} className="transition-colors hover:bg-surface-hover">
                  <td className="px-4 py-3">
                    <Link href={`/print-queue/${j.print_request_id}`} className="font-medium text-foreground hover:text-primary-strong hover:underline">
                      {j.course_code || "Untitled"}
                      {j.course_title ? ` — ${j.course_title}` : ""}
                    </Link>
                    <p className="text-xs text-muted-foreground">{j.exam_term}</p>
                  </td>
                  <td className="px-4 py-3 text-foreground">
                    {j.faculty.full_name}
                    <p className="text-xs text-muted-foreground">{j.program_code}</p>
                  </td>
                  <td className="px-4 py-3 text-foreground">v{j.version_no}</td>
                  <td className="px-4 py-3 font-semibold tabular-nums text-foreground">{j.copies}</td>
                  <td className="px-4 py-3 text-xs text-muted-foreground">
                    {formatDateTime(tab === "done" ? j.printed_at : j.approved_at)}
                    {tab === "done" && j.printed_by && <p>by {j.printed_by.full_name}</p>}
                  </td>
                  <td className="px-4 py-3">
                    <Badge tone={j.status === "printed" ? "success" : j.status === "on_process" ? "primary" : "neutral"}>
                      {PRINT_STATUS_LABEL[j.status]}
                    </Badge>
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
