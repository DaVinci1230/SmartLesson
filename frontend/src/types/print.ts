// Mirrors api/print_schemas.py — keep in sync with the backend.
import type { ActorRef, PrintStatus, SubmissionStatus } from "@/types/submission";

export type PrintTab = "waiting" | "printing" | "done";

export interface PrintQueueItem {
  print_request_id: number;
  status: PrintStatus;
  submission_id: number;
  submission_status: SubmissionStatus;
  version_no: number;
  course_code: string;
  course_title: string;
  exam_term: string;
  faculty: ActorRef;
  program_code: string;
  copies: number;
  approved_at: string | null;
  claimed_by: ActorRef | null;
  claimed_at: string | null;
  printed_by: ActorRef | null;
  printed_at: string | null;
  notes: string | null;
}

export interface PrintCounts {
  waiting: number;
  printing: number;
  printed: number;
}

export interface PrintDetail {
  item: PrintQueueItem;
  can_claim: boolean;
  can_release: boolean;
  can_mark_printed: boolean;
  can_download: boolean;
}
