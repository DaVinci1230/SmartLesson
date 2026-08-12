// Mirrors api/schemas.py — keep in sync with the backend.

export interface LoginRequest {
  username: string;
  password: string;
}

export interface TokenResponse {
  access_token: string;
  token_type: "bearer";
  expires_in: number; // seconds
}

export interface SessionInfo {
  username: string;
  session_id: string;
  issued_at: string;
  expires_at: string;
}
