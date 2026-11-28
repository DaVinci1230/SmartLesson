import { apiFetch } from "@/lib/api-client";
import type {
  AdminSummary,
  AdminUser,
  AuditLogFilters,
  AuditLogPage,
  Program,
  ProgramWrite,
  UserCreate,
  UserFilters,
  UserUpdate,
  UserWithTemporaryPassword,
} from "@/types/admin";

function query(params: Record<string, string | number | undefined | null>): string {
  const qs = new URLSearchParams();
  for (const [k, v] of Object.entries(params)) {
    if (v !== undefined && v !== null && v !== "") qs.set(k, String(v));
  }
  const s = qs.toString();
  return s ? `?${s}` : "";
}

// ---- programs
export const listPrograms = () => apiFetch<Program[]>("/api/admin/programs");
export const createProgram = (body: ProgramWrite) =>
  apiFetch<Program>("/api/admin/programs", { method: "POST", body });
export const updateProgram = (id: number, body: ProgramWrite) =>
  apiFetch<Program>(`/api/admin/programs/${id}`, { method: "PUT", body });
export const setProgramActive = (id: number, active: boolean) =>
  apiFetch<Program>(`/api/admin/programs/${id}/${active ? "reactivate" : "deactivate"}`, { method: "POST" });

// ---- users
export const listUsers = (f: UserFilters = {}) =>
  apiFetch<AdminUser[]>(
    `/api/admin/users${query({ role: f.role, program_id: f.program_id, is_active: f.is_active, q: f.q })}`
  );
export const createUser = (body: UserCreate) =>
  apiFetch<UserWithTemporaryPassword>("/api/admin/users", { method: "POST", body });
export const updateUser = (id: number, body: UserUpdate) =>
  apiFetch<AdminUser>(`/api/admin/users/${id}`, { method: "PUT", body });
export const setUserActive = (id: number, active: boolean) =>
  apiFetch<AdminUser>(`/api/admin/users/${id}/${active ? "reactivate" : "deactivate"}`, { method: "POST" });
export const resetUserPassword = (id: number) =>
  apiFetch<UserWithTemporaryPassword>(`/api/admin/users/${id}/reset-password`, { method: "POST" });

// ---- audit / summary
export const listAuditLog = (f: AuditLogFilters = {}) =>
  apiFetch<AuditLogPage>(
    `/api/admin/audit-log${query({ page: f.page, page_size: f.page_size, action: f.action, user_id: f.user_id })}`
  );
export const getAdminSummary = () => apiFetch<AdminSummary>("/api/admin/summary");
