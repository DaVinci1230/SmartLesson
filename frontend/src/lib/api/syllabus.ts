import { apiFetch } from "@/lib/api-client";
import type {
  CourseDetails,
  ExamTerm,
  SyllabusExtractionResponse,
  SyllabusOutcomesResponse,
} from "@/types/syllabus";

export function uploadSyllabus(file: File, examTerm: ExamTerm) {
  const formData = new FormData();
  formData.append("file", file);
  formData.append("exam_term", examTerm);
  return apiFetch<SyllabusExtractionResponse>("/api/syllabus/upload", {
    method: "POST",
    body: formData,
  });
}

/** Outcomes extracted from the last syllabus uploaded this session, if any. */
export function getSyllabusOutcomes() {
  return apiFetch<SyllabusOutcomesResponse>("/api/syllabus/outcomes");
}

export function getCourseDetails() {
  return apiFetch<CourseDetails>("/api/course-details");
}

export function putCourseDetails(details: CourseDetails) {
  return apiFetch<CourseDetails>("/api/course-details", {
    method: "PUT",
    body: details,
  });
}
