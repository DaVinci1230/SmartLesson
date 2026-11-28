import type { BadgeTone } from "@/components/ui/badge";
import type { PrintStatus, ReviewSummary, StageName, StageStatus, SubmissionStatus } from "@/types/submission";

export const STAGE_LABEL: Record<StageName, string> = {
  program_head: "Program Head",
  qa_officer: "QA Officer",
  academic_office: "Academic Office",
  custodian: "Custodian",
};

export const STAGE_STATUS_LABEL: Record<StageStatus, string> = {
  pending: "Pending",
  on_process: "On process",
  approved: "Approved",
  denied: "Denied",
  cancelled: "Cancelled",
};

export const PRINT_STATUS_LABEL: Record<PrintStatus, string> = {
  pending: "Waiting for custodian",
  on_process: "Printing",
  printed: "Printed",
};

export const SUBMISSION_STATUS_LABEL: Record<SubmissionStatus, string> = {
  in_review: "Under review",
  denied: "Returned for revision",
  approved: "Approved",
  printed: "Printed",
  withdrawn: "Withdrawn",
};

/** Mirrors models/submission.py LOCKED_STATUSES. */
export const LOCKED_STATUSES: SubmissionStatus[] = ["in_review", "approved", "printed"];

export const isLocked = (status: SubmissionStatus | null | undefined) =>
  status ? LOCKED_STATUSES.includes(status) : false;

export const canSubmitFrom = (status: SubmissionStatus | null | undefined) =>
  !status || status === "withdrawn" || status === "denied";

/** e.g. "Under review — Program Head: Pending" */
export function reviewSummaryText(r: Pick<ReviewSummary, "status" | "current_stage" | "current_stage_status">): string {
  const head = SUBMISSION_STATUS_LABEL[r.status];
  if ((r.status === "in_review" || r.status === "denied") && r.current_stage) {
    const stage = STAGE_LABEL[r.current_stage];
    return r.current_stage_status ? `${head} — ${stage}: ${STAGE_STATUS_LABEL[r.current_stage_status]}` : `${head} — ${stage}`;
  }
  return head;
}

export function reviewTone(status: SubmissionStatus): BadgeTone {
  switch (status) {
    case "in_review":
      return "primary";
    case "approved":
    case "printed":
      return "success";
    case "denied":
      return "danger";
    default:
      return "neutral";
  }
}

export const ACTION_LABEL: Record<string, string> = {
  submit: "Submitted",
  resubmit: "Resubmitted",
  skip: "Skipped",
  withdraw: "Withdrawn",
  claim: "Claimed",
  release: "Released",
  approve: "Approved",
  deny: "Denied",
  confirm_copies: "Copies confirmed",
  mark_printed: "Printed",
};
