"use client";

import { useCallback, useEffect, useState } from "react";
import { Hand, Undo2 } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { ErrorBanner } from "@/components/ui/error-banner";
import { Modal } from "@/components/ui/modal";
import { adminReleaseClaim, listReviewClaims } from "@/lib/api/reviews";
import { ApiError } from "@/lib/api-client";
import { formatDateTime } from "@/lib/format";
import { STAGE_LABEL } from "@/lib/review";
import type { AdminClaim } from "@/types/review";

/** Held review claims, with an audited release (e.g. reviewer away or deactivated). No exam content. */
export default function AdminClaimsPage() {
  const [claims, setClaims] = useState<AdminClaim[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [releasing, setReleasing] = useState<AdminClaim | null>(null);
  const [reason, setReason] = useState("");
  const [working, setWorking] = useState(false);

  const load = useCallback(() => {
    setError(null);
    listReviewClaims()
      .then(setClaims)
      .catch((err) => setError(err instanceof ApiError ? err.message : "Couldn't load claims."));
  }, []);
  useEffect(load, [load]);

  async function release() {
    if (!releasing) return;
    setWorking(true);
    setError(null);
    try {
      setClaims(await adminReleaseClaim(releasing, reason.trim()));
      setReleasing(null);
      setReason("");
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Couldn't release that claim.");
      setReleasing(null);
      load();
    } finally {
      setWorking(false);
    }
  }

  return (
    <div className="animate-fade-in-up space-y-6">
      <div className="space-y-1">
        <h1 className="font-display text-2xl font-semibold tracking-tight text-foreground">Review claims</h1>
        <p className="text-sm text-muted-foreground">
          Review items and print jobs someone has claimed and not finished. Releasing puts the item back in that stage&apos;s Waiting queue;
          it&apos;s recorded in the audit log and the submission&apos;s history.
        </p>
      </div>

      {error && <ErrorBanner message={error} onRetry={load} />}

      {claims === null && !error ? (
        <p className="text-sm text-muted-foreground">Loading…</p>
      ) : claims && claims.length === 0 ? (
        <Card className="flex flex-col items-center gap-2 py-10 text-center">
          <Hand className="h-8 w-8 text-muted-foreground" aria-hidden="true" />
          <p className="text-sm text-muted-foreground">No claims are being held.</p>
        </Card>
      ) : claims ? (
        <div className="overflow-x-auto rounded-xl border border-border">
          <table className="w-full min-w-[640px] text-sm">
            <thead className="bg-surface text-left text-xs uppercase tracking-wide text-muted-foreground">
              <tr>
                <th className="px-4 py-3 font-semibold">Submission</th>
                <th className="px-4 py-3 font-semibold">Stage</th>
                <th className="px-4 py-3 font-semibold">Claimed by</th>
                <th className="px-4 py-3 font-semibold">Since</th>
                <th className="px-4 py-3 text-right font-semibold">Action</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-border bg-elevated">
              {claims.map((c) => (
                <tr key={`${c.kind}-${c.id}`}>
                  <td className="px-4 py-3 text-foreground">
                    #{c.submission_id} · v{c.version_no}
                    <p className="text-xs text-muted-foreground">{c.program_code}</p>
                  </td>
                  <td className="px-4 py-3 text-foreground">{c.kind === "print" ? "Printing (Custodian)" : STAGE_LABEL[c.stage]}</td>
                  <td className="px-4 py-3 text-foreground">{c.claimed_by.full_name}</td>
                  <td className="px-4 py-3 text-xs text-muted-foreground">{formatDateTime(c.claimed_at)}</td>
                  <td className="px-4 py-3 text-right">
                    <Button variant="secondary" className="h-8 px-3 text-xs" onClick={() => setReleasing(c)}>
                      <Undo2 className="h-3.5 w-3.5" aria-hidden="true" />
                      Release
                    </Button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : null}

      <Modal open={releasing !== null} title="Release this claim?" onClose={() => setReleasing(null)}>
        <div className="space-y-4">
          <p className="text-sm text-muted-foreground">
            {releasing?.claimed_by.full_name} will no longer hold it; any {releasing ? STAGE_LABEL[releasing.stage] : ""} reviewer can claim it.
          </p>
          <div className="space-y-1.5">
            <label htmlFor="release-reason" className="text-sm font-medium text-foreground">
              Reason <span className="font-normal text-muted-foreground">(optional, shown in the history)</span>
            </label>
            <textarea
              id="release-reason"
              rows={2}
              maxLength={1000}
              value={reason}
              onChange={(e) => setReason(e.target.value)}
              className="w-full rounded-lg border border-border bg-surface px-3.5 py-2.5 text-sm text-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
            />
          </div>
          <div className="flex justify-end gap-3">
            <Button variant="secondary" onClick={() => setReleasing(null)} disabled={working}>
              Cancel
            </Button>
            <Button loading={working} onClick={() => void release()}>
              Release claim
            </Button>
          </div>
        </div>
      </Modal>
    </div>
  );
}
