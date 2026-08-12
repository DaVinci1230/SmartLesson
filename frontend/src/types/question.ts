// Mirrors api/schemas.py's Question*/TQS* models — keep in sync with the backend.
// Note: the backend's internal question dicts also carry a `rubric` field for
// Short Answer/Essay/Problem Solving/Drawing, but api/mappers.py's
// question_to_response() does NOT surface it — only choices/answer_key/
// sample_answer make it into the API response.

export interface QuestionResponse {
  question_number: number;
  slot_id: string;
  type: string;
  question_text: string;
  bloom_level: string;
  points: number;
  outcome_text?: string | null;
  choices?: string[] | null;
  correct_answer?: string | null;
  answer_key?: string | null;
  sample_answer?: string | null;
  created_at?: string | null;
  updated_at?: string | null;
}

export interface MissingSlot {
  slot_id: string;
  outcome_id: number;
  outcome_text: string;
  bloom_level: string;
  question_type: string;
  points: number;
}

export interface TQSGenerateResponse {
  questions: QuestionResponse[];
  stats: Record<string, unknown>;
  missing_slots: MissingSlot[];
}
