import { apiFetch } from "@/lib/api-client";
import type { QuestionResponse, TQSGenerateResponse } from "@/types/question";

/** Already-generated questions for this session, if any. Never 404s — [] if none yet. */
export function listQuestions() {
  return apiFetch<QuestionResponse[]>("/api/questions");
}

export function generateTqs(shuffle = true) {
  return apiFetch<TQSGenerateResponse>("/api/tqs/generate", {
    method: "POST",
    body: { shuffle },
  });
}

/** Regenerates only the slots missing from the current set and returns the full merged list. */
export function generateMissingTqs() {
  return apiFetch<TQSGenerateResponse>("/api/tqs/generate-missing", { method: "POST" });
}

/** question_number (not slot_id) is the identifier this endpoint expects. */
export function regenerateQuestion(questionNumber: number) {
  return apiFetch<QuestionResponse>(`/api/questions/${questionNumber}/regenerate`, {
    method: "POST",
  });
}
