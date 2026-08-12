// Mirrors api/schemas.py's CourseDetails / SyllabusExtractionResponse /
// SyllabusOutcomesResponse models — keep in sync with the backend.

export type ExamTerm = "Midterm" | "Final";

export interface CourseDetails {
  course_code: string;
  course_title: string;
  semester: string;
  academic_year: string;
  instructor: string;
  total_hours: number;
  exam_term: ExamTerm;
}

export interface SyllabusExtractionResponse {
  course_code: string;
  course_title: string;
  semester: string;
  academic_year: string;
  instructor: string;
  total_hours: number;
  learning_outcomes: string[];
  exam_term: ExamTerm;
}

export interface SyllabusOutcomesResponse {
  learning_outcomes: string[];
  exam_term: ExamTerm | null;
}
