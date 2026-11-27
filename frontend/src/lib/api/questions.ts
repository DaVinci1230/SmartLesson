import { apiFetch } from "@/lib/api-client";
import { assessmentPath } from "@/lib/api/assessment-path";
import type { QuestionResponse, TQSGenerateResponse } from "@/types/question";

/** Already-generated questions for this assessment, if any. Never 404s — [] if none yet. */
export function listQuestions(assessmentId: string | number) {
  return apiFetch<QuestionResponse[]>(assessmentPath(assessmentId, "/questions"));
}

export function generateTqs(assessmentId: string | number, shuffle = true) {
  return apiFetch<TQSGenerateResponse>(assessmentPath(assessmentId, "/tqs/generate"), {
    method: "POST",
    body: { shuffle },
  });
}

/** Regenerates only the slots missing from the current set and returns the full merged list. */
export function generateMissingTqs(assessmentId: string | number) {
  return apiFetch<TQSGenerateResponse>(assessmentPath(assessmentId, "/tqs/generate-missing"), {
    method: "POST",
  });
}

/** question_number (not slot_id) is the identifier this endpoint expects. */
export function regenerateQuestion(assessmentId: string | number, questionNumber: number) {
  return apiFetch<QuestionResponse>(
    assessmentPath(assessmentId, `/questions/${questionNumber}/regenerate`),
    { method: "POST" }
  );
}
