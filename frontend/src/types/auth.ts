// Mirrors api/schemas.py — keep in sync with the backend.

export type Role =
  | "admin"
  | "faculty"
  | "program_head"
  | "qa_officer"
  | "academic_office"
  | "custodian";

export interface LoginRequest {
  username: string;
  password: string;
}

export interface TokenResponse {
  access_token: string;
  token_type: "bearer";
  expires_in: number; // seconds
  role: Role;
  must_change_password: boolean;
}

export interface ProgramBrief {
  id: number;
  code: string;
  name: string;
}

/** GET /api/auth/me */
export interface SessionInfo {
  id: number;
  username: string;
  full_name: string;
  role: Role;
  program: ProgramBrief | null;
  must_change_password: boolean;
  session_id: string;
  issued_at: string;
  expires_at: string;
}

export interface ChangePasswordRequest {
  current_password: string;
  new_password: string;
}
