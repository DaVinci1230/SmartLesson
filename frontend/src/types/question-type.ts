// Mirrors api/schemas.py's QuestionType* models — keep in sync with the backend.

export interface QuestionTypeRequestItem {
  type: string;
  items: number;
  points_per_item: number;
}

export interface QuestionTypeResponse {
  id: string;
  type: string;
  items: number;
  points_per_item: number;
  total_points: number;
}

export interface QuestionTypeUpdateRequest {
  question_types: QuestionTypeRequestItem[];
  total_test_items: number;
}

export interface QuestionTypeUpdateResponse {
  question_types: QuestionTypeResponse[];
  total_items: number;
  total_points: number;
}
