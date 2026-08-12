// Mirrors api/schemas.py's Outcome* models — keep in sync with the backend.

export interface OutcomeCreateRequest {
  text: string;
  hours: number;
}

export interface OutcomeResponse {
  id: number;
  text: string;
  hours: number;
}
