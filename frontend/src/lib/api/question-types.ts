import { apiFetch } from "@/lib/api-client";
import type {
  QuestionTypeResponse,
  QuestionTypeUpdateRequest,
  QuestionTypeUpdateResponse,
} from "@/types/question-type";

export function getQuestionTypes() {
  return apiFetch<QuestionTypeResponse[]>("/api/question-types");
}

export function putQuestionTypes(body: QuestionTypeUpdateRequest) {
  return apiFetch<QuestionTypeUpdateResponse>("/api/question-types", {
    method: "PUT",
    body,
  });
}
