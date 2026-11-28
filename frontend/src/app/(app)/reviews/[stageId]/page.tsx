"use client";

import { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { useParams } from "next/navigation";
import { ArrowLeft, Check, Download, Hand, Loader2, Undo2, X } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardTitle } from "@/components/ui/card";
import { ErrorBanner } from "@/components/ui/error-banner";
import { Modal } from "@/components/ui/modal";
import { RequireRole } from "@/components/auth/require-role";
import { SnapshotView } from "@/components/review/snapshot-view";
import { ReviewTimeline } from "@/components/submission/review-tracker";
import {
  approveReview,
  claimReview,
  denyReview,
  exportReviewTos,
  exportReviewTqs,
  getReview,
  releaseReview,
} from "@/lib/api/reviews";
import { ApiError } from "@/lib/api-client";
import { formatDateTime } from "@/lib/format";
import { STAGE_LABEL, STAGE_STATUS_LABEL } from "@/lib/review";
import { ACTIVE_REVIEWER_ROLES, ROLE_LABEL } from "@/lib/roles";
import { downloadBlob } from "@/lib/utils";
import type { Role } from "@/types/auth";
import type { ReviewDetail } from "@/types/review";

const DENY_MIN = 10; // mirrors models/submission.DENY_COMMENT_MIN_LENGTH

const textareaClass =
  "w-full rounded-lg border border-border bg-surface px-3.5 py-2.5 text-sm text-foreground hover:border-border-strong focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring";

function ReviewScreen({ stageId }: { stageId: string }) {
  const [d, setD] = useState<ReviewDetail | null>(null);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const [dialog, setDialog] = useState<"approve" | "deny" | null>(null);
  const [comment, setComment] = useState("");

  const load = useCallback(() => {
    setLoadError(null);
    getReview(stageId)
      .then(setD)
      .catch((err) => setLoadError(err instanceof ApiError ? err.message : "Couldn't load this review."));
  }, [stageId]);

  useEffect(load, [load]);

  async function run(kind: string, fn: () => Promise<ReviewDetail>) {
    setError(null);
    setBusy(kind);
    try {
      setD(await fn());
      setDialog(null);
      setComment("");
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "That action failed.");
      if (!(err instanceof ApiError && err.status === 422)) {
        setDialog(null);
        load();
      }
    } finally {
      setBusy(null);
    }
  }

  async function download(kind: "tos" | "pdf" | "docx") {
    setError(null);
    setBusy(`dl-${kind}`);
    try {
      const { blob, filename } = kind === "tos" ? await exportReviewTos(stageId) : await exportReviewTqs(stageId, kind);
      downloadBlob(blob, filename || `export.${kind === "tos" ? "xlsx" : kind}`);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Download failed.");
    } finally {
      setBusy(null);
    }
  }

  if (loadError) {
    return (
      <div className="space-y-4">
        <BackLink />
        <ErrorBanner message={loadError} onRetry={load} />
      </div>
    );
  }
  if (!d) {
    return (
      <div className="flex justify-center py-20">
        <Loader2 className="h-5 w-5 animate-spin text-muted-foreground" aria-hidden="true" />
      </div>
    );
  }

  const { item } = d;
  const isAcademic = item.stage === "academic_office";
  const claimedByOther = item.stage_status === "on_process" && !d.can_act && item.claimed_by;
  const earlierComments = d.version_stages.filter((s) => s.stage !== item.stage && (s.comment || s.status !== "pending"));

  return (
    <div className="animate-fade-in-up space-y-6">
      <BackLink />

      <div className="flex flex-wrap items-start justify-between gap-4">
        <div className="space-y-1">
          <div className="flex flex-wrap items-center gap-2">
            <h1 className="font-display text-2xl font-semibold tracking-tight text-foreground">
              {item.course_code || "Untitled"}
              {item.course_title ? ` — ${item.course_title}` : ""}
            </h1>
            <Badge tone={item.stage_status === "on_process" ? "primary" : item.stage_status === "approved" ? "success" : item.stage_status === "denied" ? "danger" : "neutral"}>
              {STAGE_LABEL[item.stage]}: {STAGE_STATUS_LABEL[item.stage_status]}
            </Badge>
          </div>
          <p className="text-sm text-muted-foreground">
            {item.exam_term} · v{item.version_no} · by {item.faculty.full_name} ({item.program_code}) · submitted{" "}
            {formatDateTime(item.submitted_at)}
          </p>
        </div>

        <div className="flex flex-wrap gap-2">
          {d.can_claim && (
            <Button loading={busy === "claim"} onClick={() => void run("claim", () => claimReview(stageId))}>
              <Hand className="h-4 w-4" aria-hidden="true" />
              Claim for review
            </Button>
          )}
          {d.can_release && (
            <Button variant="secondary" loading={busy === "release"} onClick={() => void run("release", () => releaseReview(stageId))}>
              <Undo2 className="h-4 w-4" aria-hidden="true" />
              Release
            </Button>
          )}
          {d.can_act && (
            <>
              <Button variant="secondary" className="text-danger" onClick={() => { setComment(""); setDialog("deny"); }}>
                <X className="h-4 w-4" aria-hidden="true" />
                Deny
              </Button>
              <Button onClick={() => { setComment(""); setDialog("approve"); }}>
                <Check className="h-4 w-4" aria-hidden="true" />
                {isAcademic ? "Confirm & Forward" : "Approve"}
              </Button>
            </>
          )}
        </div>
      </div>

      {claimedByOther && (
        <p className="rounded-lg border border-border bg-surface p-3 text-sm text-muted-foreground">
          Claimed by <span className="font-medium text-foreground">{item.claimed_by!.full_name}</span>
          {item.claimed_at ? ` since ${formatDateTime(item.claimed_at)}` : ""}. Only they can act on it.
        </p>
      )}
      {d.can_claim && (
        <p className="text-sm text-muted-foreground">You can read everything now; claim it to approve or deny.</p>
      )}
      {error && <ErrorBanner message={error} />}

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-3">
        <Card className="space-y-3 lg:col-span-2">
          <CardTitle>Submission</CardTitle>
          <dl className="grid grid-cols-2 gap-4 text-sm sm:grid-cols-3">
            <div>
              <dt className="text-xs uppercase tracking-wide text-muted-foreground">Copies requested</dt>
              <dd className="font-display text-xl font-semibold tabular-nums text-foreground">{item.copies_requested}</dd>
            </div>
            <div>
              <dt className="text-xs uppercase tracking-wide text-muted-foreground">Version</dt>
              <dd className="text-foreground">v{item.version_no}</dd>
            </div>
            <div>
              <dt className="text-xs uppercase tracking-wide text-muted-foreground">Content hash</dt>
              <dd className="truncate font-mono text-xs text-muted-foreground" title={d.content_hash}>
                {d.content_hash.slice(0, 16)}…
              </dd>
            </div>
          </dl>
          <div>
            <p className="text-xs uppercase tracking-wide text-muted-foreground">Note from faculty</p>
            <p className="mt-1 whitespace-pre-wrap text-sm text-foreground">
              {d.faculty_note || <span className="text-muted-foreground">No note.</span>}
            </p>
          </div>
          <div className="flex flex-wrap gap-2 border-t border-border pt-3">
            <Button variant="secondary" className="h-8 px-3 text-xs" loading={busy === "dl-tos"} onClick={() => void download("tos")}>
              <Download className="h-3.5 w-3.5" aria-hidden="true" /> TOS (.xlsx)
            </Button>
            <Button variant="secondary" className="h-8 px-3 text-xs" loading={busy === "dl-pdf"} onClick={() => void download("pdf")}>
              <Download className="h-3.5 w-3.5" aria-hidden="true" /> Questions (.pdf)
            </Button>
            <Button variant="secondary" className="h-8 px-3 text-xs" loading={busy === "dl-docx"} onClick={() => void download("docx")}>
              <Download className="h-3.5 w-3.5" aria-hidden="true" /> Questions (.docx)
            </Button>
          </div>
        </Card>

        <Card className="space-y-3">
          <CardTitle>Earlier stages</CardTitle>
          {earlierComments.length === 0 ? (
            <p className="text-sm text-muted-foreground">This is the first review stage for this version.</p>
          ) : (
            <ul className="space-y-3 text-sm">
              {earlierComments.map((s) => (
                <li key={s.stage} className="space-y-0.5">
                  <p className="font-medium text-foreground">
                    {STAGE_LABEL[s.stage]}: {STAGE_STATUS_LABEL[s.status]}
                  </p>
                  {s.acted_by && (
                    <p className="text-xs text-muted-foreground">
                      {s.acted_by.full_name} ({ROLE_LABEL[s.acted_by.role as Role] ?? s.acted_by.role}) · {formatDateTime(s.acted_at)}
                    </p>
                  )}
                  {s.comment && <p className="whitespace-pre-wrap rounded-md bg-surface px-2.5 py-1.5 text-xs text-foreground/90">{s.comment}</p>}
                </li>
              ))}
            </ul>
          )}
          <details className="border-t border-border pt-3">
            <summary className="cursor-pointer text-xs font-medium text-muted-foreground hover:text-foreground">
              Full history ({d.history.length} actions, all versions)
            </summary>
            <div className="mt-3">
              <ReviewTimeline entries={d.history} />
            </div>
          </details>
        </Card>
      </div>

      <SnapshotView snapshot={d.snapshot} />

      <Modal
        open={dialog === "approve"}
        title={isAcademic ? "Confirm & forward to print?" : `Approve at the ${STAGE_LABEL[item.stage]} stage?`}
        onClose={() => setDialog(null)}
      >
        <div className="space-y-4">
          <p className="text-sm text-muted-foreground">
            {isAcademic
              ? `You confirm ${item.copies_requested} copies as requested and forward the exam to the custodian for printing. If the number is wrong, deny instead so the faculty can correct it.`
              : item.stage === "program_head"
                ? "It moves on to the QA Officer."
                : "It moves on to the Academic Office."}
          </p>
          <div className="space-y-1.5">
            <label htmlFor="approve-comment" className="text-sm font-medium text-foreground">
              Comment <span className="font-normal text-muted-foreground">(optional)</span>
            </label>
            <textarea id="approve-comment" rows={3} maxLength={4000} value={comment} onChange={(e) => setComment(e.target.value)} className={textareaClass} />
          </div>
          <div className="flex justify-end gap-3">
            <Button variant="secondary" onClick={() => setDialog(null)} disabled={busy === "approve"}>
              Cancel
            </Button>
            <Button loading={busy === "approve"} onClick={() => void run("approve", () => approveReview(stageId, comment.trim()))}>
              {isAcademic ? `Confirm ${item.copies_requested} copies & forward` : "Approve"}
            </Button>
          </div>
        </div>
      </Modal>

      <Modal open={dialog === "deny"} title="Deny and return to the faculty?" onClose={() => setDialog(null)}>
        <div className="space-y-4">
          <p className="text-sm text-muted-foreground">
            The faculty sees your comment, editing unlocks for them, and their resubmission starts again from the first
            review stage.
          </p>
          <div className="space-y-1.5">
            <label htmlFor="deny-comment" className="text-sm font-medium text-foreground">
              What needs to change? <span className="font-normal text-muted-foreground">(required)</span>
            </label>
            <textarea id="deny-comment" rows={4} maxLength={4000} autoFocus value={comment} onChange={(e) => setComment(e.target.value)} className={textareaClass} />
            <p className={comment.trim().length < DENY_MIN ? "text-xs text-muted-foreground" : "text-xs text-success"}>
              At least {DENY_MIN} characters ({comment.trim().length}/{DENY_MIN}).
            </p>
          </div>
          {error && dialog === "deny" && <p className="text-sm text-danger">{error}</p>}
          <div className="flex justify-end gap-3">
            <Button variant="secondary" onClick={() => setDialog(null)} disabled={busy === "deny"}>
              Cancel
            </Button>
            <Button
              className="bg-danger hover:bg-danger/90"
              disabled={comment.trim().length < DENY_MIN}
              loading={busy === "deny"}
              onClick={() => void run("deny", () => denyReview(stageId, comment.trim()))}
            >
              Deny
            </Button>
          </div>
        </div>
      </Modal>
    </div>
  );
}

function BackLink() {
  return (
    <Link href="/reviews" className="inline-flex items-center gap-1.5 text-xs text-muted-foreground hover:text-foreground">
      <ArrowLeft className="h-3.5 w-3.5" aria-hidden="true" />
      Back to reviews
    </Link>
  );
}

export default function ReviewPage() {
  const { stageId } = useParams<{ stageId: string }>();
  return (
    <RequireRole roles={ACTIVE_REVIEWER_ROLES}>
      <ReviewScreen stageId={stageId} />
    </RequireRole>
  );
}
