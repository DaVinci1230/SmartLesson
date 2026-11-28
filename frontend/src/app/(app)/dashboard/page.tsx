"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { BookOpen, ClipboardList, Plus, Presentation, Send, Trash2 } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Card, CardDescription, CardTitle } from "@/components/ui/card";
import { ErrorBanner } from "@/components/ui/error-banner";
import { ConfirmDialog } from "@/components/ui/confirm-dialog";
import { Badge } from "@/components/ui/badge";
import { StatTile } from "@/components/ui/stat";
import { SubmitDialog } from "@/components/submission/submit-dialog";
import { canSubmitFrom, reviewSummaryText, reviewTone } from "@/lib/review";
import { createAssessment, deleteAssessment, listAssessments } from "@/lib/api/assessments";
import { ApiError } from "@/lib/api-client";
import { cn } from "@/lib/utils";
import type { AssessmentResponse, AssessmentStatus } from "@/types/assessment";

const STATUS_LABEL: Record<AssessmentStatus, string> = {
  draft: "Draft",
  tos_generated: "TOS generated",
  tqs_generated: "Questions generated",
  exported: "Exported",
};

const STATUS_COLOR: Record<AssessmentStatus, string> = {
  draft: "bg-muted text-muted-foreground",
  tos_generated: "bg-primary-muted text-primary-strong",
  tqs_generated: "bg-primary-muted text-primary-strong",
  exported: "bg-success/10 text-success",
};

/** Which wizard step "Continue" should open, based on how far the assessment has gotten. */
function continueStep(status: AssessmentStatus): string {
  return status === "draft" ? "course-syllabus" : "questions";
}

function formatUpdatedAt(iso: string): string {
  try {
    return new Date(iso).toLocaleString(undefined, {
      dateStyle: "medium",
      timeStyle: "short",
    });
  } catch {
    return iso;
  }
}

export default function DashboardPage() {
  const router = useRouter();
  const [assessments, setAssessments] = useState<AssessmentResponse[] | null>(null);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [creating, setCreating] = useState(false);
  const [createError, setCreateError] = useState<string | null>(null);
  const [pendingDeleteId, setPendingDeleteId] = useState<number | null>(null);
  const [deleting, setDeleting] = useState(false);
  const [deleteError, setDeleteError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState<AssessmentResponse | null>(null);

  function loadAssessments() {
    setLoadError(null);
    listAssessments()
      .then(setAssessments)
      .catch((err) => {
        setLoadError(err instanceof ApiError ? err.message : "Couldn't load your assessments.");
      });
  }

  useEffect(() => {
    loadAssessments();
  }, []);

  async function handleNewAssessment() {
    setCreateError(null);
    setCreating(true);
    try {
      const assessment = await createAssessment();
      router.push(`/wizard/${assessment.id}/course-syllabus`);
    } catch (err) {
      setCreateError(err instanceof ApiError ? err.message : "Couldn't start a new assessment.");
    } finally {
      setCreating(false);
    }
  }

  async function confirmDelete() {
    if (pendingDeleteId === null) return;
    setDeleteError(null);
    setDeleting(true);
    try {
      await deleteAssessment(pendingDeleteId);
      setAssessments((prev) => prev?.filter((a) => a.id !== pendingDeleteId) ?? prev);
      setPendingDeleteId(null);
    } catch (err) {
      setDeleteError(err instanceof ApiError ? err.message : "Couldn't delete this assessment.");
    } finally {
      setDeleting(false);
    }
  }

  const pendingDelete = assessments?.find((a) => a.id === pendingDeleteId) ?? null;

  // Role dashboard: where each of my exams stands in the approval workflow.
  const tally = (pred: (a: AssessmentResponse) => boolean) => (assessments ? assessments.filter(pred).length : null);
  const counts = {
    drafts: tally((a) => !a.review || a.review.status === "withdrawn"),
    review: tally((a) => a.review?.status === "in_review"),
    returned: tally((a) => a.review?.status === "denied"),
    approved: tally((a) => a.review?.status === "approved"),
    printed: tally((a) => a.review?.status === "printed"),
  };

  return (
    <div className="animate-fade-in-up space-y-10">
      <div className="space-y-2">
        <h1 className="font-display text-2xl font-semibold tracking-tight text-foreground">
          You&apos;re in.
        </h1>
        <p className="max-w-md text-sm text-muted-foreground">Pick a module to get started.</p>
      </div>

      <section aria-label="My exams by status" className="grid grid-cols-2 gap-4 sm:grid-cols-5">
        <StatTile label="Drafts" value={counts.drafts} />
        <StatTile label="Under review" value={counts.review} tone="primary" />
        <StatTile label="Returned" value={counts.returned} tone="danger" />
        <StatTile label="Approved" value={counts.approved} tone="success" />
        <StatTile label="Printed" value={counts.printed} tone="success" />
      </section>

      <section className="space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-2">
            <ClipboardList className="h-5 w-5 text-primary-strong" aria-hidden="true" />
            <h2 className="font-display text-lg font-semibold text-foreground">Assessment Generator</h2>
          </div>
          <Button type="button" variant="primary" onClick={() => void handleNewAssessment()} loading={creating}>
            <Plus className="h-4 w-4" aria-hidden="true" />
            {creating ? "Starting…" : "New assessment"}
          </Button>
        </div>

        {createError && <ErrorBanner message={createError} />}
        {loadError && <ErrorBanner message={loadError} onRetry={loadAssessments} />}
        {deleteError && <ErrorBanner message={deleteError} />}

        {assessments === null && !loadError ? (
          <p className="text-sm text-muted-foreground">Loading your assessments…</p>
        ) : assessments && assessments.length === 0 ? (
          <Card className="flex flex-col items-center gap-2 py-10 text-center">
            <ClipboardList className="h-8 w-8 text-muted-foreground" aria-hidden="true" />
            <p className="text-sm text-muted-foreground">
              No assessments yet. Start one to turn a syllabus into a finished question set.
            </p>
          </Card>
        ) : assessments ? (
          <div className="overflow-hidden rounded-xl border border-border">
            <div className="divide-y divide-border">
              {assessments.map((a) => (
                <div
                  key={a.id}
                  className="flex flex-wrap items-center gap-4 bg-elevated px-5 py-4 sm:flex-nowrap"
                >
                  <div className="min-w-0 flex-1 space-y-1">
                    <p className="truncate text-sm font-medium text-foreground">
                      {a.course_code || a.course_title ? (
                        <>
                          {a.course_code}
                          {a.course_code && a.course_title ? " — " : ""}
                          {a.course_title}
                        </>
                      ) : (
                        <span className="text-muted-foreground">Untitled assessment</span>
                      )}
                    </p>
                    <div className="flex flex-wrap items-center gap-x-2 gap-y-1 text-xs text-muted-foreground">
                      <span>{a.exam_term}</span>
                      <span aria-hidden="true">·</span>
                      <span>Updated {formatUpdatedAt(a.updated_at)}</span>
                    </div>
                  </div>
                  {a.review ? (
                    <Badge tone={reviewTone(a.review.status)}>{reviewSummaryText(a.review)}</Badge>
                  ) : (
                    <span
                      className={cn(
                        "shrink-0 rounded-full px-2.5 py-1 text-xs font-semibold",
                        STATUS_COLOR[a.status]
                      )}
                    >
                      {STATUS_LABEL[a.status]}
                    </span>
                  )}
                  <div className="flex shrink-0 items-center gap-2">
                    <Button
                      type="button"
                      variant="secondary"
                      className="h-9 px-3 text-xs"
                      onClick={() =>
                        router.push(`/wizard/${a.id}/${a.review ? "questions" : continueStep(a.status)}`)
                      }
                    >
                      {a.review && !canSubmitFrom(a.review.status) ? "View" : "Continue"}
                    </Button>
                    {canSubmitFrom(a.review?.status) && (
                      <Button
                        type="button"
                        variant="secondary"
                        className="h-9 px-3 text-xs"
                        onClick={() => setSubmitting(a)}
                        title="Submit for review"
                      >
                        <Send className="h-3.5 w-3.5" aria-hidden="true" />
                        {a.review ? "Resubmit" : "Submit"}
                      </Button>
                    )}
                    {!a.review && (
                    <button
                      type="button"
                      onClick={() => setPendingDeleteId(a.id)}
                      aria-label="Delete assessment"
                      title="Delete assessment"
                      className="flex h-9 w-9 shrink-0 items-center justify-center rounded-lg text-muted-foreground transition-colors hover:bg-surface-hover hover:text-danger"
                    >
                      <Trash2 className="h-4 w-4" />
                    </button>
                    )}
                  </div>
                </div>
              ))}
            </div>
          </div>
        ) : null}
      </section>

      <section className="space-y-4">
        <h2 className="font-display text-lg font-semibold text-foreground">More modules</h2>
        <div className="grid grid-cols-1 gap-6 sm:grid-cols-2 lg:grid-cols-3">
          <Card aria-disabled="true" className="flex flex-col gap-4 opacity-60">
            <div className="flex items-start justify-between">
              <div className="flex h-10 w-10 items-center justify-center rounded-lg bg-muted text-muted-foreground">
                <BookOpen className="h-5 w-5" aria-hidden="true" />
              </div>
              <span className="rounded-full border border-border bg-surface-hover px-2 py-0.5 text-[10px] font-semibold uppercase tracking-wide text-muted-foreground">
                Coming Soon
              </span>
            </div>
            <div className="space-y-1.5">
              <CardTitle>Lesson Planner</CardTitle>
              <CardDescription>Generate structured lesson plans from your outcomes.</CardDescription>
            </div>
          </Card>

          <Card aria-disabled="true" className="flex flex-col gap-4 opacity-60">
            <div className="flex items-start justify-between">
              <div className="flex h-10 w-10 items-center justify-center rounded-lg bg-muted text-muted-foreground">
                <Presentation className="h-5 w-5" aria-hidden="true" />
              </div>
              <span className="rounded-full border border-border bg-surface-hover px-2 py-0.5 text-[10px] font-semibold uppercase tracking-wide text-muted-foreground">
                Coming Soon
              </span>
            </div>
            <div className="space-y-1.5">
              <CardTitle>Presentation Maker</CardTitle>
              <CardDescription>Turn a lesson plan into a ready-to-teach slide deck.</CardDescription>
            </div>
          </Card>
        </div>
      </section>

      {submitting && (
        <SubmitDialog
          open
          assessmentId={submitting.id}
          title={submitting.course_code || submitting.course_title || undefined}
          onClose={() => setSubmitting(null)}
          onSubmitted={() => {
            setSubmitting(null);
            loadAssessments();
          }}
        />
      )}

      <ConfirmDialog
        open={pendingDeleteId !== null}
        title="Delete this assessment?"
        message={
          pendingDelete
            ? `This permanently deletes "${pendingDelete.course_code || pendingDelete.course_title || "this assessment"}" and everything in it — outcomes, TOS, and generated questions. This can't be undone.`
            : "This permanently deletes the assessment and everything in it. This can't be undone."
        }
        confirming={deleting}
        onConfirm={() => void confirmDelete()}
        onCancel={() => setPendingDeleteId(null)}
      />
    </div>
  );
}
