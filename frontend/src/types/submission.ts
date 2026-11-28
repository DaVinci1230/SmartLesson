// Mirrors api/submission_schemas.py — keep in sync with the backend.

export type SubmissionStatus = "in_review" | "denied" | "approved" | "printed" | "withdrawn";
export type StageName = "program_head" | "qa_officer" | "academic_office" | "custodian";
export type StageStatus = "pending" | "on_process" | "approved" | "denied" | "cancelled";
export type PrintStatus = "pending" | "on_process" | "printed";

export interface ChecklistItem {
  key: "course_details" | "tos_generated" | "questions_complete";
  label: string;
  ok: boolean;
  detail: string | null;
}

export interface ReadinessResponse {
  ready: boolean;
  can_submit: boolean;
  submission_status: SubmissionStatus | null;
  checklist: ChecklistItem[];
}

export interface SubmitRequest {
  copies_requested: number;
  faculty_note?: string | null;
}

export interface ReviewSummary {
  submission_id: number;
  status: SubmissionStatus;
  current_stage: StageName | null;
  current_stage_status: StageStatus | null;
  version_no: number | null;
}

export interface ActorRef {
  id: number;
  full_name: string;
  role: string;
}

export interface StageInfo {
  stage: StageName;
  seq: number;
  status: StageStatus;
  claimed_by: ActorRef | null;
  acted_by: ActorRef | null;
  acted_at: string | null;
  comment: string | null;
  copies_confirmed: number | null;
}

export interface PrintRequestInfo {
  status: PrintStatus;
  copies: number;
  printed_at: string | null;
  printed_by: ActorRef | null;
}

export interface VersionInfo {
  version_no: number;
  is_current: boolean;
  submitted_at: string;
  submitted_by: ActorRef;
  copies_requested: number;
  faculty_note: string | null;
  content_hash: string;
  stages: StageInfo[];
  print_request: PrintRequestInfo | null;
}

export interface TimelineEntry {
  id: number;
  created_at: string;
  version_no: number | null;
  stage: StageName | null;
  action: string;
  actor: ActorRef;
  from_status: string | null;
  to_status: string | null;
  comment: string | null;
}

export interface SubmissionInfo {
  id: number;
  status: SubmissionStatus;
  current_stage: StageName | null;
  current_stage_status: StageStatus | null;
  current_version_no: number | null;
  program_code: string;
  can_withdraw: boolean;
  created_at: string;
  updated_at: string;
}

export interface SubmissionDetail {
  submission: SubmissionInfo | null;
  versions: VersionInfo[];
  timeline: TimelineEntry[];
}
