// Mirrors api/admin_schemas.py — keep in sync with the backend.
import type { ProgramBrief, Role } from "@/types/auth";

export interface Program {
  id: number;
  code: string;
  name: string;
  is_active: boolean;
  active_user_count: number;
  program_head: string | null;
  created_at: string;
  updated_at: string;
}

export interface ProgramWrite {
  code: string;
  name: string;
}

export interface AdminUser {
  id: number;
  username: string;
  full_name: string;
  role: Role;
  program: ProgramBrief | null;
  is_active: boolean;
  must_change_password: boolean;
  locked_until: string | null;
  last_login_at: string | null;
  created_at: string;
  updated_at: string;
}

export interface UserCreate {
  username: string;
  full_name: string;
  role: Role;
  program_id: number | null;
}

export type UserUpdate = Omit<UserCreate, "username">;

export interface UserWithTemporaryPassword {
  user: AdminUser;
  temporary_password: string;
}

export interface UserFilters {
  role?: Role | "";
  program_id?: number | "";
  is_active?: "true" | "false" | "";
  q?: string;
}

export interface AuditLogEntry {
  id: number;
  created_at: string;
  action: string;
  actor_id: number | null;
  actor_username: string | null;
  entity: string | null;
  entity_id: number | null;
  details: Record<string, unknown>;
  ip_address: string | null;
}

export interface AuditLogPage {
  items: AuditLogEntry[];
  total: number;
  page: number;
  page_size: number;
}

export interface AuditLogFilters {
  page?: number;
  page_size?: number;
  action?: string;
  user_id?: number;
}

export interface AdminSummary {
  users_by_role: Record<Role, number>;
  active_users: number;
  inactive_users: number;
  locked_users: number;
  pending_password_change: number;
  programs_active: number;
  programs_inactive: number;
  programs_without_head: string[];
  waiting_over_3_days: number;
  open_claims: number;
}
