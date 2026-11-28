"use client";

import { Check, CircleDashed, Clock, Loader2, SkipForward, X } from "lucide-react";
import { cn } from "@/lib/utils";
import { formatDateTime } from "@/lib/format";
import { ACTION_LABEL, PRINT_STATUS_LABEL, STAGE_LABEL, STAGE_STATUS_LABEL } from "@/lib/review";
import { ROLE_LABEL } from "@/lib/roles";
import type { Role } from "@/types/auth";
import type { StageName, SubmissionDetail, TimelineEntry, VersionInfo } from "@/types/submission";

type StepState = "done" | "current" | "denied" | "skipped" | "upcoming" | "withdrawn";

interface Step {
  key: string;
  label: string;
  state: StepState;
  caption: string;
  actor?: string;
  when?: string | null;
}

const PIPELINE: StageName[] = ["program_head", "qa_officer", "academic_office", "custodian"];

function buildSteps(detail: SubmissionDetail, version: VersionInfo): Step[] {
  const sub = detail.submission!;
  const actions = detail.timeline.filter((a) => a.version_no === version.version_no);
  const submittedAction = actions.find((a) => a.action === "submit" || a.action === "resubmit");
  const withdrawn = version.is_current && sub.status === "withdrawn";

  const steps: Step[] = [
    {
      key: "submitted",
      label: `Submitted (v${version.version_no})`,
      state: "done",
      caption: `${version.copies_requested} copies requested`,
      actor: version.submitted_by.full_name,
      when: submittedAction?.created_at ?? version.submitted_at,
    },
  ];

  for (const name of PIPELINE) {
    const skip = actions.find((a) => a.action === "skip" && a.stage === name);
    const row = version.stages.find((s) => s.stage === name);
    const label = name === "custodian" ? "Printing" : STAGE_LABEL[name];
    if (name === "custodian") {
      const pr = version.print_request;
      steps.push(
        pr
          ? {
              key: name,
              label,
              state: pr.status === "printed" ? "done" : "current",
              caption: `${PRINT_STATUS_LABEL[pr.status]} · ${pr.copies} copies`,
              actor: pr.printed_by?.full_name,
              when: pr.printed_at,
            }
          : { key: name, label, state: "upcoming", caption: "Not started" }
      );
      continue;
    }
    if (skip) {
      steps.push({ key: name, label, state: "skipped", caption: "Skipped", when: skip.created_at, actor: skip.comment ?? undefined });
    } else if (row) {
      const state: StepState =
        row.status === "approved"
          ? "done"
          : row.status === "denied"
            ? "denied"
            : row.status === "cancelled" || withdrawn
              ? "withdrawn"
              : "current";
      steps.push({
        key: name,
        label,
        state,
        caption: row.status === "cancelled" ? "Cancelled (withdrawn)" : STAGE_STATUS_LABEL[row.status],
        actor: (row.acted_by ?? row.claimed_by)
          ? `${(row.acted_by ?? row.claimed_by)!.full_name}${row.copies_confirmed ? ` · ${row.copies_confirmed} copies confirmed` : ""}`
          : undefined,
        when: row.acted_at,
      });
    } else {
      steps.push({ key: name, label, state: "upcoming", caption: "Not started" });
    }
  }
  return steps;
}

const ICON: Record<StepState, React.ReactNode> = {
  done: <Check className="h-3.5 w-3.5" />,
  current: <Clock className="h-3.5 w-3.5" />,
  denied: <X className="h-3.5 w-3.5" />,
  skipped: <SkipForward className="h-3.5 w-3.5" />,
  upcoming: <CircleDashed className="h-3.5 w-3.5" />,
  withdrawn: <X className="h-3.5 w-3.5" />,
};

const DOT: Record<StepState, string> = {
  done: "border-success bg-success text-success-foreground",
  current: "border-primary bg-primary-muted text-primary-strong",
  denied: "border-danger bg-danger text-danger-foreground",
  skipped: "border-border-strong bg-surface text-muted-foreground",
  upcoming: "border-border bg-surface text-muted-foreground",
  withdrawn: "border-border-strong bg-muted text-muted-foreground",
};

/** Horizontal stage stepper for one version, plus that version's action log. */
export function ReviewTracker({ detail, version }: { detail: SubmissionDetail; version: VersionInfo }) {
  const steps = buildSteps(detail, version);
  return (
    <ol className="grid grid-cols-1 gap-4 sm:grid-cols-5 sm:gap-2" aria-label={`Review progress, version ${version.version_no}`}>
      {steps.map((s, i) => (
        <li key={s.key} className="relative flex gap-3 sm:flex-col sm:gap-2">
          {i < steps.length - 1 && (
            <div
              aria-hidden="true"
              className={cn(
                "absolute hidden h-px sm:block sm:left-8 sm:right-0 sm:top-3.5",
                s.state === "done" || s.state === "skipped" ? "bg-success/60" : "bg-border"
              )}
            />
          )}
          <span className={cn("relative z-10 flex h-7 w-7 shrink-0 items-center justify-center rounded-full border", DOT[s.state])}>
            {ICON[s.state]}
          </span>
          <div className="min-w-0 space-y-0.5 pr-2">
            <p className="text-sm font-medium text-foreground">{s.label}</p>
            <p
              className={cn(
                "text-xs",
                s.state === "current" ? "font-semibold text-primary-strong" : s.state === "denied" ? "text-danger" : "text-muted-foreground"
              )}
            >
              {s.caption}
            </p>
            {s.actor && <p className="truncate text-xs text-muted-foreground" title={s.actor}>{s.actor}</p>}
            {s.when && <p className="text-[11px] text-muted-foreground">{formatDateTime(s.when)}</p>}
          </div>
        </li>
      ))}
    </ol>
  );
}

function roleLabel(role: string) {
  return ROLE_LABEL[role as Role] ?? role;
}

export function ReviewTimeline({ entries }: { entries: TimelineEntry[] }) {
  if (!entries.length) return null;
  return (
    <ol className="space-y-3 border-l border-border pl-4">
      {[...entries].reverse().map((a) => (
        <li key={a.id} className="relative text-sm">
          <span className="absolute -left-[21px] top-1.5 h-2 w-2 rounded-full bg-border-strong" aria-hidden="true" />
          <p className="text-foreground">
            <span className="font-medium">{ACTION_LABEL[a.action] ?? a.action}</span>
            {a.stage && <span className="text-muted-foreground"> · {a.stage === "custodian" ? "Printing" : STAGE_LABEL[a.stage]}</span>}
            {a.version_no && <span className="text-muted-foreground"> · v{a.version_no}</span>}
          </p>
          <p className="text-xs text-muted-foreground">
            {a.actor.full_name} ({roleLabel(a.actor.role)}) · {formatDateTime(a.created_at)}
          </p>
          {a.comment && <p className="mt-1 whitespace-pre-wrap rounded-md bg-surface px-2.5 py-1.5 text-xs text-foreground/90">{a.comment}</p>}
        </li>
      ))}
    </ol>
  );
}

export function TrackerSpinner() {
  return <Loader2 className="h-5 w-5 animate-spin text-muted-foreground" aria-hidden="true" />;
}
