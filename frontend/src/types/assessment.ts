// Mirrors api/db_schemas.py's Assessment* models.
import type { ExamTerm } from "@/types/syllabus";
import type { ReviewSummary } from "@/types/submission";

export type AssessmentStatus = "draft" | "tos_generated" | "tqs_generated" | "exported";

export interface AssessmentResponse {
  id: number;
  course_code: string;
  course_title: string;
  semester: string;
  academic_year: string;
  instructor: string;
  total_hours: number;
  exam_term: ExamTerm;
  syllabus_filename?: string | null;
  status: AssessmentStatus;
  created_at: string;
  updated_at: string;
  /** Latest submission's status; null = never submitted. */
  review?: ReviewSummary | null;
}

export interface AssessmentCreateRequest {
  course_code?: string;
  course_title?: string;
  semester?: string;
  academic_year?: string;
  instructor?: string;
  total_hours?: number;
  exam_term?: ExamTerm;
}
