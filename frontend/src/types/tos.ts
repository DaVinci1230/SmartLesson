// Mirrors api/schemas.py's TOS* models — keep in sync with the backend.
import type { OutcomeResponse } from "@/types/outcome";
import type { QuestionTypeResponse } from "@/types/question-type";

export interface TOSSlot {
  slot_id: string;
  outcome_id: number;
  bloom_level: string;
  question_type: string;
  item_count: number;
  points: number;
}

export interface TOSResponse {
  outcomes: OutcomeResponse[];
  slots: TOSSlot[];
  bloom_totals: Record<string, number>;
  question_types: QuestionTypeResponse[];
  total_items: number;
  total_points: number;
}
