import { apiFetch } from "@/lib/api-client";
import { assessmentPath } from "@/lib/api/assessment-path";
import type {
  CourseDetails,
  ExamTerm,
  SyllabusExtractionResponse,
  SyllabusOutcomesResponse,
} from "@/types/syllabus";

export function uploadSyllabus(assessmentId: string | number, file: File, examTerm: ExamTerm) {
  const formData = new FormData();
  formData.append("file", file);
  formData.append("exam_term", examTerm);
  return apiFetch<SyllabusExtractionResponse>(assessmentPath(assessmentId, "/syllabus/upload"), {
    method: "POST",
    body: formData,
  });
}

/** Outcomes extracted from the last syllabus uploaded for this assessment, if any. */
export function getSyllabusOutcomes(assessmentId: string | number) {
  return apiFetch<SyllabusOutcomesResponse>(assessmentPath(assessmentId, "/syllabus/outcomes"));
}

export function getCourseDetails(assessmentId: string | number) {
  return apiFetch<CourseDetails>(assessmentPath(assessmentId, "/course-details"));
}

export function putCourseDetails(assessmentId: string | number, details: CourseDetails) {
  return apiFetch<CourseDetails>(assessmentPath(assessmentId, "/course-details"), {
    method: "PUT",
    body: details,
  });
}
