"use client";

import { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { useParams } from "next/navigation";
import { ArrowLeft, CheckCircle2, Download, Hand, Loader2, ShieldCheck, Undo2 } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { ErrorBanner } from "@/components/ui/error-banner";
import { Modal } from "@/components/ui/modal";
import { claimPrintJob, downloadTestPaper, getPrintJob, markPrinted, releasePrintJob } from "@/lib/api/print-queue";
import { ApiError } from "@/lib/api-client";
import { formatDateTime } from "@/lib/format";
import { PRINT_STATUS_LABEL } from "@/lib/review";
import { downloadBlob } from "@/lib/utils";
import type { PrintDetail } from "@/types/print";

function Row({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <div className="space-y-0.5">
      <dt className="text-xs uppercase tracking-wide text-muted-foreground">{label}</dt>
      <dd className="text-sm text-foreground">{children}</dd>
    </div>
  );
}

export default function PrintJobPage() {
  const { printId } = useParams<{ printId: string }>();
  const [d, setD] = useState<PrintDetail | null>(null);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const [confirmOpen, setConfirmOpen] = useState(false);
  const [notes, setNotes] = useState("");

  const load = useCallback(() => {
    setLoadError(null);
    getPrintJob(printId)
      .then(setD)
      .catch((err) => setLoadError(err instanceof ApiError ? err.message : "Couldn't load this print job."));
  }, [printId]);
  useEffect(load, [load]);

  async function run(kind: string, fn: () => Promise<PrintDetail>) {
    setError(null);
    setBusy(kind);
    try {
      setD(await fn());
      setConfirmOpen(false);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "That action failed.");
      setConfirmOpen(false);
      load();
    } finally {
      setBusy(null);
    }
  }

  async function download(format: "pdf" | "docx") {
    setError(null);
    setBusy(`dl-${format}`);
    try {
      const { blob, filename } = await downloadTestPaper(printId, format);
      downloadBlob(blob, filename || `test-paper.${format}`);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Download failed.");
    } finally {
      setBusy(null);
    }
  }

  const back = (
    <Link href="/print-queue" className="inline-flex items-center gap-1.5 text-xs text-muted-foreground hover:text-foreground">
      <ArrowLeft className="h-3.5 w-3.5" aria-hidden="true" />
      Back to print queue
    </Link>
  );

  if (loadError) return <div className="space-y-4">{back}<ErrorBanner message={loadError} onRetry={load} /></div>;
  if (!d) {
    return (
      <div className="flex justify-center py-20">
        <Loader2 className="h-5 w-5 animate-spin text-muted-foreground" aria-hidden="true" />
      </div>
    );
  }
  const j = d.item;
  const heldByOther = j.status === "on_process" && !d.can_mark_printed && j.claimed_by;

  return (
    <div className="animate-fade-in-up space-y-6">
      {back}
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div className="space-y-1">
          <div className="flex flex-wrap items-center gap-2">
            <h1 className="font-display text-2xl font-semibold tracking-tight text-foreground">
              {j.course_code || "Untitled"}
              {j.course_title ? ` — ${j.course_title}` : ""}
            </h1>
            <Badge tone={j.status === "printed" ? "success" : j.status === "on_process" ? "primary" : "neutral"}>
              {PRINT_STATUS_LABEL[j.status]}
            </Badge>
          </div>
          <p className="text-sm text-muted-foreground">
            {j.exam_term} · v{j.version_no} · {j.faculty.full_name} ({j.program_code})
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          {d.can_claim && (
            <Button loading={busy === "claim"} onClick={() => void run("claim", () => claimPrintJob(printId))}>
              <Hand className="h-4 w-4" aria-hidden="true" />
              Claim &amp; start printing
            </Button>
          )}
          {d.can_release && (
            <Button variant="secondary" loading={busy === "release"} onClick={() => void run("release", () => releasePrintJob(printId))}>
              <Undo2 className="h-4 w-4" aria-hidden="true" />
              Release
            </Button>
          )}
          {d.can_mark_printed && (
            <Button onClick={() => { setNotes(""); setConfirmOpen(true); }}>
              <CheckCircle2 className="h-4 w-4" aria-hidden="true" />
              Mark printed
            </Button>
          )}
        </div>
      </div>

      {heldByOther && (
        <p className="rounded-lg border border-border bg-surface p-3 text-sm text-muted-foreground">
          Being printed by <span className="font-medium text-foreground">{j.claimed_by!.full_name}</span>
          {j.claimed_at ? ` since ${formatDateTime(j.claimed_at)}` : ""}.
        </p>
      )}
      {error && <ErrorBanner message={error} />}

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-3">
        <Card className="space-y-4 lg:col-span-2">
          <dl className="grid grid-cols-2 gap-4 sm:grid-cols-3">
            <Row label="Copies to print">
              <span className="font-display text-3xl font-semibold tabular-nums">{j.copies}</span>
            </Row>
            <Row label="Approved">{formatDateTime(j.approved_at)}</Row>
            <Row label="Version">v{j.version_no}</Row>
            {j.status === "printed" && (
              <>
                <Row label="Printed">{formatDateTime(j.printed_at)}</Row>
                <Row label="Printed by">{j.printed_by?.full_name ?? "—"}</Row>
                <Row label="Notes">{j.notes || "—"}</Row>
              </>
            )}
          </dl>
        </Card>
        <Card className="space-y-3">
          <div className="flex items-center gap-2">
            <ShieldCheck className="h-4 w-4 text-primary" aria-hidden="true" />
            <p className="text-sm font-medium text-foreground">Test paper</p>
          </div>
          <p className="text-xs text-muted-foreground">
            Questions and choices only. Answer keys and rubrics are never included. Each download is recorded.
          </p>
          <div className="flex flex-wrap gap-2">
            <Button variant="secondary" className="h-9 px-3 text-xs" disabled={!d.can_download} loading={busy === "dl-pdf"} onClick={() => void download("pdf")}>
              <Download className="h-3.5 w-3.5" aria-hidden="true" /> PDF
            </Button>
            <Button variant="secondary" className="h-9 px-3 text-xs" disabled={!d.can_download} loading={busy === "dl-docx"} onClick={() => void download("docx")}>
              <Download className="h-3.5 w-3.5" aria-hidden="true" /> DOCX
            </Button>
          </div>
          {!d.can_download && j.status !== "printed" && (
            <p className="text-xs text-muted-foreground">Claim the job to download it.</p>
          )}
        </Card>
      </div>

      <Modal open={confirmOpen} title={`Mark ${j.copies} copies as printed?`} onClose={() => setConfirmOpen(false)}>
        <div className="space-y-4">
          <p className="text-sm text-muted-foreground">The faculty member is notified and the job moves to Done.</p>
          <div className="space-y-1.5">
            <label htmlFor="print-notes" className="text-sm font-medium text-foreground">
              Notes <span className="font-normal text-muted-foreground">(optional)</span>
            </label>
            <textarea
              id="print-notes"
              rows={2}
              maxLength={2000}
              value={notes}
              onChange={(e) => setNotes(e.target.value)}
              className="w-full rounded-lg border border-border bg-surface px-3.5 py-2.5 text-sm text-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
            />
          </div>
          <div className="flex justify-end gap-3">
            <Button variant="secondary" onClick={() => setConfirmOpen(false)} disabled={busy === "printed"}>
              Cancel
            </Button>
            <Button loading={busy === "printed"} onClick={() => void run("printed", () => markPrinted(printId, notes.trim()))}>
              Mark printed
            </Button>
          </div>
        </div>
      </Modal>
    </div>
  );
}
