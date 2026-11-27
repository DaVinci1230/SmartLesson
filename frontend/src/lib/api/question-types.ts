import { apiFetch } from "@/lib/api-client";
import { assessmentPath } from "@/lib/api/assessment-path";
import type {
  QuestionTypeResponse,
  QuestionTypeUpdateRequest,
  QuestionTypeUpdateResponse,
} from "@/types/question-type";

export function getQuestionTypes(assessmentId: string | number) {
  return apiFetch<QuestionTypeResponse[]>(assessmentPath(assessmentId, "/question-types"));
}

export function putQuestionTypes(assessmentId: string | number, body: QuestionTypeUpdateRequest) {
  return apiFetch<QuestionTypeUpdateResponse>(assessmentPath(assessmentId, "/question-types"), {
    method: "PUT",
    body,
  });
}
