// Mirrors api/review_schemas.py — keep in sync with the backend.
import type {
  ActorRef,
  PrintRequestInfo,
  StageInfo,
  StageName,
  StageStatus,
  SubmissionStatus,
  TimelineEntry,
} from "@/types/submission";

export type ReviewTab = "waiting" | "in_progress" | "done";

export interface ReviewQueueItem {
  stage_id: number;
  stage: StageName;
  stage_status: StageStatus;
  submission_id: number;
  submission_status: SubmissionStatus;
  version_no: number;
  course_code: string;
  course_title: string;
  exam_term: string;
  faculty: ActorRef;
  program_code: string;
  copies_requested: number;
  submitted_at: string;
  claimed_by: ActorRef | null;
  claimed_at: string | null;
  acted_at: string | null;
  comment: string | null;
}

export interface ReviewCounts {
  waiting: number;
  in_progress: number;
  done_this_week: number;
}

/** The frozen exam, as stored in submission_versions.snapshot (services/exam_snapshot.py). */
export interface ExamSnapshot {
  schema_version: number;
  assessment_id: number;
  course: {
    course_code: string;
    course_title: string;
    semester: string;
    academic_year: string;
    instructor: string;
    total_hours: number;
    exam_term: string;
  };
  outcomes: { id: number; code: string | null; description: string; hours: number; sort_order: number }[];
  bloom: Record<"remember" | "understand" | "apply" | "analyze" | "evaluate" | "create", number> | null;
  question_types: { question_type: string; display_label: string; item_count: number; points_per_item: number }[];
  tos_slots: {
    slot_id: string;
    outcome_id: number;
    outcome_text: string;
    bloom_level: string;
    question_type: string;
    display_label: string;
    points: number;
  }[];
  questions: {
    question_number: number;
    slot_id: string;
    stem: string;
    choices: string[] | null;
    correct_answer: string | null;
    answer_key: string | null;
    sample_answer: string | null;
  }[];
}

export interface ReviewDetail {
  item: ReviewQueueItem;
  faculty_note: string | null;
  content_hash: string;
  snapshot: ExamSnapshot;
  version_stages: StageInfo[];
  print_request: PrintRequestInfo | null;
  history: TimelineEntry[];
  can_claim: boolean;
  can_act: boolean;
  can_release: boolean;
}

export interface AdminClaim {
  /** review: id is a review stage id; print: a print request id. */
  kind: "review" | "print";
  id: number;
  stage: StageName;
  submission_id: number;
  version_no: number;
  program_code: string;
  claimed_by: ActorRef;
  claimed_at: string | null;
}
